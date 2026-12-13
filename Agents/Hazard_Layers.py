"""Hazard-specific weather input layers and hazard index layers (grid), 2004-present, fetched on demand.

Hurricane: wind (HRRR >= 2014-07-30, ERA5 before), precip (existing AORC 7-day), hindex (H = pressure law x rain amplifier).
Freeze:    tmin (PRISM 4 km daily minimum, cached under AO_freeze/prism_tmin), cloud (ERA5 night-mean total cloud cover), findex (Fz).
Drought:   deficit (gridMET SPEI-120 deficit), heat (30-day degree-days above 32 C), dindex (season-to-date Dz).
All providers implement the WeatherProvider protocol used by OnDemandWeatherService. Append-only module; remove the registration call to unplug.
"""
from __future__ import annotations

import io
import json
import os
import threading
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from Agents import Fz_Tiers as _FZ_TIERS

from Agents.On_Demand_Weather import (
    FLORIDA_BBOX, RasterGrid, WeatherDataError, _coord_slice, _grid_from_xy, HrrrWindProvider,
)

ROOT = Path(__file__).resolve().parents[1]
LM = ROOT / "Florida_Agriculture" / "causal_inference" / "loss_model_master_2026-10-04"
ARCO_URL = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3"
HRRR_START = date(2014, 7, 30)
_LOCK = threading.Lock()
_ARCO: dict[str, Any] = {}


def _arco():
    with _LOCK:
        if "ds" not in _ARCO:
            import fsspec
            import xarray as xr
            _ARCO["ds"] = xr.open_zarr(fsspec.get_mapper(ARCO_URL), consolidated=True, chunks=None)
        return _ARCO["ds"]


def _arco_block(variable: str, start: np.datetime64, hours: int, bbox) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    ds = _arco()
    last = np.datetime64(ds.attrs["valid_time_stop_era5t"], "D") + np.timedelta64(23, "h")
    times = start + np.arange(hours) * np.timedelta64(1, "h")
    if times[-1] > last:
        raise WeatherDataError(f"ERA5 (ARCO) ends at {str(last)[:13]}Z; the selected date is beyond it", status_code=404)
    ys = _coord_slice(ds.latitude.values, bbox[1], bbox[3], padding=1)
    xs = _coord_slice(ds.longitude.values, bbox[0] + 360, bbox[2] + 360, padding=1)
    part = ds[variable].sel(time=times).isel(latitude=ys, longitude=xs)
    return part.values.astype("float32"), ds.longitude.values[xs] - 360, ds.latitude.values[ys], [str(t)[:16] for t in times]


# ---------------------------------------------------------------- NBM forecast fields (temperature, cloud) and reprojection helpers
import requests
from collections import OrderedDict


class _NbmExtra:
    """NOAA NBM core fields not used by the base forecast module: 12-h TMIN/TMAX and instantaneous total cloud cover.
    Runs are searched newest-first among cycles issued before `latest_before`, so the same code serves forecasts and recent archived days."""
    base = os.getenv("NBM_FORECAST_BASE_URL", "https://noaa-nbm-grib2-pds.s3.amazonaws.com").rstrip("/")

    def __init__(self) -> None:
        self.session = requests.Session(); self.cache: OrderedDict = OrderedDict(); self.lock = threading.RLock()

    def _read(self, issue: datetime, lead: int, suffix: str):
        from rasterio.io import MemoryFile
        from rasterio.warp import transform_bounds
        from rasterio.windows import Window, from_bounds
        key = (issue.isoformat(), lead, suffix)
        with self.lock:
            if key in self.cache: self.cache.move_to_end(key); return self.cache[key]
        url = f"{self.base}/blend.{issue:%Y%m%d}/{issue:%H}/core/blend.t{issue:%H}z.core.f{lead:03d}.co.grib2"
        idx = self.session.get(url + ".idx", timeout=(10, 30))
        if idx.status_code != 200: raise WeatherDataError(f"NBM inventory unavailable ({idx.status_code})", status_code=404)
        lines = idx.text.splitlines(); m = [i for i, l in enumerate(lines) if l.endswith(suffix)]
        if len(m) != 1 or m[0] + 1 >= len(lines): raise WeatherDataError("NBM field not in this run", status_code=404)
        a, b = int(lines[m[0]].split(":", 2)[1]), int(lines[m[0] + 1].split(":", 2)[1])
        r = self.session.get(url, headers={"Range": f"bytes={a}-{b-1}"}, timeout=(10, 60)); r.raise_for_status()
        with MemoryFile(r.content) as mf, mf.open() as ds:
            left, bottom, right, top = transform_bounds("EPSG:4326", ds.crs, *FLORIDA_BBOX, densify_pts=21)
            w = from_bounds(left, bottom, right, top, ds.transform).round_offsets().round_lengths().intersection(Window(0, 0, ds.width, ds.height))
            data = np.asarray(ds.read(1, window=w, masked=True).filled(np.nan), dtype="float32"); out = (data, ds.window_transform(w), ds.crs)
        with self.lock:
            self.cache[key] = out
            while len(self.cache) > 40: self.cache.popitem(last=False)
        return out

    def get_many(self, ends: list[datetime], kind: str):
        """Fields valid at the given end times, all from ONE run (newest run issued early enough). kind: tmin / tmax (12-h window), tcdc (instantaneous), apcp (6-h accumulation).
        Returns (list of arrays, transform, crs, issue)."""
        now = datetime.now(timezone.utc); min_lead = {"tmin": 12, "tmax": 12, "tcdc": 1, "apcp": 6}[kind]
        t = min(now, min(ends) - timedelta(hours=min_lead)).replace(minute=0, second=0, microsecond=0); t -= timedelta(hours=t.hour % 6); last_err = None
        for _ in range(20):
            leads = [int((e - t).total_seconds() // 3600) for e in ends]
            if all(min_lead <= L <= 240 for L in leads):
                try:
                    arrs = []
                    for L in leads:
                        suffix = {"tmin": f":TMIN:2 m above ground:{L-12}-{L} hour min fcst:", "tmax": f":TMAX:2 m above ground:{L-12}-{L} hour max fcst:", "tcdc": f":TCDC:surface:{L} hour fcst:", "apcp": f":APCP:surface:{L-6}-{L} hour acc fcst:"}[kind]
                        v, tr, crs = self._read(t, L, suffix)
                        if kind in ("tmin", "tmax") and np.nanmean(v) > 100: v = v - 273.15
                        arrs.append(v)
                    return arrs, tr, crs, t
                except (WeatherDataError, requests.RequestException) as exc: last_err = exc
            t -= timedelta(hours=6)
        raise WeatherDataError(f"NBM {kind} guidance not available for {ends[0]:%Y-%m-%d %HZ}: {last_err}", status_code=404)


_NBM = _NbmExtra()


def _reproject_to(values, transform, crs, template: RasterGrid, how: str = "bilinear") -> np.ndarray:
    from rasterio.enums import Resampling
    from rasterio.warp import reproject
    dst = np.full(template.values.shape, np.nan, "float32")
    reproject(np.asarray(values, "float32"), dst, src_transform=transform, src_crs=crs, dst_transform=template.transform, dst_crs=template.crs, src_nodata=np.nan, dst_nodata=np.nan,
              resampling=Resampling.average if how == "average" else Resampling.bilinear)
    return dst


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def _within_forecast_window(day: date) -> None:
    """A date past the forecast window is refused with the window itself, before any guidance is requested."""
    if day > _utc_today() + timedelta(days=7): raise WeatherDataError("Forecast dates must be today or within the next seven UTC calendar days", status_code=404)


def _dt(day: date, hour: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(hours=hour)


NBM_TMIN_SHIFT_C = (1.2, 2.7)   # degC, leads <= 132 h and beyond; calibrated 2026-11-18 (loss_model_master_2026-10-04/BB_nbm_tmin_debias/calibration.json)


def _nbm_tmin_debias(v: np.ndarray, lead_hours: float) -> np.ndarray:
    """Lower the NBM 2 m minimum temperature so that the forecast issues the lowest freeze tier as often as the PRISM analysis does: 1.2 degC at leads to 132 h, 2.7 degC beyond,
    fading out between 10 and 15 degC where it does not matter for freeze. Calibrated on all Nov-Mar nights of 2020/21-2025/26 over the farmland cells (BB_nbm_tmin_debias): NBM runs
    about 1 degC warm against PRISM where it forecasts 0-6 degC, and a forecast smoother than the analysis under-counts cells below their design temperature. Until 2026-11-18 the
    amounts were 3.0 and 3.6 degC, estimated on cells selected by their observed temperature, which doubled the forecast frequency of the freeze tiers."""
    bias = NBM_TMIN_SHIFT_C[0] if lead_hours <= 132 else NBM_TMIN_SHIFT_C[1]
    return v - bias * np.clip((15.0 - v) / 5.0, 0.0, 1.0)


def _nbm_tmin_morning(day: date, template: RasterGrid):
    """Morning low of `day` (NBM 12-h min ending 12Z) on `template`, degC. Returns (array, issue)."""
    (v,), tr, crs, issue = _NBM.get_many([_dt(day, 12)], "tmin"); lead = (_dt(day, 12) - issue).total_seconds() / 3600
    return _reproject_to(_nbm_tmin_debias(v, lead), tr, crs, template), issue


def _nbm_tcdc_night(day: date, template: RasterGrid):
    """Mean NBM total cloud cover at 12Z d, 18Z d, 00Z d+1, 06Z d+1 (the 12Z..11Z night window), percent."""
    vs, tr, crs, issue = _NBM.get_many([_dt(day, h) for h in (12, 18, 24, 30)], "tcdc"); return _reproject_to(np.nanmean(np.stack(vs), axis=0), tr, crs, template), issue


def _nbm_tmax_day(day: date, template: RasterGrid):
    """Daytime maximum of `day` (NBM 12-h max ending 00Z d+1) on `template`, degC."""
    (v,), tr, crs, issue = _NBM.get_many([_dt(day, 24)], "tmax"); return _reproject_to(v, tr, crs, template), issue


def _nbm_rain_day(day: date, template: RasterGrid):
    """Rain over UTC day `day` (four 6-h NBM accumulations) on `template`, mm. Returns (array, issue)."""
    vs, tr, crs, issue = _NBM.get_many([_dt(day, h) for h in (6, 12, 18, 24)], "apcp"); return _reproject_to(np.nansum(np.stack(vs), axis=0), tr, crs, template, "average"), issue


def _require_2004(day: date, layer: str) -> None:
    """The freeze index, SPEI deficit, heat and drought index are validated and cataloged from 2004-01-01; earlier days get a clear message instead of a low-level array error."""
    if day < date(2004, 1, 1):
        raise WeatherDataError(f"{layer} coverage starts 2004-01-01; {day.isoformat()} is before that", status_code=404)


# ---------------------------------------------------------------- hurricane inputs
class WindAnyDateProvider:
    """Daily maximum gust: HRRR 3 km from 2014-07-30, ERA5 0.25 deg (ARCO) before that."""
    key = "wind"

    def __init__(self) -> None:
        self.hrrr = HrrrWindProvider()

    def catalog_entry(self) -> dict[str, Any]:
        e = self.hrrr.catalog_entry()
        e["source"] = "NOAA HRRR (2014-07-30 onward); ECMWF ERA5 via Google ARCO (1940 to 2014-07-29)"
        e["availability"] = [{"start": "1940-01-01", "end": "near-present"}]
        return e

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        if selected_date >= HRRR_START:
            return self.hrrr.fetch(selected_date, bbox)
        v, lon, lat, times = _arco_block("instantaneous_10m_wind_gust", np.datetime64(selected_date.isoformat(), "h"), 24, bbox)
        return _grid_from_xy(np.nanmax(v, axis=0), lon, lat, crs="EPSG:4326", units="m s-1", variable="instantaneous_10m_wind_gust", aggregation="daily maximum of hourly analyses",
                             source_times=times, source_urls=(ARCO_URL,), expected_source_samples=24, collection="ERA5 (ARCO) instantaneous 10 m gust", warning="ERA5 0.25 deg underestimates hurricane-core winds")


class HurdatFirstWindProvider:
    """Wind layer: on days a tropical cyclone put >= 10 m/s on Florida (HURDAT2 best track, 2004 onward) the HURDAT2 parametric sustained-wind field
    (the field behind the county hazard index H); on every other day the model gust of WindAnyDateProvider (HRRR from 2014-07-30, ERA5 before).
    Same profile code as the NHC forecast path (Agents/Nhc_Live.day_max_field); unit of the storm field is sustained wind, flagged wind_basis='sustained'."""
    key = "wind"
    FIRST_YEAR = 2004          # HURDAT2 carries 34/50/64 kt wind radii from 2004, and the loss model was fitted on 2004-2024

    def __init__(self, base=None) -> None:
        self.base = base or WindAnyDateProvider(); self._storms = None; self._lock = threading.Lock(); self._cache: dict = {}

    path = ROOT / "Florida_Agriculture" / "causal_inference" / "exposure_pilot_2026-09-05" / "raw" / "nhc_hurdat2" / "hurdat2-1851-2025-02272026.txt"

    def _load(self):
        with self._lock:
            if self._storms is not None:
                return self._storms
            from datetime import timezone as _tz
            from Agents.Nhc_Live import Pt
            storms: dict = {}; cur = None
            if self.path.exists():
                for line in self.path.read_text().splitlines():
                    if line[:2] in ("AL", "EP", "CP"):
                        parts = [x.strip() for x in line.split(",")]; cur = (parts[0], parts[1]); storms[cur] = []; continue
                    if cur is None:
                        continue
                    q = [x.strip() for x in line.split(",")]
                    if len(q) < 8:
                        continue
                    t = datetime(int(q[0][:4]), int(q[0][4:6]), int(q[0][6:8]), int(q[1][:2]), int(q[1][2:]), tzinfo=_tz.utc)
                    lat = float(q[4][:-1]) * (1 if q[4].endswith("N") else -1); lon = float(q[5][:-1]) * (-1 if q[5].endswith("W") else 1)
                    vmax = float(q[6])

                    def f(i):
                        try:
                            v = float(q[i]); return v if v > 0 else np.nan
                        except (IndexError, ValueError):
                            return np.nan
                    storms[cur].append(Pt(t, lat, lon, vmax if vmax > 0 else np.nan, {34: [f(8), f(9), f(10), f(11)], 50: [f(12), f(13), f(14), f(15)], 64: [f(16), f(17), f(18), f(19)]}, f(20)))
            self._storms = {k: [p for p in v if not np.isnan(p.vmax)] for k, v in storms.items() if k[0].startswith("AL")}
            return self._storms

    def catalog_entry(self) -> dict[str, Any]:
        e = self.base.catalog_entry()
        e["label"] = "Wind (HURDAT2 storm field on storm days, else HRRR gust)"
        e["source"] = "NOAA NHC HURDAT2 best-track parametric sustained wind (2004 onward, days a cyclone puts >= 10 m/s on Florida); otherwise NOAA HRRR gust (2014-07-30 onward) or ECMWF ERA5 gust (before)"
        return e

    @staticmethod
    def _fine(pts, lo, hi, step_min: int = 15):
        """Track points every `step_min` minutes around the day (the field is a daily maximum over positions; hourly steps leave visible rings)."""
        from Agents.Nhc_Live import Pt, _lerp
        first = max([i for i, p in enumerate(pts) if p.t <= lo], default=0); last = min([i for i, p in enumerate(pts) if p.t >= hi], default=len(pts) - 1)
        seg = pts[first:last + 1]; out = []
        for a, b in zip(seg[:-1], seg[1:]):
            n = max(1, int(round((b.t - a.t).total_seconds() / 60 / step_min)))
            for k in range(n):
                w = k / n
                out.append(Pt(a.t + (b.t - a.t) * w, _lerp(a.lat, b.lat, w), _lerp(a.lon, b.lon, w), _lerp(a.vmax, b.vmax, w),
                              {th: [_lerp(a.radii[th][q], b.radii[th][q], w) for q in range(4)] for th in (34, 50, 64)}, _lerp(a.rmw_nm, b.rmw_nm, w)))
        out.append(seg[-1])
        return out

    def _storm_field(self, selected_date: date, bbox):
        from rasterio.transform import Affine
        from Agents.Nhc_Live import day_max_field, GRID_STEP, MIN_FL_WIND
        west, south, east, north = bbox
        lons = west + GRID_STEP * (np.arange(int(round((east - west) / GRID_STEP))) + 0.5); lats = north - GRID_STEP * (np.arange(int(round((north - south) / GRID_STEP))) + 0.5)
        lon, lat = np.meshgrid(lons, lats); field = None; used = []
        lo = datetime(selected_date.year, selected_date.month, selected_date.day, tzinfo=timezone.utc); hi = lo + timedelta(days=1)
        for (sid, name), pts in self._load().items():
            if len(pts) < 2 or not any(lo <= p.t < hi for p in pts):
                continue
            f = day_max_field(self._fine(pts, lo, hi), selected_date, lon, lat)
            if f is None or float(np.nanmax(f)) < MIN_FL_WIND:
                continue
            field = f if field is None else np.maximum(field, f); used.append({"id": sid, "name": name.title()})
        if field is None:
            return None
        return field.astype("float32"), Affine(GRID_STEP, 0, west, 0, -GRID_STEP, north), used

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        if self.FIRST_YEAR <= selected_date.year and selected_date < _utc_today() and selected_date <= date(2025, 12, 31):
            key = (selected_date, tuple(round(float(b), 3) for b in bbox))
            with self._lock:
                hit = self._cache.get(key, "miss")
            if hit == "miss":
                try:
                    hit = self._storm_field(selected_date, tuple(bbox))
                except Exception:
                    hit = None      # never let a best-track problem break the gust layer
                with self._lock:
                    self._cache[key] = hit
                    while len(self._cache) > 6:
                        self._cache.pop(next(iter(self._cache)))
            if hit is not None:
                values, transform, used = hit
                names = ", ".join(f"{u['name']} ({u['id']})" for u in used)
                return RasterGrid(values=values, transform=transform, crs="EPSG:4326", units="m s-1", variable="hurdat_parametric_sustained_wind", aggregation="daily maximum of HURDAT2 parametric sustained wind",
                                  source_times=tuple(u["id"] for u in used), source_urls=("https://www.nhc.noaa.gov/data/hurdat/",), expected_source_samples=len(used),
                                  collection="HURDAT2 best track parametric wind field: " + names, resampling="bilinear",
                                  warning="best-track wind field built from the NHC post-season track, intensity and wind radii (a model of the storm); sustained 1-minute wind",
                                  extra_metadata={"wind_source": "HURDAT2", "wind_basis": "sustained", "storms": used, "data_kind": "historical",
                                                  "legend_title": "HURDAT2 storm wind field (sustained, 1-min)"})
        return self.base.fetch(selected_date, bbox)


def _daily_rain_on(grid: RasterGrid, day: date) -> tuple[np.ndarray, str]:
    """Daily rain (mm) on `grid`: AORC; if its archive is missing (all of 2026) gridMET; if that is missing too, NBM guidance; else NaN."""
    from Agents.Daily_Rain import AorcDailyRain
    if day < _utc_today():
        try:
            r = AorcDailyRain().fetch(day, FLORIDA_BBOX)
            return _reproject_to(np.where(np.isfinite(r.values), r.values, np.nan), r.transform, r.crs, grid, "average"), "AORC"
        except WeatherDataError:
            pass
        try:
            pr = _GridMet.day_grid(day, "pr")
            if pr is not None: return _reproject_to(pr.values, pr.transform, pr.crs, grid, "average"), "gridMET precipitation"
        except WeatherDataError:
            pass
    try:
        r, _ = _nbm_rain_day(day, grid); return r, "NBM guidance"
    except WeatherDataError:
        return np.full(grid.values.shape, np.nan, "float32"), "none"


class HurricaneIndexProvider:
    """Grid H = ((w/1.3 - w0)+/15)^rho * exp(a r~): model-wind approximation of the county index (HURDAT p90 on storm days)."""
    key = "hindex"

    def __init__(self) -> None:
        P = json.loads((LM / "AH_new_S" / "final_results.json").read_text())["final_params"]
        self.w0, self.rho, self.a = P["w0_ms"], P.get("rho", 2.0), P["a_rain"]; self.mu, self.sd = P["r_standardization"]["mean_log1p_rmax"], P["r_standardization"]["sd_log1p_rmax"]; self.wind = HurdatFirstWindProvider()

    def catalog_entry(self) -> dict[str, Any]:
        return {"key": self.key, "label": "Hurricane hazard H (weather-only)", "source": "HRRR/ERA5 gust ÷ 1.3 and AORC daily rain", "variable": f"H = ((w-{self.w0:.2f})+/15)^{self.rho:g} · exp({self.a:.3f} r~)", "native_resolution": "wind grid (3 km / 0.25 deg)",
                "display_aggregation": "daily", "availability": [{"start": "1979-02-01", "end": "near-present"}], "lazy": True, "persistence": "memory only",
                "note": "Grid H uses the HURDAT2 parametric wind field on storm days (2004 onward) and model gusts divided by 1.3 on other days; the county index takes the county 90th percentile of the same day's field."}

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        if selected_date >= _utc_today():
            from Agents.Nhc_Live import nhc_first_forecast_layer
            g = nhc_first_forecast_layer("wind", selected_date, bbox); fc = True   # NHC storm wind if an active Atlantic cyclone affects Florida that day, else NBM
        else:
            g = self.wind.fetch(selected_date, bbox); fc = False
        w = g.values / (1.0 if (g.extra_metadata or {}).get("wind_basis") == "sustained" else 1.3); r, rsrc = _daily_rain_on(g, selected_date)
        rt = (np.log1p(np.nan_to_num(r, nan=np.expm1(self.mu))) - self.mu) / self.sd   # missing rain -> mean rain (neutral multiplier)
        H = (np.maximum(w - self.w0, 0) / 15) ** self.rho * np.exp(self.a * rt); H[~np.isfinite(g.values)] = np.nan
        return RasterGrid(values=H.astype("float32"), transform=g.transform, crs=g.crs, units="H", variable="hurricane_hazard_H", aggregation="daily", source_times=g.source_times, source_urls=g.source_urls + ("AORC",), expected_source_samples=g.expected_source_samples,
                          collection="H from " + (g.collection or "wind") + " + rain (" + rsrc + ")", resampling=g.resampling,
                          warning=(("forecast: " + ("NHC storm wind" if (g.extra_metadata or {}).get("wind_source") == "NHC" else "NBM gust") + " and NBM rain; ") if fc else "") + ("NHC official forecast wind field" if (g.extra_metadata or {}).get("wind_source") == "NHC" else "HURDAT2 best-track wind field (model, sustained)" if (g.extra_metadata or {}).get("wind_source") == "HURDAT2" else "model-wind approximation (under-reads tropical-cyclone cores)") + ("; rain unavailable, mean rain assumed" if rsrc == "none" else ""),
                          extra_metadata={"tiers": {"elevated": 1.0, "likely": 2.0, "severe": 4.0}, "data_kind": "forecast" if fc else "historical", "rain_source": rsrc, "wind_source": (g.extra_metadata or {}).get("wind_source")})


# ---------------------------------------------------------------- freeze inputs
class PrismTminProvider:
    """PRISM 4 km minimum temperature (NAD83), cached as Florida-cropped GeoTIFFs; downloaded on demand. The layer date is the night: the low is reached on the morning of the
    next day (PRISM day date + 1, which ends at 12Z), the same night as the cloud and Fz layers and the county freeze table."""
    key = "tmin"
    cache_dir = LM / "AO_freeze" / "prism_tmin"

    def catalog_entry(self) -> dict[str, Any]:
        return {"key": self.key, "label": "PRISM minimum temperature of the night (low on the next morning)", "source": "PRISM Climate Group, Oregon State University (4 km daily tmin)", "variable": "tmin", "native_resolution": "4 km, daily", "display_aggregation": "minimum of the night that starts on the date, reached on the morning of the next day",
                "availability": [{"start": "1981-01-01", "end": "yesterday (recent days provisional)"}], "forecast_source": "NOAA NBM 12-h minimum temperature, today to +7 days", "lazy": True, "persistence": "Florida-cropped GeoTIFF cached on disk"}

    def path(self, d: date) -> Path:
        return self.cache_dir / f"fl_tmin_{d:%Y%m%d}.tif"

    def ensure(self, d: date) -> Path:
        import requests, rasterio
        from rasterio.windows import from_bounds
        p = self.path(d)
        if p.exists(): return p
        if d >= datetime.now(timezone.utc).date(): raise WeatherDataError("PRISM daily tmin is available through yesterday only", status_code=404)
        url = f"https://data.prism.oregonstate.edu/time_series/us/an/4km/tmin/daily/{d.year}/prism_tmin_us_25m_{d:%Y%m%d}.zip"
        try:
            r = requests.get(url, timeout=120); r.raise_for_status(); zf = zipfile.ZipFile(io.BytesIO(r.content)); tif = next(n for n in zf.namelist() if n.endswith(".tif"))
        except Exception as exc:
            raise WeatherDataError(f"PRISM download failed for {d}: {exc}", status_code=404) from exc
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        with rasterio.open(io.BytesIO(zf.read(tif))) as src:
            w = from_bounds(-87.7, 24.4, -79.9, 31.1, src.transform); a = src.read(1, window=w); pr = src.profile; pr.update(height=a.shape[0], width=a.shape[1], transform=src.window_transform(w), compress="deflate", driver="GTiff")
            with rasterio.open(p, "w", **pr) as o: o.write(a, 1)
        return p

    def template(self) -> RasterGrid:
        import glob, rasterio
        f = sorted(glob.glob(str(self.cache_dir / "fl_tmin_*.tif")))
        if not f: self.ensure(date(2020, 1, 15)); f = sorted(glob.glob(str(self.cache_dir / "fl_tmin_*.tif")))
        with rasterio.open(f[-1]) as src:
            return RasterGrid(values=np.full((src.height, src.width), np.nan, "float32"), transform=src.transform, crs=src.crs.to_string(), units="°C", variable="tmin", aggregation="daily minimum", source_times=(), source_urls=(), expected_source_samples=1, collection="", resampling="nearest")

    def forecast(self, selected_date: date, why: str) -> RasterGrid:
        """Morning low of `selected_date` from NOAA NBM guidance, on the PRISM grid (PRISM is not yet published)."""
        import dataclasses
        t = self.template()
        try: v, issue = _nbm_tmin_morning(selected_date, t)
        except WeatherDataError as exc: raise WeatherDataError(f"{why}; NBM guidance also unavailable: {exc}", status_code=404) from exc
        return dataclasses.replace(t, values=v, source_times=(selected_date.isoformat(),), source_urls=(_NbmExtra.base,), collection="NOAA NBM 2 m minimum temperature (forecast guidance)",
                                   warning=f"NBM forecast guidance (run {issue:%Y-%m-%d %HZ}), not PRISM analysis; lowered by 1.2 °C on cool nights (2.7 °C beyond 5.5 days), calibrated against PRISM", extra_metadata={"data_kind": "forecast"})

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        """The night labelled `selected_date`: its low is reached on the morning of the next day."""
        import dataclasses
        _within_forecast_window(selected_date)
        m = selected_date + timedelta(days=1); g = self.fetch_morning(m, bbox)
        return dataclasses.replace(g, aggregation=f"minimum of the night of {selected_date.isoformat()}, low on the morning of {m.isoformat()}")

    def fetch_morning(self, selected_date: date, bbox) -> RasterGrid:
        """Morning low of `selected_date` (PRISM day selected_date)."""
        import rasterio
        if selected_date >= _utc_today(): return self.forecast(selected_date, "PRISM is published through yesterday")
        try: path = self.ensure(selected_date)
        except WeatherDataError as exc: return self.forecast(selected_date, str(exc))
        with rasterio.open(path) as src:
            a = src.read(1).astype("float32"); a[a == src.nodata] = np.nan
            return RasterGrid(values=a, transform=src.transform, crs=src.crs.to_string(), units="°C", variable="tmin", aggregation="daily minimum", source_times=(selected_date.isoformat(),), source_urls=("https://data.prism.oregonstate.edu/time_series/us/an/4km/tmin/daily/",), expected_source_samples=1, collection="PRISM 4 km daily tmin", resampling="nearest")


class CloudNightProvider:
    """ERA5 total cloud cover, mean over the night 12Z(d)..11Z(d+1), percent."""
    key = "cloud"

    def catalog_entry(self) -> dict[str, Any]:
        return {"key": self.key, "label": "ERA5 night-time cloud cover", "source": "ECMWF ERA5 via Google ARCO", "variable": "total_cloud_cover", "native_resolution": "0.25 deg, hourly", "display_aggregation": "mean over 12Z–11Z night window",
                "availability": [{"start": "1940-01-01", "end": "ERA5T (about 5 days behind)"}], "forecast_source": "NOAA NBM total cloud cover (also fills the last ~5 days)", "lazy": True, "persistence": "memory only"}

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        _within_forecast_window(selected_date)
        try: return self._era5(selected_date, bbox)
        except Exception as exc:
            if selected_date < _utc_today() - timedelta(days=30): raise   # old dates: ERA5 should exist, surface real errors
            return self._nbm(selected_date, exc)

    def _nbm(self, selected_date: date, why) -> RasterGrid:
        import dataclasses
        t = self._template()
        try: v, issue = _nbm_tcdc_night(selected_date, t)
        except WeatherDataError as exc: raise WeatherDataError(f"ERA5 cloud unavailable ({why}); NBM cloud also unavailable: {exc}", status_code=404) from exc
        return dataclasses.replace(t, values=v, source_times=(selected_date.isoformat(),), source_urls=(_NbmExtra.base,), collection="NOAA NBM total cloud cover (forecast/recent guidance)",
                                   warning=f"NBM cloud guidance (run {issue:%Y-%m-%d %HZ}); ERA5 not yet available", extra_metadata={"data_kind": "forecast"})

    @staticmethod
    def _template() -> RasterGrid:
        # same 0.25-degree ERA5 grid as the archive path, built from a cached day if possible; otherwise gridMET grid (4 km)
        return _GridMet.grid(np.full(np.shape(_GridMet.year(_utc_today().year)["pr"][0]), np.nan, "float32"), "%", "total_cloud_cover", "night mean (12Z to 11Z next day)", _utc_today(), "")

    def _era5(self, selected_date: date, bbox) -> RasterGrid:
        v, lon, lat, times = _arco_block("total_cloud_cover", np.datetime64(selected_date.isoformat(), "h") + np.timedelta64(12, "h"), 24, bbox)
        return _grid_from_xy(100 * np.nanmean(v, axis=0), lon, lat, crs="EPSG:4326", units="%", variable="total_cloud_cover", aggregation="night mean (12Z to 11Z next day)", source_times=times, source_urls=(ARCO_URL,), expected_source_samples=24, collection="ERA5 (ARCO) total cloud cover")


class FreezeIndexProvider:
    """Grid Fz in degC-equivalent: max(T_design_cell - tmin, 0) * exp(c * z_tcc / 2); T_design = cell p05 of winter nightly tmin 2004-2024 (PRISM)."""
    key = "findex"

    def __init__(self) -> None:
        P = json.loads((LM / "AO_freeze" / "fit_freeze_layer.json").read_text())["params"]; self.c, self.mu, self.sd = P["tcc_coef"], P["tcc_mean"], P["tcc_sd"]
        self.tmin = PrismTminProvider(); self.cloud = CloudNightProvider(); self._tdes = None

    def catalog_entry(self) -> dict[str, Any]:
        return {"key": self.key, "label": "Freeze hazard Fz (weather-only, °C-equivalent)", "source": "PRISM tmin + ERA5 night cloud", "variable": "Fz_C = (T_design − T_min)+ · exp(c·z_cloud/2), T_design = local p05 winter minimum", "native_resolution": "4 km",
                "display_aggregation": "nightly", "availability": [{"start": "2004-01-01", "end": "yesterday"}], "forecast_source": "NOAA NBM minimum temperature + cloud, today to +7 days", "lazy": True, "persistence": "memory only; design-temperature grid cached"}

    def design(self) -> np.ndarray:
        p = LM / "AO_freeze" / "prism_cell_design_p05.npy"
        if self._tdes is None:
            if p.exists(): self._tdes = np.load(p)
            else:
                import rasterio, glob
                stack = []
                for f in sorted(glob.glob(str(self.tmin.cache_dir / "fl_tmin_*.tif"))):
                    ymd = Path(f).stem[-8:]; y, m = int(ymd[:4]), int(ymd[4:6])
                    if 2004 <= y <= 2024 and m in (11, 12, 1, 2, 3):
                        with rasterio.open(f) as src: a = src.read(1).astype("float32"); a[a == src.nodata] = np.nan; stack.append(a)
                self._tdes = np.nanquantile(np.stack(stack), 0.05, axis=0).astype("float32"); np.save(p, self._tdes)
        return self._tdes

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        _require_2004(selected_date, "freeze hazard Fz")
        from rasterio.enums import Resampling
        from rasterio.warp import reproject
        g = self.tmin.fetch(selected_date, bbox); fc = (g.extra_metadata or {}).get("data_kind") == "forecast"
        tdes = self.design()
        if tdes.shape != g.values.shape: raise WeatherDataError("PRISM grid shape changed; design-temperature cache invalid", status_code=500)
        F = np.maximum(tdes - g.values, 0)
        try:
            c = self.cloud.fetch(selected_date, bbox); dst = np.full(g.values.shape, np.nan, "float32")
            reproject(c.values.astype("float32"), dst, src_transform=c.transform, src_crs=c.crs, dst_transform=g.transform, dst_crs=g.crs, src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.bilinear)
            z = (np.nan_to_num(dst / 100.0, nan=self.mu) - self.mu) / self.sd; mult = np.exp(self.c * z / 2); note = "clear-sky adjusted (" + ("NBM" if (c.extra_metadata or {}).get("data_kind") == "forecast" else "ERA5") + " cloud)"
            fc = fc or (c.extra_metadata or {}).get("data_kind") == "forecast"
        except WeatherDataError as exc:
            mult = 1.0; note = f"cloud unavailable ({exc}); unadjusted"
        Fz = F * mult; Fz[~np.isfinite(g.values)] = np.nan
        return RasterGrid(values=Fz.astype("float32"), transform=g.transform, crs=g.crs, units="°C-eq", variable="freeze_hazard_Fz", aggregation="nightly", source_times=g.source_times, source_urls=g.source_urls + (ARCO_URL,), expected_source_samples=1,
                          collection="Fz from PRISM tmin + ERA5 cloud", resampling="nearest", warning=(("forecast: NBM minimum temperature; " if fc else "") + note), extra_metadata={"tiers": dict(_FZ_TIERS.THRESHOLDS), "data_kind": "forecast" if fc else "historical"})


# ---------------------------------------------------------------- drought inputs (gridMET yearly cache)
class _GridMet:
    dir = LM / "AP_drought_heat" / "gridmet"
    _years: dict[int, dict[str, np.ndarray]] = {}
    _clim: dict[str, np.ndarray] | None = None
    _refresh_lock = threading.RLock()

    @classmethod
    def year(cls, y: int) -> dict[str, np.ndarray]:
        if y not in cls._years:
            p = cls.dir / f"gridmet_fl_{y}.npz"
            with cls._refresh_lock:   # one download at a time; a second request waits for the file instead of reading it half-written
                if not p.exists() or (y == datetime.now(timezone.utc).year and (datetime.now(timezone.utc) - datetime.fromtimestamp(p.stat().st_mtime, timezone.utc)).days >= 1):
                    cls.refresh(y)
            z = np.load(p); cls._years[y] = {k: z[k] for k in ("pr", "pet", "tmmx", "day", "lat", "lon")}
        return cls._years[y]

    @classmethod
    def refresh(cls, y: int) -> None:
        import xarray as xr
        out = {}
        for v, name in (("pr", "precipitation_amount"), ("pet", "potential_evapotranspiration"), ("tmmx", "air_temperature"), ("vpd", "mean_vapor_pressure_deficit"), ("srad", "surface_downwelling_shortwave_flux_in_air")):
            try:
                ds = xr.open_dataset(f"http://thredds.northwestknowledge.net:8080/thredds/dodsC/MET/{v}/{v}_{y}.nc", decode_times=True)
                # extent of the research extract (AP_drought_heat/extract_gridmet.py): every year must share one grid
                sub = ds[name].sel(lat=slice(31.2, 24.4), lon=slice(-87.8, -79.9)); out[v] = sub.values.astype("float32"); out["day"] = sub.day.values; out["lat"] = sub.lat.values; out["lon"] = sub.lon.values; ds.close()
            except Exception as exc:
                raise WeatherDataError(f"gridMET {v} {y} unavailable: {exc}", status_code=404) from exc
        cls.dir.mkdir(parents=True, exist_ok=True); tmp = cls.dir / f".gridmet_fl_{y}.partial.npz"
        np.savez_compressed(tmp, **out); os.replace(tmp, cls.dir / f"gridmet_fl_{y}.npz"); cls._years.pop(y, None)   # appears complete or not at all

    @classmethod
    def series(cls, start: date, end: date, var: str) -> tuple[np.ndarray, np.ndarray]:
        days, arrs = [], []
        for y in range(start.year, end.year + 1):
            z = cls.year(y); d = z["day"].astype("datetime64[D]"); m = (d >= np.datetime64(start)) & (d <= np.datetime64(end)); days.append(d[m]); arrs.append(z[var][m])
        return np.concatenate(days), np.concatenate(arrs)

    @classmethod
    def clim(cls) -> dict[str, np.ndarray]:
        p = cls.dir / "cell_climatology_2004_2024.npz"
        if cls._clim is None:
            if p.exists(): z = np.load(p); cls._clim = {k: z[k] for k in z.files}
            else:
                days, P = cls.series(date(2003, 9, 1), date(2024, 12, 31), "pr"); _, E = cls.series(date(2003, 9, 1), date(2024, 12, 31), "pet"); _, T = cls.series(date(2003, 9, 1), date(2024, 12, 31), "tmmx")
                bal = P - E; dd = np.maximum(T - 273.15 - 32, 0)
                def roll(a, w): c = np.cumsum(np.nan_to_num(a), axis=0); r = np.full_like(a, np.nan); r[w - 1:] = c[w - 1:] - np.vstack([np.zeros((1, *a.shape[1:])), c[:-w]]); return r
                b120, b30, h30 = roll(bal, 120), roll(bal, 30), roll(dd, 30); mon = (days.astype("datetime64[M]").astype(int) % 12) + 1; yr = days.astype("datetime64[Y]").astype(int) + 1970; ok = (yr >= 2004) & (yr <= 2024)
                out = {}
                for name, arr in (("b120", b120), ("b30", b30), ("h30", h30)):
                    mu = np.stack([np.nanmean(arr[ok & (mon == m)], axis=0) for m in range(1, 13)]); sd = np.stack([np.nanstd(arr[ok & (mon == m)], axis=0) for m in range(1, 13)]); out[name + "_mu"] = mu.astype("float32"); out[name + "_sd"] = sd.astype("float32")
                np.savez_compressed(p, **out); cls._clim = out
        return cls._clim

    @classmethod
    def day_grid(cls, day: date, var: str):
        """One observed gridMET day as a RasterGrid, or None if gridMET has not published it yet."""
        days, a = cls.series(day, day, var)
        if len(days) == 0: return None
        return cls.grid(a[0], "", var, "daily", day, "gridMET")

    @classmethod
    def pentad_clim(cls) -> dict[str, np.ndarray]:
        """Mean daily P, PET, Tmax by 5-day period of the year (2004-2024); used only to fill days that neither gridMET nor NBM covers."""
        p = cls.dir / "pentad_climatology_2004_2024.npz"
        if getattr(cls, "_pent", None) is None:
            if p.exists(): z = np.load(p); cls._pent = {k: z[k] for k in z.files}
            else:
                days, P = cls.series(date(2004, 1, 1), date(2024, 12, 31), "pr"); _, E = cls.series(date(2004, 1, 1), date(2024, 12, 31), "pet"); _, T = cls.series(date(2004, 1, 1), date(2024, 12, 31), "tmmx")
                doy = (days - days.astype("datetime64[Y]")).astype(int); pent = np.minimum(doy // 5, 72)
                out = {n: np.stack([np.nanmean(a[pent == k], axis=0) for k in range(73)]).astype("float32") for n, a in (("pr", P), ("pet", E), ("tmmx", T))}
                np.savez_compressed(p, **out); cls._pent = out
        return cls._pent

    @classmethod
    def grid(cls, values: np.ndarray, units: str, variable: str, aggregation: str, day: date, collection: str, extra=None) -> RasterGrid:
        z = cls.year(day.year)
        g = _grid_from_xy(values, z["lon"], z["lat"], crs="EPSG:4326", units=units, variable=variable, aggregation=aggregation, source_times=(day.isoformat(),), source_urls=("http://thredds.northwestknowledge.net:8080/thredds/dodsC/MET/",), expected_source_samples=1, collection=collection)
        import dataclasses; return dataclasses.replace(g, extra_metadata=extra)


def _z(arr, mu, sd):
    return (arr - mu) / np.where(sd > 0, sd, np.nan)


def _gm_extended(start: date, end: date):
    """gridMET P, PET, Tmax(K) for start..end. Days after the last published gridMET day (and up to today+7) are filled:
    P and Tmax from NBM guidance (climatology if NBM is missing), PET from the 2004-2024 climatology for that time of year.
    Returns (days, P, PET, T, info) with info = {"last_obs", "filled", "sources"}."""
    if end > _utc_today() + timedelta(days=7): raise WeatherDataError("Forecast dates must be today or within the next seven UTC calendar days", status_code=404)
    days, P = _GridMet.series(start, end, "pr"); _, E = _GridMet.series(start, end, "pet"); _, T = _GridMet.series(start, end, "tmmx")
    n = min(len(days), len(P), len(E), len(T)); days, P, E, T = days[:n], P[:n], E[:n], T[:n]
    info = {"last_obs": str(days[-1]) if n else None, "filled": 0, "sources": set()}
    first_missing = (days[-1].astype(object) + timedelta(days=1)) if n else start
    if first_missing > end: return days, P, E, T, info
    tmpl = _GridMet.grid(np.zeros(P.shape[1:], "float32"), "", "x", "x", end, "x")
    pc = _GridMet.pentad_clim(); fd, fP, fE, fT = [], [], [], []
    d = first_missing
    while d <= end:
        k = min((d - date(d.year, 1, 1)).days // 5, 72)
        try: rain, _ = _nbm_rain_day(d, tmpl); info["sources"].add("NBM rain")
        except WeatherDataError: rain = pc["pr"][k]; info["sources"].add("climatological rain")
        try: tx, _ = _nbm_tmax_day(d, tmpl); tx = tx + 273.15; info["sources"].add("NBM Tmax")
        except WeatherDataError: tx = pc["tmmx"][k]; info["sources"].add("climatological Tmax")
        fd.append(np.datetime64(d)); fP.append(np.where(np.isfinite(rain), rain, pc["pr"][k])); fT.append(np.where(np.isfinite(tx), tx, pc["tmmx"][k])); fE.append(pc["pet"][k]); d += timedelta(days=1)
    info["filled"] = len(fd); info["sources"].add("climatological PET")
    return np.concatenate([days, np.array(fd, "datetime64[D]")]), np.concatenate([P, np.stack(fP)]), np.concatenate([E, np.stack(fE)]), np.concatenate([T, np.stack(fT)]), info


def _fc_note(info: dict, what: str) -> tuple[str, dict]:
    if not info["filled"]: return "", {"data_kind": "historical"}
    return (f"{what}: gridMET observed through {info['last_obs']}; {info['filled']} later day(s) filled with " + ", ".join(sorted(info["sources"])) + " (forecast, lower confidence)",
            {"data_kind": "forecast", "last_observed": info["last_obs"], "filled_days": info["filled"]})


class DroughtDeficitProvider:
    key = "deficit"

    def catalog_entry(self) -> dict[str, Any]:
        return {"key": self.key, "label": "SPEI-120 deficit (gridMET)", "source": "gridMET (Abatzoglou 2013), P − grass reference ET, 120-day sum, standardized by cell and calendar month (2004–2024)", "variable": "max(−z(P−PET, 120 d), 0)", "native_resolution": "4 km, daily",
                "display_aggregation": "daily", "availability": [{"start": "2004-01-01", "end": "near-present (provisional)"}], "lazy": True, "persistence": "yearly Florida subset cached on disk"}

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        _require_2004(selected_date, "SPEI-120 deficit")
        days, P, E, _, info = _gm_extended(selected_date - timedelta(days=125), selected_date)
        if len(days) < 108 or days[-1] != np.datetime64(selected_date): raise WeatherDataError(f"no complete 120-day window ending {selected_date} (latest {str(days[-1]) if len(days) else 'none'})", status_code=404)
        bal = np.nansum((P - E)[-120:], axis=0); c = _GridMet.clim(); m = selected_date.month - 1
        D = np.maximum(-_z(bal, c["b120_mu"][m], c["b120_sd"][m]), 0); note, meta = _fc_note(info, "forecast")
        g = _GridMet.grid(D, "σ", "spei120_deficit", "120-day P−PET deficit, standardized", selected_date, "gridMET SPEI-120 deficit", {"tiers": {"elevated": 0.5, "likely": 1.0, "severe": 1.5}, **meta})
        import dataclasses; return dataclasses.replace(g, warning=note or None)


class HeatProvider:
    key = "heat"

    def catalog_entry(self) -> dict[str, Any]:
        return {"key": self.key, "label": "30-day heat (degree-days above 32 °C)", "source": "gridMET daily maximum temperature", "variable": "Σ max(Tmax − 32, 0) over 30 days", "native_resolution": "4 km, daily", "display_aggregation": "30-day sum", "availability": [{"start": "2004-01-01", "end": "near-present (provisional)"}], "lazy": True, "persistence": "yearly Florida subset cached on disk"}

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        _require_2004(selected_date, "30-day heat")
        days, _, _, T, info = _gm_extended(selected_date - timedelta(days=35), selected_date)
        if len(days) < 27 or days[-1] != np.datetime64(selected_date): raise WeatherDataError(f"no complete 30-day window ending {selected_date}", status_code=404)
        dd = np.nansum(np.maximum(T[-30:] - 273.15 - 32, 0), axis=0); note, meta = _fc_note(info, "forecast")
        g = _GridMet.grid(dd, "°C·day", "degree_days_above_32C_30d", "30-day sum", selected_date, "gridMET Tmax degree-days", meta)
        import dataclasses; return dataclasses.replace(g, warning=note or None)


class DroughtIndexProvider:
    """Dz of the half-year to the date on the gridMET grid: (mean SPEI120+ since 1 April + c * max Jun..d SPEI30+) * exp(c2 * z(max Jun..d heat30)) from April to
    September, and the same since 1 October with the December to March maximum of SPEI30+ and the heat z at 0 from October to March (County_Daily_Drought.half_year_of)."""
    key = "dindex"

    def __init__(self) -> None:
        PP = json.loads((LM / "AP_drought_heat" / "fit_D_season_spei120.json").read_text()); P = PP["params"]; self.c, self.c2 = P["flash_share_c"], P["heat_coef"]; self.hmu, self.hsd = PP["gate_season"]["heat_z_stats_season"]; self.tiers = PP["gate_season"]["tiers_Dz_season"]

    def catalog_entry(self) -> dict[str, Any]:
        return {"key": self.key, "label": "Drought-heat hazard Dz (half-year to date, weather-only)", "source": "gridMET P, PET, Tmax", "variable": "(mean SPEI120⁺ + 0.80·max SPEI30⁺) · exp(0.117·z_heat), half-year to date (April–September, October–March)", "native_resolution": "4 km", "display_aggregation": "half-year to date: since 1 April from April to September, since 1 October from October to March",
                "availability": [{"start": "2004-01-01", "end": "near-present"}], "lazy": True, "persistence": "memory only"}

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        _require_2004(selected_date, "drought-heat hazard Dz")
        from Agents.County_Daily_Drought import half_year_of
        hy = half_year_of(selected_date); y = hy["year"]; s0 = hy["start"]; end = selected_date; flash = set(hy["flash"]); hot = set(hy["heat"])   # the half-year the date lies in, and its months for the two maxima
        days, P, E, T, info = _gm_extended(s0 - timedelta(days=125), end)
        if len(days) == 0 or days[-1] != np.datetime64(end): raise WeatherDataError(f"no data through {end}", status_code=404)
        bal = P - E; dd = np.maximum(T - 273.15 - 32, 0); c = _GridMet.clim()
        cb = np.cumsum(np.nan_to_num(bal), axis=0); cd = np.cumsum(np.nan_to_num(dd), axis=0)
        def win(cum, w, i): return cum[i] - (cum[i - w] if i - w >= 0 else 0)
        idx = np.where(days >= np.datetime64(s0))[0]; s120 = []; s30 = []; h30 = []
        for i in idx:
            m = (days[i].astype("datetime64[M]").astype(int) % 12); mon = int(m) + 1
            if i >= 119: s120.append(np.maximum(-_z(win(cb, 120, i), c["b120_mu"][m], c["b120_sd"][m]), 0))
            if mon in flash and i >= 29: s30.append(np.maximum(-_z(win(cb, 30, i), c["b30_mu"][m], c["b30_sd"][m]), 0))
            if mon in hot and i >= 29: h30.append(_z(win(cd, 30, i), c["h30_mu"][m], c["h30_sd"][m]))
        slow = np.nanmean(np.stack(s120), axis=0) if s120 else np.zeros(bal.shape[1:], "float32"); flash = np.nanmax(np.stack(s30), axis=0) if s30 else np.zeros_like(slow); heat = np.maximum(np.nanmax(np.stack(h30), axis=0), 0) if h30 else np.zeros_like(slow)   # floor of 0, as in the county value (County_Daily_Drought._index_values)
        Dz = (slow + self.c * flash) * np.exp(self.c2 * (heat - self.hmu) / self.hsd)
        note, meta = _fc_note(info, "forecast")
        g = _GridMet.grid(Dz, "Dz", "drought_hazard_Dz_season", f"{hy['label']} half-year to date through {end}", selected_date, "Dz from gridMET", {"tiers": self.tiers, "season_end": end.isoformat(), "season_year": y, "season_ended": False, "half_year": hy["label"], "half_year_start": s0.isoformat(), **meta})
        import dataclasses; return dataclasses.replace(g, warning=note)


class PrecipWithFallback:
    """Wraps the base daily-rain provider (AORC): when AORC has no archive for the day (all of 2026), use gridMET daily precipitation instead."""
    key = "precip"

    def __init__(self, base) -> None:
        self.base = base

    def catalog_entry(self) -> dict[str, Any]:
        e = dict(self.base.catalog_entry()); e["fallback"] = "gridMET daily precipitation (4 km) when AORC has no archive for the day"; return e

    def fetch(self, selected_date: date, bbox) -> RasterGrid:
        import dataclasses
        try: return self.base.fetch(selected_date, bbox)
        except WeatherDataError as exc:
            if selected_date >= _utc_today(): raise
            g = _GridMet.day_grid(selected_date, "pr")
            if g is None:
                try:
                    t = _GridMet.grid(np.zeros(np.shape(_GridMet.year(selected_date.year)["pr"][0]), "float32"), "mm", "precip", "daily total", selected_date, "x"); v, issue = _nbm_rain_day(selected_date, t)
                    return dataclasses.replace(t, values=v, collection="NOAA NBM QPF guidance (gridMET not yet published)", warning=f"NBM guidance, run {issue:%Y-%m-%d %HZ}")
                except WeatherDataError: raise exc
            return dataclasses.replace(g, units="mm", variable="precipitation", aggregation="daily total", collection="gridMET precipitation (AORC unavailable for this day)", warning="AORC has no archive for this day; gridMET daily precipitation shown")


HAZARD_LAYERS = {"hurricane": ["wind", "precip", "hindex"], "freeze": ["tmin", "cloud", "findex"], "drought": ["deficit", "heat", "dindex"]}
INDEX_LAYERS = {"hindex": "hurricane", "findex": "freeze", "dindex": "drought"}


def register(providers: dict) -> dict:
    """Add/replace hazard layer providers in the on-demand weather service."""
    providers["wind"] = HurdatFirstWindProvider()
    if "precip" in providers and not isinstance(providers["precip"], PrecipWithFallback): providers["precip"] = PrecipWithFallback(providers["precip"])
    for cls in (HurricaneIndexProvider, PrismTminProvider, CloudNightProvider, FreezeIndexProvider, DroughtDeficitProvider, HeatProvider, DroughtIndexProvider):
        providers[cls.key] = cls()
    return providers
