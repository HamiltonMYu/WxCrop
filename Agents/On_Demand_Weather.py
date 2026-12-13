"""Lazy, memory-only weather overlays for the Florida interactive maps.

The public contract is deliberately source-oriented: wind comes from HRRR and
precipitation from AORC; the hazard-specific layers are registered by
Agents/Hazard_Layers.py.  A provider is not opened until its layer is requested.  Raw remote objects and rendered images
are never written to disk.
"""

from __future__ import annotations

import base64
import io
import math
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping, Protocol

import numpy as np
import requests


FLORIDA_BBOX = (-87.8, 24.2, -79.8, 31.2)  # west, south, east, north


class WeatherDataError(RuntimeError):
    """A source could not satisfy a valid overlay request."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class RasterGrid:
    values: np.ndarray
    transform: Any
    crs: Any
    units: str
    variable: str
    aggregation: str
    source_times: tuple[str, ...]
    source_urls: tuple[str, ...]
    expected_source_samples: int | None = None
    collection: str | None = None
    resampling: str = "bilinear"
    warning: str | None = None
    extra_metadata: dict[str, Any] | None = None
    display_geometry: dict[str, Any] | None = None


class WeatherProvider(Protocol):
    key: str

    def catalog_entry(self) -> dict[str, Any]: ...

    def fetch(self, selected_date: date, bbox: tuple[float, float, float, float]) -> RasterGrid: ...


class _HttpClient:
    def __init__(self, timeout_seconds: float | None = None) -> None:
        self.timeout = timeout_seconds or float(os.getenv("WEATHER_REMOTE_TIMEOUT_SECONDS", "45"))
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Crop-Agent on-demand weather overlay/1.0"})

    def text(self, url: str) -> str:
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            raise WeatherDataError(f"Remote index unavailable: {url} ({exc})") from exc

    def bytes(self, url: str, *, start: int | None = None, end: int | None = None) -> bytes:
        headers = {}
        if start is not None:
            headers["Range"] = f"bytes={start}-{'' if end is None else end}"
        try:
            response = self.session.get(url, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            if start is not None and response.status_code not in (200, 206):
                raise WeatherDataError(f"Remote server ignored byte-range request for {url}")
            return response.content
        except requests.RequestException as exc:
            raise WeatherDataError(f"Remote object unavailable: {url} ({exc})") from exc


def _validate_bbox(value: Iterable[float]) -> tuple[float, float, float, float]:
    try:
        west, south, east, north = (float(item) for item in value)
    except (TypeError, ValueError) as exc:
        raise WeatherDataError("bbox must contain west,south,east,north", status_code=400) from exc
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise WeatherDataError("bbox coordinates are invalid", status_code=400)
    # These adapters intentionally expose the Florida delivery domain.  This
    # bound also prevents an accidental full-CONUS Zarr read.
    fw, fs, fe, fn = FLORIDA_BBOX
    if west < fw or south < fs or east > fe or north > fn:
        raise WeatherDataError("bbox must stay within the configured Florida domain", status_code=400)
    return west, south, east, north


def _coord_slice(values: np.ndarray, low: float, high: float, *, padding: int = 0) -> slice:
    values = np.asarray(values)
    indices = np.flatnonzero((values >= low) & (values <= high))
    if not len(indices):
        source_low = float(np.nanmin(values))
        source_high = float(np.nanmax(values))
        if high < source_low or low > source_high:
            raise WeatherDataError("Requested area does not intersect the source grid", status_code=404)
        # A request narrower than one native grid cell can fall between cell
        # centers while still intersecting that cell.
        indices = np.asarray([int(np.nanargmin(np.abs(values - (low + high) / 2)))])
    start = max(0, int(indices[0]) - max(0, padding))
    stop = min(len(values), int(indices[-1]) + 1 + max(0, padding))
    return slice(start, stop)


def _grid_from_xy(
    values: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    *,
    crs: Any,
    units: str,
    variable: str,
    aggregation: str,
    source_times: Iterable[str],
    source_urls: Iterable[str],
    expected_source_samples: int | None = None,
    collection: str | None = None,
    resampling: str = "bilinear",
    warning: str | None = None,
) -> RasterGrid:
    from rasterio.transform import from_bounds

    values = np.asarray(values, dtype=np.float32)
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if values.shape != (len(y), len(x)):
        raise WeatherDataError("Source returned inconsistent raster coordinates")
    if x[0] > x[-1]:
        x = x[::-1]
        values = values[:, ::-1]
    if y[0] < y[-1]:
        y = y[::-1]
        values = values[::-1, :]
    dx = abs(float(np.median(np.diff(x)))) if len(x) > 1 else 1.0
    dy = abs(float(np.median(np.diff(y)))) if len(y) > 1 else 1.0
    transform = from_bounds(
        float(x[0] - dx / 2), float(y[-1] - dy / 2),
        float(x[-1] + dx / 2), float(y[0] + dy / 2),
        len(x), len(y),
    )
    return RasterGrid(
        values=values,
        transform=transform,
        crs=crs,
        units=units,
        variable=variable,
        aggregation=aggregation,
        source_times=tuple(source_times),
        source_urls=tuple(source_urls),
        expected_source_samples=expected_source_samples,
        collection=collection,
        resampling=resampling,
        warning=warning,
    )


def _complete_max(arrays: Iterable[np.ndarray]) -> np.ndarray:
    """Maximum where every supplied field is finite; otherwise preserve NoData."""
    stack = np.stack(tuple(np.asarray(item, dtype=np.float32) for item in arrays))
    complete = np.all(np.isfinite(stack), axis=0)
    result = np.full(stack.shape[1:], np.nan, dtype=np.float32)
    if np.any(complete):
        result[complete] = np.max(stack[:, complete], axis=0)
    return result


class HrrrWindProvider:
    """Daily maximum surface gust from hourly HRRR analyses.

    The ``.idx`` sidecar supplies byte offsets, so each request transfers only
    the GUST message rather than a complete CONUS GRIB file.
    """

    key = "wind"
    base_url = os.getenv("HRRR_S3_BASE_URL", "https://noaa-hrrr-bdp-pds.s3.amazonaws.com").rstrip("/")

    def __init__(self, http: _HttpClient | None = None) -> None:
        self.http = http or _HttpClient()

    def catalog_entry(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": "Daily maximum wind gust",
            "source": "NOAA High-Resolution Rapid Refresh (HRRR)",
            "variable": "GUST at surface",
            "native_resolution": "3 km, hourly",
            "display_aggregation": "maximum of available hourly analyses for the selected UTC day",
            "availability": [{"start": "2014-07-30", "end": "near-present"}],
            "lazy": True,
            "persistence": "memory only",
        }

    @staticmethod
    def _range_for_gust(index_text: str) -> tuple[int, int | None]:
        records: list[tuple[int, str]] = []
        for line in index_text.splitlines():
            fields = line.split(":", 2)
            if len(fields) >= 3:
                try:
                    records.append((int(fields[1]), line))
                except ValueError:
                    continue
        for position, (start, line) in enumerate(records):
            if ":GUST:surface:" in line:
                end = records[position + 1][0] - 1 if position + 1 < len(records) else None
                return start, end
        raise WeatherDataError("HRRR inventory does not contain surface GUST", status_code=404)

    def _hour(self, selected_date: date, hour: int, bbox: tuple[float, float, float, float]) -> RasterGrid:
        stamp = selected_date.strftime("%Y%m%d")
        url = f"{self.base_url}/hrrr.{stamp}/conus/hrrr.t{hour:02d}z.wrfsfcf00.grib2"
        index_text = self.http.text(url + ".idx")
        start, end = self._range_for_gust(index_text)
        payload = self.http.bytes(url, start=start, end=end)

        from rasterio.io import MemoryFile
        from rasterio.windows import Window, from_bounds
        from rasterio.warp import transform_bounds

        with MemoryFile(payload) as memory_file, memory_file.open() as dataset:
            source_bbox = transform_bounds("EPSG:4326", dataset.crs, *bbox, densify_pts=21)
            window = from_bounds(*source_bbox, transform=dataset.transform).round_offsets().round_lengths()
            window = Window(window.col_off - 1, window.row_off - 1, window.width + 2, window.height + 2)
            window = window.intersection(Window(0, 0, dataset.width, dataset.height))
            values = dataset.read(1, window=window, masked=True).filled(np.nan).astype(np.float32)
            transform = dataset.window_transform(window)
            crs = dataset.crs
        return RasterGrid(
            values=values,
            transform=transform,
            crs=crs,
            units="m s-1",
            variable="GUST",
            aggregation="hourly analysis",
            source_times=(f"{selected_date.isoformat()}T{hour:02d}:00:00Z",),
            source_urls=(url,),
        )

    def fetch(self, selected_date: date, bbox: tuple[float, float, float, float]) -> RasterGrid:
        if selected_date < date(2014, 7, 30) or selected_date > datetime.now(timezone.utc).date():
            raise WeatherDataError("HRRR supports dates from 2014-07-30 through the current UTC day", status_code=404)
        grids: list[RasterGrid] = []
        errors: list[str] = []
        workers = max(1, min(6, int(os.getenv("WEATHER_HRRR_WORKERS", "4"))))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(self._hour, selected_date, hour, bbox): hour for hour in range(24)}
            for future in as_completed(futures):
                hour = futures[future]
                try:
                    grids.append(future.result())
                except Exception as exc:  # missing current-day hours are reported in metadata
                    errors.append(f"{hour:02d}Z: {exc}")
        if not grids:
            raise WeatherDataError(f"No HRRR gust analyses were available for {selected_date}: {'; '.join(errors[:2])}", status_code=404)
        grids.sort(key=lambda item: item.source_times[0])
        reference = grids[0]
        if any(item.values.shape != reference.values.shape for item in grids):
            raise WeatherDataError("HRRR hourly grids did not align")
        values = _complete_max(item.values for item in grids)
        warning = None if len(grids) == 24 else f"Partial day: {len(grids)}/24 hourly analyses were available"
        return RasterGrid(
            values=values,
            transform=reference.transform,
            crs=reference.crs,
            units=reference.units,
            variable=reference.variable,
            aggregation="daily maximum",
            source_times=tuple(item.source_times[0] for item in grids),
            source_urls=tuple(item.source_urls[0] for item in grids),
            expected_source_samples=24,
            collection="HRRR analysis",
            warning=warning,
        )


class AorcPrecipProvider:
    """Seven-day accumulated AORC precipitation ending on the chosen day."""

    key = "precip"
    bucket = os.getenv("AORC_S3_BUCKET", "noaa-nws-aorc-v1-1-1km")
    window_days = 7

    @staticmethod
    def _complete_time_sum(part, *, hours_per_chunk: int = 12) -> np.ndarray:
        """Sum lazy hourly rasters without materializing the entire time window.

        A pixel is valid only when every requested hour is present, matching
        xarray's ``sum(skipna=True, min_count=number_of_hours)`` contract.
        """
        hours = part.sizes["time"]
        shape = (part.sizes["latitude"], part.sizes["longitude"])
        total = np.zeros(shape, dtype=np.float64)
        complete = np.ones(shape, dtype=bool)
        for offset in range(0, hours, hours_per_chunk):
            block = np.asarray(part.isel(time=slice(offset, offset + hours_per_chunk)).values)
            total += np.nansum(block, axis=0, dtype=np.float64)
            complete &= ~np.isnan(block).any(axis=0)
        total[~complete] = np.nan
        return total.astype(np.float32)

    def catalog_entry(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": "Seven-day accumulated precipitation",
            "source": "NOAA Analysis of Record for Calibration (AORC) v1.1",
            "variable": "APCP_surface",
            "native_resolution": "30 arc seconds (~800 m), hourly",
            "display_aggregation": "sum of hourly precipitation over seven UTC days ending on the selected date",
            "availability": [{
                "start": "1979-01-07",
                "end": "near-present, about 10-day production lag",
                "note": "Raw AORC starts 1979-01-01; seven-day display windows are complete from 1979-01-07",
            }],
            "lazy": True,
            "persistence": "memory only",
        }

    def _year_store(self, year: int):
        try:
            import s3fs
            import xarray as xr
        except ImportError as exc:
            raise WeatherDataError("AORC access requires xarray, s3fs, zarr, and numcodecs") from exc
        fs = s3fs.S3FileSystem(anon=True, default_fill_cache=False)
        store = s3fs.S3Map(root=f"{self.bucket}/{year}.zarr", s3=fs, check=False)
        try:
            return xr.open_zarr(store, consolidated=True, chunks=None)
        except Exception as exc:
            raise WeatherDataError(
                f"AORC has no readable public rainfall archive for {year}. "
                "Choose an earlier weather date or try again later.",
                status_code=404,
            ) from exc

    def fetch(self, selected_date: date, bbox: tuple[float, float, float, float]) -> RasterGrid:
        if selected_date < date(1979, 1, 7) or selected_date > datetime.now(timezone.utc).date():
            raise WeatherDataError("AORC date is outside its supported historical range", status_code=404)
        start = selected_date - timedelta(days=self.window_days - 1)
        stop = selected_date + timedelta(days=1)
        totals: np.ndarray | None = None
        selected_lats: np.ndarray | None = None
        selected_lons: np.ndarray | None = None
        source_times: list[str] = []
        source_urls: list[str] = []
        for year in range(start.year, selected_date.year + 1):
            dataset = self._year_store(year)
            try:
                lats = np.asarray(dataset["latitude"].values)
                lons = np.asarray(dataset["longitude"].values)
                lat_slice = _coord_slice(lats, bbox[1], bbox[3], padding=1)
                lon_slice = _coord_slice(lons, bbox[0], bbox[2], padding=1)
                part = dataset["APCP_surface"].sel(
                    time=slice(np.datetime64(start), np.datetime64(stop) - np.timedelta64(1, "ns"))
                ).isel(latitude=lat_slice, longitude=lon_slice)
                if not part.sizes.get("time", 0):
                    continue
                # A pixel must contain every included hour. This prevents a
                # partial time series from becoming a false low total.
                values = self._complete_time_sum(part)
                totals = values if totals is None else totals + values
                selected_lats = lats[lat_slice]
                selected_lons = lons[lon_slice]
                source_times.extend(str(np.datetime_as_string(item, unit="h")) + "Z" for item in part.time.values)
                source_urls.append(f"s3://{self.bucket}/{year}.zarr")
            finally:
                dataset.close()
        if totals is None or selected_lats is None or selected_lons is None:
            raise WeatherDataError(f"No AORC hours were available for the seven-day window ending {selected_date}", status_code=404)
        expected = self.window_days * 24
        warning = None if len(source_times) == expected else f"Partial window: {len(source_times)}/{expected} hourly fields were available"
        return _grid_from_xy(
            totals, selected_lons, selected_lats,
            crs="EPSG:4326", units="mm", variable="APCP_surface",
            aggregation=f"{self.window_days}-day sum", source_times=source_times,
            source_urls=source_urls, expected_source_samples=expected,
            collection="AORC v1.1", warning=warning,
        )


# Colour stops of the single-variable layers (wind, precip, tmin, cloud, deficit, heat) are historical quantiles pooled over all Florida land cells and
# all days of the record (Q50, Q75, Q90, Q95, Q99; Q99 caps the scale; zero is its own bottom stop and, for zero-heavy layers, the quantiles are taken over the
# positive values only). Sources and values: Updates/2026-10-19.md and Florida_Agriculture/legend_quantiles/. The index layers (hindex, findex, dindex) keep their tier thresholds.
WEATHER_RENDER_SCALES: dict[str, dict[str, Any]] = {
    "hindex": {"title": "Hurricane hazard H", "stops": (0, 0.5, 1, 2, 4, 8, 16), "colors": ((241, 245, 249), (186, 230, 253), (56, 189, 248), (250, 204, 21), (249, 115, 22), (220, 38, 38), (88, 28, 135)), "transparent_below": 0.05},
    "tmin": {"title": "PRISM minimum temperature of the night, low on the next morning (°C)", "stops": (-3.5, 0, 2, 6.5, 12, 16.5), "colors": ((76, 29, 149), (59, 130, 246), (147, 197, 253), (52, 211, 153), (250, 204, 21), (239, 68, 68)), "transparent_below": -60},
    "cloud": {"title": "ERA5 night cloud cover (%)", "stops": (0, 52, 79, 94, 98, 100), "colors": ((255, 247, 214), (226, 232, 240), (203, 213, 225), (148, 163, 184), (100, 116, 139), (51, 65, 85)), "transparent_below": -1},
    "findex": {"title": "Freeze hazard Fz (°C-equivalent)", "stops": (0, 1.3, 2.5, 4.8, 6.2, 9, 12), "colors": ((241, 245, 249), (186, 230, 253), (56, 189, 248), (250, 204, 21), (249, 115, 22), (220, 38, 38), (88, 28, 135)), "transparent_below": 0.1},
    "deficit": {"title": "SPEI-120 deficit (σ)", "stops": (0, 0.7, 1.1, 1.5, 1.7, 2.1), "colors": ((241, 245, 249), (254, 240, 138), (250, 204, 21), (249, 115, 22), (220, 38, 38), (88, 28, 135)), "transparent_below": 0.05},
    "heat": {"title": "30-day degree-days above 32 °C", "stops": (0, 18, 39, 59, 71, 100), "colors": ((241, 245, 249), (254, 240, 138), (250, 204, 21), (249, 115, 22), (220, 38, 38), (88, 28, 135)), "transparent_below": 0.5},
    "dindex": {"title": "Drought-heat hazard Dz (season to date)", "stops": (0, 0.5, 1.34, 1.77, 2.78, 4, 6), "colors": ((241, 245, 249), (186, 230, 253), (254, 240, 138), (250, 204, 21), (249, 115, 22), (220, 38, 38), (88, 28, 135)), "transparent_below": 0.05},
    "wind": {
        "title": "HRRR daily maximum gust",
        "stops": (0, 8.5, 10.5, 13, 14.5, 18.5, 27.5),   # Q50, Q75, Q90, Q95, Q99, Q99.9
        "colors": (
            (191, 219, 254), (59, 130, 246), (52, 211, 153), (250, 204, 21),
            (251, 146, 60), (239, 68, 68), (124, 58, 237),
        ),
        "transparent_below": 5,
    },
    "wind_storm": {   # HURDAT2 best-track storm wind field (a model of the storm, sustained): the gust quantiles above would saturate it, so it keeps the storm-class scale
        "title": "HURDAT2 storm wind field",
        "stops": (0, 10, 17.5, 25.7, 32.9, 42.7, 49.9, 58.0, 75),
        "colors": (
            (191, 219, 254), (59, 130, 246), (52, 211, 153), (250, 204, 21),
            (251, 146, 60), (239, 68, 68), (185, 28, 28), (124, 58, 237), (76, 29, 149),
        ),
        "transparent_below": 5,
    },
    "precip": {
        "title": "AORC 7-day precipitation total",
        "stops": (0, 15, 40, 71, 94, 157, 291),   # Q50, Q75, Q90, Q95, Q99, Q99.9
        "colors": (
            (204, 247, 204), (32, 178, 32), (255, 217, 0),
            (255, 140, 0), (255, 38, 0), (128, 0, 153), (60, 0, 100),
        ),
        "transparent_below": 0.5,
    },
}


def _legend_metadata(layer: str, units: str, title: str | None = None) -> dict[str, Any]:
    scale = WEATHER_RENDER_SCALES[layer]
    return {
        "title": title or scale["title"],
        "stops": list(scale["stops"]),
        "colors": ["#%02x%02x%02x" % color for color in scale["colors"]],
        "units": units,
        "transparent_below": scale["transparent_below"],
        "nodata_style": "gray hatch",
    }


def _rgba(values: np.ndarray, layer: str) -> np.ndarray:
    valid = np.isfinite(values)
    result = np.zeros((*values.shape, 4), dtype=np.uint8)
    if not np.any(valid):
        return result
    scale = WEATHER_RENDER_SCALES[layer]
    stops = scale["stops"]
    colors = scale["colors"]
    visible = valid & (values >= scale["transparent_below"])
    clipped = np.where(valid, np.clip(values, stops[0], stops[-1]), stops[0])
    for channel in range(3):
        result[..., channel] = np.interp(clipped, stops, [color[channel] for color in colors]).astype(np.uint8)
    result[..., 3] = np.where(visible, 210, 0).astype(np.uint8)
    # Missing pixels use a sparse gray diagonal hatch. This keeps true zeros
    # visually distinct from NoData while leaving the basemap readable.
    missing = ~valid
    rows, columns = np.indices(values.shape)
    hatch = missing & (((rows + columns) % 12) < 3)
    result[hatch, :3] = (100, 116, 139)
    result[hatch, 3] = 105
    return result


def render_overlay(grid: RasterGrid, layer: str, bbox: tuple[float, float, float, float],
                   *, image_width: int | None = None, display_crs: str = "EPSG:4326") -> dict[str, Any]:
    from PIL import Image
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    from rasterio.warp import reproject, transform_bounds, transform_geom

    limit = 4096 if image_width is not None else 1000
    width = max(256, min(limit, image_width or int(os.getenv("WEATHER_OVERLAY_WIDTH", "850"))))
    latitude_midpoint = math.radians((bbox[1] + bbox[3]) / 2)
    aspect = ((bbox[3] - bbox[1]) / max((bbox[2] - bbox[0]) * math.cos(latitude_midpoint), 0.01))
    render_bounds = bbox
    if display_crs != "EPSG:4326":
        render_bounds = transform_bounds("EPSG:4326", display_crs, *bbox)
        aspect = (render_bounds[3] - render_bounds[1]) / (render_bounds[2] - render_bounds[0])
    height = max(128, min(limit, round(width * aspect)))
    destination = np.full((height, width), np.nan, dtype=np.float32)
    destination_valid = np.zeros((height, width), dtype=np.uint8)
    destination_transform = from_bounds(*render_bounds, width, height)
    source = np.asarray(grid.values, dtype=np.float32)
    reproject(
        source=source,
        destination=destination,
        src_transform=grid.transform,
        src_crs=grid.crs,
        dst_transform=destination_transform,
        dst_crs=display_crs,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.nearest if grid.resampling == "nearest" else Resampling.bilinear,
    )
    # Reproject validity separately with nearest-neighbor. Bilinear display
    # resampling must not bridge or invent values inside a source NoData hole.
    reproject(
        source=np.isfinite(source).astype(np.uint8),
        destination=destination_valid,
        src_transform=grid.transform,
        src_crs=grid.crs,
        dst_transform=destination_transform,
        dst_crs=display_crs,
        src_nodata=0,
        dst_nodata=0,
        resampling=Resampling.nearest,
    )
    destination[destination_valid == 0] = np.nan
    display_domain = np.ones(destination.shape, dtype=bool)
    if grid.display_geometry:
        from rasterio.features import geometry_mask
        geometry = transform_geom("EPSG:4326", display_crs, grid.display_geometry)
        display_domain = geometry_mask([geometry], destination.shape,
                                       destination_transform, invert=True)
        destination[~display_domain] = np.nan
    scale_key = "wind_storm" if layer == "wind" and (grid.extra_metadata or {}).get("wind_basis") == "sustained" else layer
    rgba = _rgba(destination, scale_key)
    rgba[~display_domain, 3] = 0
    image = Image.fromarray(rgba)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    finite = destination[np.isfinite(destination)]
    if not finite.size:
        raise WeatherDataError("The source has no valid pixels in the requested area and date", status_code=404)
    spatial_coverage = float(finite.size / max(1, int(display_domain.sum())))
    expected_samples = grid.expected_source_samples
    temporal_coverage = (
        min(1.0, len(grid.source_times) / expected_samples)
        if expected_samples and expected_samples > 0 else None
    )
    data_status = "complete"
    if spatial_coverage < 0.999999 or (temporal_coverage is not None and temporal_coverage < 1):
        data_status = "partial"
    return {
        "schema_version": "on-demand-weather-overlay/v1",
        "layer": layer,
        "image_url": "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"),
        "bounds": [[bbox[1], bbox[0]], [bbox[3], bbox[2]]],
        "metadata": {
            **(grid.extra_metadata or {}),
            "variable": grid.variable,
            "units": grid.units,
            "aggregation": grid.aggregation,
            "source_times": list(grid.source_times),
            "source_urls": list(grid.source_urls),
            "source_sample_count": len(grid.source_times),
            "expected_source_sample_count": expected_samples,
            "temporal_coverage_fraction": temporal_coverage,
            "spatial_coverage_fraction": spatial_coverage,
            "coverage_domain": "Florida land in viewport" if grid.display_geometry else "viewport rectangle",
            "spatial_missing_fraction": 1.0 - spatial_coverage,
            "data_status": data_status,
            "collection": grid.collection,
            "display_resampling": grid.resampling,
            "display_crs": display_crs,
            "image_width": width,
            "image_height": height,
            "value_min": float(np.nanmin(finite)) if finite.size else None,
            "value_max": float(np.nanmax(finite)) if finite.size else None,
            "legend": _legend_metadata(scale_key, grid.units, (grid.extra_metadata or {}).get("legend_title")),
            "warning": grid.warning,
            "missing_data_policy": "NoData is excluded from values and statistics, never treated as zero, and shown as gray hatching.",
            "persistence": "memory only; no raw or rendered files written",
        },
    }


class _MemoryCache:
    def __init__(self, max_items: int, ttl_seconds: int) -> None:
        self.max_items = max(0, max_items)
        self.ttl_seconds = max(0, ttl_seconds)
        self._items: OrderedDict[tuple[Any, ...], tuple[float, dict[str, Any]]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple[Any, ...]) -> dict[str, Any] | None:
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            created, value = item
            if time.monotonic() - created > self.ttl_seconds:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return value

    def put(self, key: tuple[Any, ...], value: dict[str, Any]) -> None:
        if not self.max_items or not self.ttl_seconds:
            return
        with self._lock:
            self._items[key] = (time.monotonic(), value)
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)


class OnDemandWeatherService:
    def __init__(
        self,
        providers: Mapping[str, WeatherProvider] | None = None,
        renderer: Callable[[RasterGrid, str, tuple[float, float, float, float]], dict[str, Any]] = render_overlay,
    ) -> None:
        self.providers = dict(providers or {
            "wind": HrrrWindProvider(),
            "precip": AorcPrecipProvider(),
        })
        if providers is None:
            try:
                from Agents.Hazard_Layers import register
                register(self.providers)   # hazard-specific inputs + index layers (append-only module)
            except Exception as exc:  # the base layers keep working if the hazard module cannot load
                self.hazard_layers_error = repr(exc)
        self.renderer = renderer
        self.cache = _MemoryCache(
            int(os.getenv("WEATHER_MEMORY_CACHE_ITEMS", "9")),
            int(os.getenv("WEATHER_MEMORY_CACHE_TTL_SECONDS", "900")),
        )
        self._county_lock = threading.Lock()
        self._county_grids = OrderedDict()
        self._grid_fetch_locks = {key: threading.Lock() for key in self.providers}
        self._snapshot_locks = {key: threading.Lock() for key in self.providers}

    def snapshot(self, layer: str, selected_date: str) -> dict[str, Any]:
        """One full-domain, Web Mercator image per layer/day, reusable at any zoom."""
        if layer not in self.providers:
            raise WeatherDataError("Unknown weather layer", status_code=404)
        try:
            parsed_date = date.fromisoformat(selected_date)
        except (TypeError, ValueError) as exc:
            raise WeatherDataError("date must use YYYY-MM-DD", status_code=400) from exc
        key = ("snapshot-v1", layer, parsed_date.isoformat())
        # Coalesce simultaneous browser/county-view requests, including PNG work.
        with self._snapshot_locks[layer]:
            cached = self.cache.get(key)
            if cached is not None:
                return cached
            grid = self._county_grid(layer, parsed_date, fetch=True)
            widths = {"wind": 1024, "precip": 1200}
            result = render_overlay(grid, layer, FLORIDA_BBOX,
                                    image_width=widths.get(layer, 1024), display_crs="EPSG:3857")
            result["date"] = parsed_date.isoformat()
            result["source"] = grid.collection or self.providers[layer].catalog_entry()["source"]
            result["metadata"]["render_scope"] = "Florida domain; independent of viewport"
            result["metadata"]["coverage_domain"] = "Florida land" if grid.display_geometry else "Florida bounding rectangle"
            self.cache.put(key, result)
            return result

    def _county_grid(self, layer, parsed_date, *, fetch=False):
        key = (layer, parsed_date.isoformat())
        with self._county_lock:
            cached = self._county_grids.get(key)
            if cached and time.monotonic() - cached[0] < 900:
                self._county_grids.move_to_end(key)
                return cached[1]
        if not fetch:
            return None
        # Never hold the shared cache lock across remote I/O: one cold source
        # must not block a cached layer, or another source's first request.
        with self._grid_fetch_locks[layer]:
            with self._county_lock:
                cached = self._county_grids.get(key)
                if cached and time.monotonic() - cached[0] < 900:
                    self._county_grids.move_to_end(key)
                    return cached[1]
            if parsed_date >= datetime.now(timezone.utc).date():
                try:
                    from Agents.Nhc_Live import nhc_first_forecast_layer as forecast_layer   # NHC storm wind when an active Atlantic cyclone affects Florida, else NBM
                except Exception:
                    from Agents.Forecast_Weather import forecast_layer
                grid = forecast_layer(layer, parsed_date, FLORIDA_BBOX) if layer in ("wind", "precip") else self.providers[layer].fetch(parsed_date, FLORIDA_BBOX)
            else:
                grid = self.providers[layer].fetch(parsed_date, FLORIDA_BBOX)
            with self._county_lock:
                self._county_grids[key] = (time.monotonic(), grid)
                while len(self._county_grids) > 4:
                    self._county_grids.popitem(last=False)
            return grid

    def counties(self, layer: str, selected_date: str) -> dict[str, Any]:
        from Agents.Weather_Counties import county_summary
        if layer not in self.providers:
            raise WeatherDataError("Unknown county weather layer", status_code=404)
        try:
            parsed_date = date.fromisoformat(selected_date)
        except (TypeError, ValueError) as exc:
            raise WeatherDataError("date must use YYYY-MM-DD", status_code=400) from exc
        key = ("counties", layer, parsed_date.isoformat())
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        if layer == "hindex":   # county H uses the county wind (90th percentile) and rain, the values behind the loss model (Agents/County_Daily_Index.py)
            from Agents.County_Daily_Index import county_h_collection
            try:
                result = county_h_collection(parsed_date.isoformat())
            except ValueError as exc:
                raise WeatherDataError(str(exc), status_code=404) from exc
            self.cache.put(key, result)
            return result
        if layer == "findex":   # county Fz from the farmland cells and county cloud of the research table (Agents/County_Daily_Freeze.py)
            from Agents.County_Daily_Freeze import county_f_collection
            try:
                result = county_f_collection(parsed_date.isoformat())
            except ValueError as exc:
                raise WeatherDataError(str(exc), status_code=404) from exc
            self.cache.put(key, result)
            return result
        if layer == "dindex":   # county Dz: research table to 2026-10-09, other dates computed once from gridMET (Agents/County_Daily_Drought.py)
            from Agents.County_Daily_Drought import county_d_collection
            try:
                result = county_d_collection(parsed_date.isoformat())
            except ValueError as exc:
                raise WeatherDataError(str(exc), status_code=404) from exc
            self.cache.put(key, result)
            return result
        grid = self._county_grid(layer, parsed_date, fetch=True)
        result = county_summary(grid, layer, parsed_date.isoformat())
        result["source"] = grid.collection or self.providers[layer].catalog_entry()["source"]
        self.cache.put(key, result)
        return result

    def catalog(self) -> dict[str, Any]:
        forecast_sources = {
            "wind": "NHC official forecast track/wind radii when an active Atlantic storm puts >=10 m/s on Florida that day, otherwise NOAA NBM core 10 m gust",
            "precip": "NOAA NBM core six-hour QPF, with AORC or archived NBM for preceding completed days",
            "hindex": "wind as above (NHC storm field, else NBM gust ÷1.3) + NBM daily QPF",
            "tmin": "NOAA NBM 12-h minimum temperature, lowered by 1.2 °C on cool nights (2.7 °C beyond 5.5 days), calibrated against PRISM",
            "cloud": "NOAA NBM total cloud cover (night mean); also fills the last ~5 days behind ERA5",
            "findex": "NBM minimum temperature + NBM night cloud on the PRISM grid",
            "deficit": "gridMET observed to the latest day, then NBM rain + climatological PET",
            "heat": "gridMET observed to the latest day, then NBM daily maximum temperature",
            "dindex": "half-year to date, April–September or October–March (forecast days use NBM rain/Tmax + climatological PET)",
        }
        return {
            "schema_version": "on-demand-weather-catalog/v1",
            "domain": {"name": "Florida", "bbox": list(FLORIDA_BBOX)},
            "layers": [{**provider.catalog_entry(), "forecast_source": forecast_sources.get(key) or provider.catalog_entry().get("forecast_source"),
                        "forecast_availability": "today through UTC today + 7 days"}
                       for key, provider in self.providers.items()],
            "request_policy": "A source is contacted only after its layer is enabled for a selected date.",
            "forecast_policy": {"window": "today and next seven UTC calendar days", "wind_and_rain": "NOAA NBM"},
            "storage_policy": "No raw source object or overlay is persisted to local disk.",
        }

    def overlay(self, layer: str, selected_date: str, bbox: Iterable[float] = FLORIDA_BBOX) -> dict[str, Any]:
        provider = self.providers.get(layer)
        if provider is None:
            raise WeatherDataError("layer must be one of: " + ", ".join(self.providers), status_code=404)
        try:
            parsed_date = date.fromisoformat(selected_date)
        except (TypeError, ValueError) as exc:
            raise WeatherDataError("date must use YYYY-MM-DD", status_code=400) from exc
        checked_bbox = _validate_bbox(bbox)
        cache_key = (layer, parsed_date.isoformat(), *checked_bbox)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        grid = self._county_grid(layer, parsed_date)
        if grid is None:
            if parsed_date >= datetime.now(timezone.utc).date():
                try:
                    from Agents.Nhc_Live import nhc_first_forecast_layer as forecast_layer   # NHC storm wind when an active Atlantic cyclone affects Florida, else NBM
                except Exception:
                    from Agents.Forecast_Weather import forecast_layer
                grid = forecast_layer(layer, parsed_date, checked_bbox)
            else:
                grid = provider.fetch(parsed_date, checked_bbox)
        result = self.renderer(grid, layer, checked_bbox)
        result["date"] = parsed_date.isoformat()
        result["source"] = grid.collection or provider.catalog_entry()["source"]
        self.cache.put(cache_key, result)
        return result


_SERVICE: OnDemandWeatherService | None = None
_SERVICE_LOCK = threading.Lock()


def get_weather_service() -> OnDemandWeatherService:
    global _SERVICE
    if _SERVICE is None:
        with _SERVICE_LOCK:
            if _SERVICE is None:
                _SERVICE = OnDemandWeatherService()
    return _SERVICE
