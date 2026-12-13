"""Daily county hurricane inputs and index for any date: county wind (90th percentile), standardised rain z, H and S by crop group.

2004-01-01..2024-12-31 are read from the precomputed research tables (AH_new_S). Any other date is computed once from the same
inputs as the grid H layer (HURDAT2 storm field on storm days, else HRRR/ERA5 gust divided by 1.3, or NHC/NBM for forecast days;
AORC rain, gridMET or NBM when AORC is missing) and written to runtime/county_daily/<date>.json, so that a date is computed once
and read afterwards by the map and by the chat agent. Days from today on are forecasts: they are kept in memory for a few hours only.

County-month loss values are the largest daily S over the 30 days that end on the selected date (window_values).
"""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "runtime" / "county_daily"
WINDOW_DAYS = 30
ENGINE_VERSION = "2026-12-09.1"   # bump when the way a day is computed changes: cached days of another version are recomputed
FORECAST_TTL_S = 3 * 3600
_LOCKS: Dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
_MEMORY: Dict[str, tuple] = {}
JOBS: Dict[str, Dict[str, Any]] = {}
_JOBS_GUARD = threading.Lock()
ARCO_LOCK = threading.Lock()   # the ERA5 (ARCO zarr) reader is not safe for concurrent days


class NotCached(ValueError):
    """The window of a date has days that are neither in the research tables nor in the cache."""

    def __init__(self, day: str, missing: List[str]):
        super().__init__(f"{len(missing)} of the {WINDOW_DAYS} days ending {day} are not cached yet")
        self.day, self.missing = day, missing


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _lock(key: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def _data() -> Dict[str, Any]:
    from Agents.Geospatial_Loss_Reporting_Agent import _storm_assessment_data
    return _storm_assessment_data()


def _params() -> Dict[str, Any]:
    return _data()["params"]


def _tier(H: float) -> str:
    return "severe" if H >= 4 else "likely" if H >= 2 else "elevated" if H >= 1 else "baseline"


_VERSION: Dict[str, str] = {}


def param_version() -> str:
    """Fingerprint of everything a cached day depends on: engine logic, fitted parameters and the phenology weights."""
    if "v" not in _VERSION:
        import hashlib
        D = _data()
        blob = json.dumps({"engine": ENGINE_VERSION, "params": _params()}, sort_keys=True, default=str) + repr(round(float(D["phen"][list(D["groups"])].to_numpy(dtype=float).sum()), 6))
        _VERSION["v"] = hashlib.sha1(blob.encode()).hexdigest()[:12]
    return _VERSION["v"]


def table_day(day: str) -> Optional[Dict[str, Any]]:
    D = _data()
    t = D["didx"].get(day)
    if t is None:
        return None
    return {"date": day, "counties": D["counties"], "groups": D["groups"], "w": D["w"][t].astype(float), "r_t": D["r_t"][t].astype(float),
            "H": D["H"][t].astype(float), "S": D["S"][t].astype(float), "source": "research table 2004-2024",
            "wind_source": "HURDAT2 storm field of the day where a storm is over the county, else ERA5 gust / 1.3", "rain_source": "AORC"}


def _path(day: str) -> Path:
    return CACHE_DIR / f"{day}.json"


def _from_json(d: Dict[str, Any]) -> Dict[str, Any]:
    return {**d, "w": np.array(d["w"], dtype=float), "r_t": np.array(d["r_t"], dtype=float), "H": np.array(d["H"], dtype=float), "S": np.array(d["S"], dtype=float)}


def cached_day(day: str) -> Optional[Dict[str, Any]]:
    p = _path(day)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
        return _from_json(d) if d.get("version") == param_version() else None   # a day cached under other parameters or logic is recomputed
    hit = _MEMORY.get(day)
    if hit and time.time() - hit[0] < FORECAST_TTL_S and hit[1].get("version") == param_version():
        return hit[1]
    return None


def has_day(day: str) -> bool:
    return day in _data()["didx"] or cached_day(day) is not None


def _project(values, transform, crs, resampling):
    """Reproject an array onto the 1 km county-label grid (EPSG:5070)."""
    from rasterio.warp import reproject
    from Agents.Weather_Counties import county_domain
    _features, labels, affine = county_domain()
    out = np.full(labels.shape, np.nan, dtype="float32")
    reproject(np.where(np.isfinite(values), values, np.nan).astype("float32"), out, src_transform=transform, src_crs=crs, dst_transform=affine, dst_crs="EPSG:5070",
              resampling=resampling, src_nodata=np.nan, dst_nodata=np.nan)
    return out


def _county_p90(grid_on_labels, labels, codes_index, n):
    out = np.full(n, np.nan)
    for cc, k in codes_index.items():
        v = grid_on_labels[labels == k + 1]; v = v[np.isfinite(v)]
        if v.size >= 10:
            out[cc] = float(np.quantile(v, 0.9))
    return out


_CELLS: Dict[str, Any] = {}


def _florida_cells():
    """Longitude, latitude and county label of the 1 km county-domain cells (the cells the research table was built on)."""
    if not _CELLS:
        from pyproj import Transformer
        from Agents.Weather_Counties import county_domain
        features, labels, affine = county_domain()
        rows, cols = np.nonzero(labels)
        x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
        lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y)
        _CELLS.update({"lon": np.asarray(lon), "lat": np.asarray(lat), "lab": labels[rows, cols], "codes": {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}})
    return _CELLS


def _storm_wind(d: date, n: int):
    """Storm wind per county on day d, as in the research table: the best-track field of the UTC day (largest sustained wind of the day per 1 km cell), county 90th percentile.
    A storm whose field stays below 10 m/s over Florida that day is left out; the larger value where two storms share a county-day."""
    from Agents.Nhc_Live import day_max_field
    out = np.zeros(n); used = []
    if d.year < _wind_provider().FIRST_YEAR or d > date(2025, 12, 31):
        return out, used
    c = _florida_cells(); lon, lat, lab = c["lon"], c["lat"], c["lab"]; by_label = {cc: k for k, cc in c["codes"].items()}
    for (sid, name), pts in _wind_provider()._load().items():
        if not any(abs((p.t.date() - d).days) <= 1 for p in pts):
            continue
        f = day_max_field(pts, d, lon, lat)
        if f is None or f.max() < 10:
            continue
        w = np.array([float(np.quantile(f[lab == by_label[str(cc)]], 0.9)) if str(cc) in by_label and (lab == by_label[str(cc)]).any() else 0.0 for cc in _data()["counties"]])
        if (w > 0).any():
            out = np.maximum(out, w); used.append(name.title())
    return out, used


def compute_day(day: str) -> Dict[str, Any]:
    """Compute one date from the live inputs (about 5 s) and keep it: on disk for past days, in memory for forecast days."""
    from Agents.On_Demand_Weather import FLORIDA_BBOX
    from Agents.Hazard_Layers import HurdatFirstWindProvider, _daily_rain_on
    with _lock(day):
        hit = cached_day(day) or table_day(day)
        if hit is not None:
            return hit
        d = date.fromisoformat(day)
        if d < date(2004, 1, 1):
            raise ValueError("county hurricane values start on 2004-01-01")
        if d > _today() + timedelta(days=7):
            raise ValueError("forecast values run to 7 days ahead")
        P = _params(); D = _data()
        mu, sd = P["r_standardization"]["mean_log1p_rmax"], P["r_standardization"]["sd_log1p_rmax"]
        from rasterio.enums import Resampling
        from Agents.Weather_Counties import county_domain
        features, labels, _affine = county_domain()
        codes = [str(c) for c in D["counties"]]; by_code = {f["properties"]["COUNTY"]: k for k, f in enumerate(features)}
        cidx = {i: by_code[cc] for i, cc in enumerate(codes) if cc in by_code}
        forecast = d >= _today()
        if forecast:
            from Agents.Nhc_Live import nhc_first_forecast_layer
            g = nhc_first_forecast_layer("wind", d, FLORIDA_BBOX)
            wind_source = {"NHC": "NHC forecast field", "NBM": "NBM gust / 1.3"}.get((g.extra_metadata or {}).get("wind_source"), "NBM gust / 1.3")
        else:
            if d >= date(2014, 7, 30):
                g = _wind_provider().base.fetch(d, FLORIDA_BBOX)   # model gust (HRRR from 2014-07-30, ERA5 before)
            else:
                with ARCO_LOCK:
                    g = _wind_provider().base.fetch(d, FLORIDA_BBOX)
            wind_source = ("HRRR" if d >= date(2014, 7, 30) else "ERA5") + " gust / 1.3"
        rain, rain_source = _daily_rain_on(g, d)
        w = _county_p90(_project(g.values, g.transform, g.crs, Resampling.nearest), labels, cidx, len(codes)) / 1.3   # gust to sustained wind; NHC forecast layer is sustained x 1.3
        w = np.nan_to_num(w, nan=0.0)
        if not forecast:
            w_storm, storms_used = _storm_wind(d, len(codes))
            w = np.where(w_storm > 0, w_storm, w)   # the storm field of the day where it reaches the county, gust / 1.3 elsewhere, as in the research table
            if storms_used:
                wind_source = "HURDAT2 storm field of the day (sustained, " + ", ".join(storms_used) + "), elsewhere " + wind_source
        rg = _project(rain, g.transform, g.crs, Resampling.average)
        r_mm = np.full(len(codes), np.nan)
        for i, k in cidx.items():
            x = rg[labels == k + 1]; x = x[np.isfinite(x)]
            if x.size >= 10:
                r_mm[i] = float(x.mean())
        r_t = (np.log1p(np.nan_to_num(r_mm, nan=float(np.expm1(mu)))) - mu) / sd   # missing rain -> mean rain (neutral multiplier), as in the grid layer
        H = (np.maximum(w - P["w0_ms"], 0) / 15) ** P.get("rho", 2.0) * np.exp(P["a_rain"] * r_t)
        doy = min(int(d.strftime("%j")), 365)
        S = np.zeros((len(codes), len(D["groups"])))
        for gi, grp in enumerate(D["groups"]):
            phi = float(max(D["phen"][grp].values[doy - 1], 0.02))
            S[:, gi] = 1 - np.exp(-P["theta"][grp] * phi ** P["gamma"] * H)
        rec = {"date": day, "counties": codes, "groups": list(D["groups"]), "w": w, "r_t": r_t, "H": H, "S": S, "rain_mm": r_mm, "source": "live", "wind_source": wind_source,
               "rain_source": rain_source, "computed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "forecast": forecast, "version": param_version()}
        if d >= _today():
            _MEMORY[day] = (time.time(), rec)
        else:
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                tmp = _path(day).with_suffix(f".tmp{os.getpid()}")
                tmp.write_text(json.dumps({k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in rec.items()}), encoding="utf-8")
                os.replace(tmp, _path(day))
            except OSError:   # a cache directory this process cannot write (created by another user): keep the day in memory
                _MEMORY[day] = (time.time(), rec)
        return rec


_WIND = None


def _wind_provider():
    global _WIND
    if _WIND is None:
        from Agents.Hazard_Layers import HurdatFirstWindProvider
        _WIND = HurdatFirstWindProvider()
    return _WIND


def get_day(day: str, compute: bool = False) -> Optional[Dict[str, Any]]:
    return table_day(day) or cached_day(day) or (compute_day(day) if compute else None)


def window_dates(day: str, n: int = WINDOW_DAYS) -> List[str]:
    d = date.fromisoformat(day)
    return [str(d - timedelta(days=k)) for k in range(n - 1, -1, -1) if d - timedelta(days=k) >= date(2004, 1, 1)]


def missing_days(day: str, n: int = WINDOW_DAYS) -> List[str]:
    return [x for x in window_dates(day, n) if not has_day(x)]


def ensure_window(day: str, n: int = WINDOW_DAYS, workers: int = 4, progress=None) -> None:
    miss = missing_days(day, n)
    if not miss:
        return
    done = {"n": 0}

    def one(x):
        compute_day(x)
        done["n"] += 1
        if progress:
            progress(done["n"], len(miss))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, miss))


def window_values(day: str, n: int = WINDOW_DAYS) -> List[Dict[str, Any]]:
    """The daily records of the n days that end on `day` (oldest first). Raises NotCached when a day is missing."""
    miss = missing_days(day, n)
    if miss:
        raise NotCached(day, miss)
    return [get_day(x) for x in window_dates(day, n)]


def start_job(day: str) -> Dict[str, Any]:
    """Compute the missing days of a window in the background; returns the job record (status running/done/error)."""
    with _JOBS_GUARD:
        job = JOBS.get(day)
        if job and job["status"] == "running":
            return job
        miss = missing_days(day)
        job = {"date": day, "status": "done" if not miss else "running", "total": len(miss), "done": 0, "error": None, "started": time.time()}
        JOBS[day] = job
        if not miss:
            return job

    def run():
        try:
            ensure_window(day, progress=lambda a, b: job.update(done=a))
            job.update(status="done", done=job["total"])
        except Exception as exc:
            job.update(status="error", error=str(exc)[:300])
    threading.Thread(target=run, daemon=True, name=f"county-daily-{day}").start()
    return job


def job_status(day: str) -> Dict[str, Any]:
    miss = missing_days(day)
    job = JOBS.get(day)
    if not miss:
        return {"date": day, "status": "cached", "missing": 0}
    if job and job["status"] == "running":
        return {"date": day, "status": "running", "missing": len(miss), "done": job["done"], "total": job["total"]}
    if job and job["status"] == "error":
        return {"date": day, "status": "error", "missing": len(miss), "error": job["error"]}
    return {"date": day, "status": "not_cached", "missing": len(miss), "estimate_seconds": int(5 * len(miss) / 4) + 5}


def county_h(day: str) -> Dict[str, Any]:
    """County values for one date (wind, rain z, H, tier). Computes the date when it is not cached (one date, about 5 s)."""
    rec = get_day(day, compute=True)
    D = _data()
    P = _params()
    names = D["names"]
    rows = []
    for i, cc in enumerate(rec["counties"]):
        H = float(rec["H"][i])
        rows.append({"county": names.get(cc, cc), "county_code": cc, "wind_ms": round(float(rec["w"][i]), 1), "rain_z": round(float(rec["r_t"][i]), 2),
                     "rain_mm": (round(float(rec["rain_mm"][i]), 1) if rec.get("rain_mm") is not None and np.isfinite(rec["rain_mm"][i]) else None),
                     "H": round(H, 3), "tier": _tier(H)})
    return {"date": day, "source": rec["source"], "wind_source": rec["wind_source"], "rain_source": rec.get("rain_source"), "forecast": bool(rec.get("forecast")),
            "formula": f"H = ((w - {P['w0_ms']}) / 15)^2 exp({P['a_rain']} r)", "tiers": {"elevated": 1.0, "likely": 2.0, "severe": 4.0}, "counties": rows}


TIER_BINS = [{"level": 1, "lower": 0, "upper": 1, "label": "baseline, H below 1", "color": "#bfdbfe"},
             {"level": 2, "lower": 1, "upper": 2, "label": "elevated, H 1 to 2", "color": "#facc15"},
             {"level": 3, "lower": 2, "upper": 4, "label": "likely, H 2 to 4", "color": "#f97316"},
             {"level": 4, "lower": 4, "upper": None, "label": "severe, H 4 and above", "color": "#b91c1c"}]


def county_h_collection(day: str) -> Dict[str, Any]:
    """The county map of the hurricane hazard index for one date, in the feature-collection form of the county weather layers: colour by tier of H,
    with the county wind (90th percentile) and rain that H is built from. Computes the date once when it is not cached (about 5 s)."""
    from Agents.Weather_Counties import county_domain
    rec = get_day(day, compute=True)
    P = _params(); mu, sd = P["r_standardization"]["mean_log1p_rmax"], P["r_standardization"]["sd_log1p_rmax"]
    features, _labels, _affine = county_domain()
    idx = {str(c): i for i, c in enumerate(rec["counties"])}
    wind_short = "HURDAT2 storm field" if "HURDAT2" in rec["wind_source"] else "NHC forecast field" if "NHC" in rec["wind_source"] else "model gust ÷ 1.3"
    out = []
    for f in features:
        i = idx.get(f["properties"]["COUNTY"])
        if i is None:
            continue
        H = float(rec["H"][i]); w = float(rec["w"][i]); rt = float(rec["r_t"][i]); tier = 1 if H < 1 else 2 if H < 2 else 3 if H < 4 else 4
        mm = float(np.expm1(rt * sd + mu))
        out.append({"type": "Feature", "geometry": f["geometry"], "properties": {
            **f["properties"], "fips": "12" + f["properties"]["COUNTY"], "mean": round(H, 3), "bin": tier - 1, "level": tier, "available_area_mean": H, "coverage_fraction": 1.0, "status": "complete",
            "components": {"wind": {"label": f"Wind, county 90th percentile ({wind_short})", "units": "m/s", "mean": round(w, 1)},
                           "rain": {"label": f"Daily rain, county (z = {rt:.2f})", "units": "mm", "mean": round(mm, 0)}}}})
    return {"type": "FeatureCollection", "features": out, "layer": "hindex", "date": day, "source": f"{rec['wind_source']}; rain {rec.get('rain_source') or 'AORC'}",
            "metadata": {"units": "H", "aggregation": "county value of H from the 90th percentile of the county wind and the county rain", "bins": TIER_BINS, "level_count": 4,
                         "bin_policy": "tiers of H: baseline below 1, elevated 1 to 2, likely 2 to 4, severe 4 and above", "temporal_complete": True, "source_times": [], "source_urls": [],
                         "collection": rec["wind_source"], "data_kind": "forecast" if rec.get("forecast") else "historical", "warning": None, "persistence": "2004-2024 research table; other dates computed once and cached"}}
