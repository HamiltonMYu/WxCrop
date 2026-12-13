"""Daily (UTC) AORC rain on its native grid, and Florida-land averaging of one grid onto another.

Used by the hurricane index (daily rain), the seven-day rain forecast layer and the county loss inputs.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from Agents.On_Demand_Weather import AorcPrecipProvider, WeatherDataError, _coord_slice, _grid_from_xy


def ending_hours(day, step=1):
    return np.datetime64(day, "h") + np.arange(step, 25, step).astype("timedelta64[h]")


def require_times(actual, expected, label):
    if not np.array_equal(np.asarray(actual).astype("datetime64[ns]"), expected.astype("datetime64[ns]")):
        raise WeatherDataError(f"{label}: all {len(expected)} ending-day samples are required; this day is not complete", status_code=404)


def _strings(times):
    return tuple(str(np.datetime_as_string(t, unit="h")) + "Z" for t in times)


def _reduce(values):
    # Keep decoded hourly precision through sums (including year-boundary parts).
    # Premature float32 rounding can turn a true 50 mm day into 49.999996 mm.
    a = np.asarray(values, dtype=np.float64)
    a = np.where(np.isfinite(a) & (a >= 0), a, np.nan)
    return a.sum(axis=0, dtype=np.float64)


class AorcDailyRain(AorcPrecipProvider):
    def fetch(self, day, bbox):
        times = ending_hours(day)
        fields, stamps, urls = [], [], []
        x = y = None
        for year in sorted({int(str(t)[:4]) for t in times}):
            with self._year_store(year) as ds:
                wanted = times[np.array([int(str(t)[:4]) == year for t in times])]
                ys = _coord_slice(ds.latitude.values, bbox[1], bbox[3], padding=1)
                xs = _coord_slice(ds.longitude.values, bbox[0], bbox[2], padding=1)
                try:
                    part = ds.APCP_surface.sel(time=wanted).isel(latitude=ys, longitude=xs)
                except KeyError as exc:
                    raise WeatherDataError("AORC: the selected day does not have all 24 hours", status_code=404) from exc
                require_times(part.time.values, wanted, "AORC rain")
                if part.attrs.get("units") not in ("kg/m^2", "mm"):
                    raise WeatherDataError("AORC precipitation units changed")
                px, py = ds.longitude.values[xs], ds.latitude.values[ys]
                if x is not None and (not np.array_equal(x, px) or not np.array_equal(y, py)):
                    raise WeatherDataError("AORC grid changed within the requested day")
                x, y = px, py
                fields.append(_reduce(part.transpose("time", "latitude", "longitude").values))
                stamps.extend(part.time.values)
                urls.append(f"s3://{self.bucket}/{year}.zarr")
        require_times(stamps, times, "AORC rain")
        return _grid_from_xy(np.sum(fields, axis=0), x, y, crs="EPSG:4326", units="mm",
            variable="APCP_surface", aggregation="24-hour precipitation sum", source_times=_strings(times),
            source_urls=urls, expected_source_samples=24, collection="AORC v1.1", resampling="nearest")


def _land_mask(grid):
    from rasterio.features import geometry_mask
    from rasterio.warp import transform_geom
    feature = json.loads((Path(__file__).parent / "data/florida_boundary.geojson").read_text())
    geom = transform_geom("EPSG:4326", grid.crs, feature["geometry"])
    return geometry_mask([geom], grid.values.shape, grid.transform, invert=True)


def _land_average(source, target, threshold):
    """Average native thresholded cells on Florida land; preserve missingness."""
    from rasterio.warp import reproject
    from rasterio.enums import Resampling
    from rasterio.transform import array_bounds
    land = _land_mask(source)
    valid = land & np.isfinite(source.values) & (source.values >= 0)
    values = np.where(valid, np.where(source.values >= threshold, source.values, 0), np.nan).astype("float32")
    result = np.full(target.values.shape, np.nan, dtype="float32")
    coverage = np.zeros_like(result)
    options = dict(src_transform=source.transform, src_crs=source.crs,
                   dst_transform=target.transform, dst_crs=target.crs, resampling=Resampling.average)
    reproject(values, result, src_nodata=np.nan, dst_nodata=np.nan, **options)
    reproject(np.where(land, valid.astype("float32"), np.nan), coverage,
              src_nodata=np.nan, dst_nodata=np.nan, **options)
    result[~np.isfinite(coverage) | (coverage < 0.999999)] = np.nan
    # Do not report a partial coastal AORC cell as a complete Florida-land mean.
    if str(source.crs) == "EPSG:4326":
        left, bottom, right, top = array_bounds(*source.values.shape, source.transform)
        rr, cc = np.indices(result.shape)
        tx, ty = target.transform.c + cc * target.transform.a, target.transform.f + rr * target.transform.e
        result[(tx < left) | (tx + target.transform.a > right) | (ty > top) | (ty + target.transform.e < bottom)] = np.nan
    return result
