"""Daily county freeze inputs and index for any date, the freeze counterpart of County_Daily_Index.

2004-01-01..2026-03-31 are read from the research table (AO_freeze/daily_freeze_2004_2026.npz). Other dates are computed once from the inputs of the grid Fz layer
(PRISM 4 km minimum temperature of the morning that ends the night, NBM minimum temperature for forecast days, ERA5 or NBM night cloud cover) with the county rules of the
research table (AO_freeze/build_prism_county.py): F = agricultural-area weighted mean of max(T_design_cell - T_min_cell, 0) over the county's PRISM cells, the coldest
agricultural cell, and the county mean cloud cover. The day is kept in runtime/county_daily_freeze/<date>.json (forecast days in memory only).
The loss value for a date is the largest daily S over the 30 days that end on it, as for hurricanes.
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

from Agents import Fz_Tiers as _FZ
from Agents.County_Daily_Index import NotCached, FORECAST_TTL_S, WINDOW_DAYS, ARCO_LOCK

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "runtime" / "county_daily_freeze"
ENGINE_VERSION = "2026-10-19.1"
_LOCKS: Dict[str, threading.Lock] = {}
_GUARD = threading.Lock()
_MEMORY: Dict[str, tuple] = {}
_STATE: Dict[str, Any] = {}
JOBS: Dict[str, Dict[str, Any]] = {}
TIERS = _FZ.tiers()   # on Fz_C = F x sqrt(cloud multiplier), thresholds in Agents/Fz_Tiers.py
TIER_BINS = _FZ.tier_bins()


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _lock(key: str) -> threading.Lock:
    with _GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def _tier(fz: float):
    return next((lvl, name) for thr, lvl, name in TIERS if fz >= thr)


def _table() -> Dict[str, Any]:
    from Agents.Geospatial_Loss_Reporting_Agent import _freeze_data
    return _freeze_data()


def _fit() -> Dict[str, Any]:
    return _table()["params"]


def param_version() -> str:
    if "v" not in _STATE:
        import hashlib
        Z = _table(); D = Z["base"]
        blob = json.dumps({"engine": ENGINE_VERSION, "params": Z["params"]}, sort_keys=True, default=str) + repr(round(float(D["phen"][list(Z["groups"])].to_numpy(dtype=float).sum()), 6))
        _STATE["v"] = hashlib.sha1(blob.encode()).hexdigest()[:12]
    return _STATE["v"]


def table_day(day: str) -> Optional[Dict[str, Any]]:
    Z = _table(); t = Z["didx"].get(day)
    if t is None:
        return None
    mult = Z["mult"][t] if Z.get("mult") is not None else np.ones(len(Z["counties"]))
    return {"date": day, "counties": Z["counties"], "groups": Z["groups"], "F": Z["F"][t].astype(float), "tmin": Z["tmin"][t].astype(float), "frac": (Z["frac"][t].astype(float) if Z.get("frac") is not None else None), "mult": np.asarray(mult, dtype=float),
            "tcc": (Z["tcc"][t].astype(float) if Z.get("tcc") is not None else np.full(len(Z["counties"]), np.nan)), "S": Z["S"][t].astype(float), "source": "research table 2004-2026-03",
            "temperature_source": "PRISM 4 km", "cloud_source": "ERA5"}


def _path(day: str) -> Path:
    return CACHE_DIR / f"{day}.json"


def cached_day(day: str) -> Optional[Dict[str, Any]]:
    p = _path(day)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
        if d.get("version") != param_version():
            return None
        return {**d, **{k: np.array(d[k], dtype=float) for k in ("F", "tmin", "mult", "tcc", "S", "frac") if d.get(k) is not None}}
    hit = _MEMORY.get(day)
    if hit and time.time() - hit[0] < FORECAST_TTL_S and hit[1].get("version") == param_version():
        return hit[1]
    return None


def has_day(day: str) -> bool:
    return day in _table()["didx"] or cached_day(day) is not None


def _cellmap():
    """County -> PRISM cell indices with land-cell counts and agricultural-cell weights (as in AO_freeze/build_prism_county.py), and the PRISM grid."""
    if "cells" in _STATE:
        return _STATE["cells"]
    import rasterio
    from pyproj import Transformer
    from rasterio.features import rasterize
    from Agents.Weather_Counties import county_domain
    from Agents.Hazard_Layers import PrismTminProvider, FreezeIndexProvider
    cache = PrismTminProvider.cache_dir
    # Every cached PRISM day has the same Florida grid. A fresh install has no cache yet: fetch one day to learn the grid.
    sample = (next(iter(sorted(cache.glob("fl_tmin_2004*.tif"))), None) or next(iter(sorted(cache.glob("fl_tmin_*.tif"))), None)
              or PrismTminProvider().ensure(date(2020, 1, 15)))
    with rasterio.open(sample) as r0:
        tr, H, Wd = r0.transform, r0.height, r0.width
    features, labels, affine = county_domain(); codes = [f["properties"]["COUNTY"] for f in features]
    rows, cols = np.nonzero(labels); x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
    lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y); lab = labels[rows, cols]
    pc = ((lon - tr.c) / tr.a).astype(int); pr = ((lat - tr.f) / tr.e).astype(int); ok = (pc >= 0) & (pc < Wd) & (pr >= 0) & (pr < H)
    try:
        import pyogrio
        g = pyogrio.read_dataframe(ROOT / "Florida_Agriculture" / "alg_4326.fgb", columns=["ALG_ID"], read_geometry=True).to_crs(5070)
        ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=labels.shape, transform=affine, fill=0, dtype="uint8")[rows, cols].astype(float)
    except Exception:
        ag = np.ones(len(rows))
    cell = pr * Wd + pc; cmap = {}
    for ci, cc in enumerate(codes):
        m = ok & (lab == ci + 1)
        if not m.any():
            continue
        u, inv = np.unique(cell[m], return_inverse=True); nland = np.bincount(inv).astype(float); aw = np.bincount(inv, weights=ag[m])
        aw = aw / aw.sum() if aw.sum() > 0 else nland / nland.sum()
        cmap[cc] = (u, aw)
    _STATE["cells"] = {"map": cmap, "shape": (H, Wd), "design": FreezeIndexProvider().design().ravel()}
    return _STATE["cells"]


def _county_cloud(day: date, codes: List[str]):
    """County mean night cloud cover as a fraction (the table's TCC), from the ERA5/NBM night cloud grid of the grid Fz layer."""
    from rasterio.enums import Resampling
    from Agents.On_Demand_Weather import FLORIDA_BBOX
    from Agents.Hazard_Layers import CloudNightProvider
    from Agents.County_Daily_Index import _project
    from Agents.Weather_Counties import county_domain
    features, labels, _a = county_domain(); by = {f["properties"]["COUNTY"]: k for k, f in enumerate(features)}
    with ARCO_LOCK:
        c = CloudNightProvider().fetch(day, FLORIDA_BBOX)
    g = _project(c.values, c.transform, c.crs, Resampling.bilinear)
    out = np.full(len(codes), np.nan)
    for i, cc in enumerate(codes):
        k = by.get(cc)
        if k is None:
            continue
        v = g[labels == k + 1]; v = v[np.isfinite(v)]
        if v.size >= 10:
            out[i] = float(v.mean()) / 100.0
    return out, (c.extra_metadata or {}).get("data_kind") == "forecast"


def compute_day(day: str) -> Dict[str, Any]:
    from Agents.On_Demand_Weather import FLORIDA_BBOX
    from Agents.Hazard_Layers import PrismTminProvider
    with _lock(day):
        hit = cached_day(day) or table_day(day)
        if hit is not None:
            return hit
        d = date.fromisoformat(day)
        if d < date(2004, 1, 1):
            raise ValueError("county freeze values start on 2004-01-01")
        if d > _today() + timedelta(days=6):
            raise ValueError("forecast values run to 6 nights ahead")
        Z = _table(); D = Z["base"]; P = Z["params"]; codes = [str(c) for c in Z["counties"]]
        cm = _cellmap()
        g = PrismTminProvider().fetch(d, FLORIDA_BBOX)   # the night labelled d: PRISM day d+1 reports its morning low
        tmin = np.asarray(g.values, dtype="float64").ravel()
        if tmin.size != cm["design"].size:
            raise ValueError("PRISM grid shape changed; the county cell map is out of date")
        dep = np.maximum(cm["design"] - tmin, 0)
        F = np.zeros(len(codes)); tcold = np.full(len(codes), np.nan); frac = np.zeros(len(codes))
        for i, cc in enumerate(codes):
            if cc not in cm["map"]:
                continue
            u, aw = cm["map"][cc]
            F[i] = float(np.nansum(dep[u] * aw)); frac[i] = float(np.nansum((dep[u] > 0) * aw)); tt = tmin[u]; sel = aw > 0
            if np.isfinite(tt[sel]).any():
                tcold[i] = float(np.nanmin(tt[sel]))
        tcc, forecast_c = _county_cloud(d, codes)
        mu, sd, c = P["tcc_mean"], P["tcc_sd"], P["tcc_coef"]
        mult = np.exp(c * ((np.where(np.isfinite(tcc), tcc, mu) - mu) / sd))
        doy = min(int(d.strftime("%j")), 365)
        S = np.zeros((len(codes), len(Z["groups"])))
        for gi, grp in enumerate(Z["groups"]):
            phi = float(max(D["phen"][grp].values[doy - 1], 0.02))
            S[:, gi] = 1 - np.exp(-P["theta"][grp] * phi ** P["gamma"] * F ** 2 * mult)
        forecast = (g.extra_metadata or {}).get("data_kind") == "forecast" or forecast_c or d >= _today()
        rec = {"date": day, "counties": codes, "groups": list(Z["groups"]), "F": F, "tmin": tcold, "frac": frac, "mult": mult, "tcc": tcc, "S": S, "source": "live",
               "temperature_source": ("NBM forecast minimum temperature" if (g.extra_metadata or {}).get("data_kind") == "forecast" else "PRISM 4 km"), "cloud_source": ("NBM forecast" if forecast_c else "ERA5"),
               "computed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "forecast": bool(forecast), "version": param_version()}
        if forecast:
            _MEMORY[day] = (time.time(), rec)
        else:
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                tmp = _path(day).with_suffix(f".tmp{os.getpid()}")
                tmp.write_text(json.dumps({k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in rec.items()}), encoding="utf-8"); os.replace(tmp, _path(day))
            except OSError:   # a cache directory this process cannot write (created by another user): keep the day in memory
                _MEMORY[day] = (time.time(), rec)
        return rec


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
    _cellmap()   # build the cell map once before the workers start
    done = {"n": 0}

    def one(x):
        compute_day(x); done["n"] += 1
        if progress:
            progress(done["n"], len(miss))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, miss))


def window_values(day: str, n: int = WINDOW_DAYS) -> List[Dict[str, Any]]:
    miss = missing_days(day, n)
    if miss:
        raise NotCached(day, miss)
    return [get_day(x) for x in window_dates(day, n)]


def start_job(day: str) -> Dict[str, Any]:
    with _GUARD:
        job = JOBS.get(day)
        if job and job["status"] == "running":
            return job
        miss = missing_days(day)
        job = {"date": day, "status": "done" if not miss else "running", "total": len(miss), "done": 0, "error": None}
        JOBS[day] = job
        if not miss:
            return job

    def run():
        try:
            ensure_window(day, progress=lambda a, b: job.update(done=a)); job.update(status="done", done=job["total"])
        except Exception as exc:
            job.update(status="error", error=str(exc)[:300])
    threading.Thread(target=run, daemon=True, name=f"county-freeze-{day}").start()
    return job


def job_status(day: str) -> Dict[str, Any]:
    miss = missing_days(day); job = JOBS.get(day)
    if not miss:
        return {"date": day, "status": "cached", "missing": 0}
    if job and job["status"] == "running":
        return {"date": day, "status": "running", "missing": len(miss), "done": job["done"], "total": job["total"]}
    if job and job["status"] == "error":
        return {"date": day, "status": "error", "missing": len(miss), "error": job["error"]}
    return {"date": day, "status": "not_cached", "missing": len(miss), "estimate_seconds": int(6 * len(miss) / 4) + 20}


def county_f_collection(day: str) -> Dict[str, Any]:
    """County map of the freeze index Fz for one night, coloured by tier, with the coldest cell, the design temperature and the cloud factor behind it."""
    from Agents.Weather_Counties import county_domain
    rec = get_day(day, compute=True); Z = _table(); features, _l, _a = county_domain()
    idx = {str(c): i for i, c in enumerate(rec["counties"])}
    tdes = {str(c): float(v) for c, v in zip(Z["counties"], Z["T_design"].values())} if isinstance(Z.get("T_design"), dict) else {}
    out = []
    for f in features:
        i = idx.get(f["properties"]["COUNTY"])
        if i is None:
            continue
        F = float(rec["F"][i]); mult = float(rec["mult"][i]); fz = F * np.sqrt(mult); lvl, _name = _tier(fz); tmin = float(rec["tmin"][i]); tcc = float(rec["tcc"][i]) if np.isfinite(rec["tcc"][i]) else None
        comps = {"tmin": {"label": "Coldest farmland cell", "units": "°C", "mean": (round(tmin, 1) if np.isfinite(tmin) else None)},
                 "exceed": {"label": "Mean cold exceedance below design temperature, farmland", "units": "°C", "mean": round(F, 2)},
                 "cloud": {"label": "Night cloud cover", "units": "%", "mean": (round(100 * tcc) if tcc is not None else None)}}
        out.append({"type": "Feature", "geometry": f["geometry"], "properties": {**f["properties"], "fips": "12" + f["properties"]["COUNTY"], "mean": round(float(fz), 3), "bin": lvl - 1, "level": lvl,
                                                                                   "available_area_mean": float(fz), "coverage_fraction": 1.0, "status": "complete", "components": comps}})
    return {"type": "FeatureCollection", "features": out, "layer": "findex", "date": day, "source": f"{rec['temperature_source']}; cloud {rec['cloud_source']}",
            "metadata": {"units": "°C-eq", "aggregation": "county value of Fz: farmland mean cold exceedance x sqrt of the clear-sky factor", "bins": TIER_BINS, "level_count": 4,
                         "bin_policy": _FZ.bin_policy(), "temporal_complete": True, "source_times": [], "source_urls": [],
                         "collection": rec["temperature_source"], "data_kind": "forecast" if rec.get("forecast") else "historical", "warning": None,
                         "persistence": "2004 to March 2026 research table; other nights computed once and cached"}}
