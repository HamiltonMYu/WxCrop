"""Daily county drought-heat values for any date: season-to-date Dz, the seasonal 120-day deficit, S by crop group.

2004-01-01..2026-10-09 are read from the research table (AP_drought_heat/daily_drought_2004_2026.npz). Other dates are computed with the same recipe as the table
(AP_drought_heat/select_D.py, gate_season_v2.py and finalize_v3.py):
  * county daily P, PET and degree-days above 32 C: agricultural-cell mean of gridMET 4 km (the research series county_daily_2003_2026.csv.gz, extended with gridMET
    observations and, for the last unpublished days and the next seven days, NBM rain and maximum temperature with climatological PET, as the grid layers do);
  * SPEI-120 and SPEI-30 deficits (negative z of the 120- and 30-day P - PET sums by county and calendar month, climatology 2004-2024) and the 30-day heat z;
  * the index Dz runs over the half-year of the date (2026-12-10): April to September, with the running mean of the 120-day deficit since 1 April and the running
    June-September maximum of the 30-day deficit and of the heat z, and October to March in the same way, since 1 October and with the December-March maximum of the
    30-day deficit. Degree-days above 32 C are absent from December to March (their monthly standard deviation is zero in most counties, so the heat z is undefined
    or unbounded there): the heat z stays at 0, the value it has in April and May before the heat months begin. Parameters and tier boundaries are the same in both
    halves (checked in BG_dry_heat_half_years).
  * the loss S is that of the crop year to the date: the April to September value with the crop phenology weight, its final value (30 September) from October to
    December, and zero from January to March, before the season of the new year.
Dz is a half-year-to-date value, so it needs no 30-day window. A date is computed once and kept in runtime/county_daily_drought/<date>.json (dates with forecast days in
memory only).
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from Agents.County_Daily_Index import NotCached, FORECAST_TTL_S

ROOT = Path(__file__).resolve().parent.parent
AP = ROOT / "Florida_Agriculture" / "causal_inference" / "loss_model_master_2026-10-04" / "AP_drought_heat"
CACHE_DIR = ROOT / "runtime" / "county_daily_drought"
ENGINE_VERSION = "2026-12-10.2"   # the index of October to March dates is that of their own half-year
_LOCKS: Dict[str, threading.Lock] = {}
_GUARD = threading.Lock()
_MEMORY: Dict[str, tuple] = {}
_STATE: Dict[str, Any] = {}
JOBS: Dict[str, Dict[str, Any]] = {}
TIER_BINS = [{"level": 1, "lower": 0, "upper": 1.34, "label": "baseline, Dz below 1.34", "color": "#bfdbfe"},
             {"level": 2, "lower": 1.34, "upper": 1.77, "label": "elevated, Dz 1.34 to 1.77", "color": "#facc15"},
             {"level": 3, "lower": 1.77, "upper": 2.78, "label": "likely, Dz 1.77 to 2.78", "color": "#f97316"},
             {"level": 4, "lower": 2.78, "upper": None, "label": "severe, Dz 2.78 and above", "color": "#b91c1c"}]
SEASON = (4, 5, 6, 7, 8, 9)
FLASH = (6, 7, 8, 9)
WINTER = (10, 11, 12, 1, 2, 3)
WINTER_FLASH = (12, 1, 2, 3)      # the last four months of the half-year, as June to September are of April to September
WINTER_HEAT = ()                  # no month: degree-days above 32 C are absent from December to March, so the heat z stays at its floor of 0
_WINTER_INDEX: Dict[str, tuple] = {}


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _lock(key: str) -> threading.Lock:
    with _GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def _table() -> Dict[str, Any]:
    from Agents.Geospatial_Loss_Reporting_Agent import _drought_data
    return _drought_data()


def _fit() -> Dict[str, Any]:
    if "fit" not in _STATE:
        _STATE["fit"] = json.loads((AP / "fit_D_season_spei120.json").read_text(encoding="utf-8"))
    return _STATE["fit"]


def param_version() -> str:
    if "v" not in _STATE:
        import hashlib
        Z = _table(); D = Z["base"]; fit = _fit(); csv = AP / "county_daily_2003_2026.csv.gz"
        blob = json.dumps({"engine": ENGINE_VERSION, "params": fit["params"], "heat": fit["gate_season"]["heat_z_stats_season"], "csv": csv.stat().st_size}, sort_keys=True, default=str) \
            + repr(round(float(D["phen"][list(Z["groups"])].to_numpy(dtype=float).sum()), 6))
        _STATE["v"] = hashlib.sha1(blob.encode()).hexdigest()[:12]
    return _STATE["v"]


def _tier(dz: float) -> int:
    return 4 if dz >= 2.78 else 3 if dz >= 1.77 else 2 if dz >= 1.34 else 1


# ----------------------------------------------------------------------------------------- research series and climatology
def _base():
    """County daily P, PET and dd32 of the research series (T x C arrays, continuous days) and the climatology of the rolling sums."""
    if "base" in _STATE:
        return _STATE["base"]
    import pandas as pd
    d = pd.read_csv(AP / "county_daily_2003_2026.csv.gz", dtype={"county_code": str}, usecols=["date", "county_code", "P", "PET", "dd32"]); d["date"] = pd.to_datetime(d.date)
    codes = sorted(d.county_code.unique()); dates = pd.DatetimeIndex(sorted(d.date.unique()))
    arr = {k: d.pivot(index="date", columns="county_code", values=k).reindex(index=dates, columns=codes) for k in ("P", "PET", "dd32")}
    P, E, H = arr["P"].values, arr["PET"].values, arr["dd32"].values
    q = _rolls(P, E, H)
    mon = dates.month.values; yr = dates.year.values; basemask = (yr >= 2004) & (yr <= 2024)
    clim = {}
    for name, a in q.items():
        mu = np.zeros((13, len(codes))); sd = np.zeros((13, len(codes)))
        for m in range(1, 13):
            b = a[basemask & (mon == m)]
            mu[m] = np.nanmean(b, axis=0); sd[m] = pd.DataFrame(b).std(ddof=1).values
        clim[name] = (mu, sd)
    _STATE["base"] = {"dates": dates, "codes": codes, "P": P, "PET": E, "dd32": H, "clim": clim}
    return _STATE["base"]


def _rolls(P, E, H):
    import pandas as pd
    def roll(a, w):
        return pd.DataFrame(a).rolling(w, min_periods=int(w * 0.9)).sum().values
    return {"bal120": roll(P - E, 120), "bal30": roll(P - E, 30), "dd32_30": roll(H, 30)}


def _features(dates, P, E, H):
    """SPEI-120 deficit (>= 0), SPEI-30 deficit (>= 0) and the 30-day heat z, as in select_D.py."""
    b = _base(); q = _rolls(P, E, H); mon = dates.month.values; out = {}
    for name, key, sign in (("bal120", "spei120", -1.0), ("bal30", "spei30", -1.0), ("dd32_30", "zheat30", 1.0)):
        mu, sd = b["clim"][name]; z = np.full(q[name].shape, np.nan)
        for i, m in enumerate(mon):
            s = sd[m]; z[i] = (q[name][i] - mu[m]) / np.where(s > 0, s, np.nan)
        out[key] = sign * z
    return np.nan_to_num(np.maximum(out["spei120"], 0)), np.nan_to_num(np.maximum(out["spei30"], 0)), np.nan_to_num(out["zheat30"])


# ----------------------------------------------------------------------------------------- extension with gridMET and forecast days
def _ag_cells():
    """County -> (row, column) indices into the gridMET grid of its agricultural 1 km cells (all cells when fewer than 20), as in build_county_daily.py."""
    if "cells" in _STATE:
        return _STATE["cells"]
    from pyproj import Transformer
    from rasterio.features import rasterize
    from Agents.Weather_Counties import county_domain
    from Agents.Hazard_Layers import _GridMet
    features, labels, affine = county_domain(); codes = [f["properties"]["COUNTY"] for f in features]
    rows, cols = np.nonzero(labels); x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
    lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y); lab = labels[rows, cols]
    try:
        import pyogrio
        g = pyogrio.read_dataframe(ROOT / "Florida_Agriculture" / "alg_4326_fsaid13.fgb", columns=["ALG_ID"], read_geometry=True).to_crs(5070)
        ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=labels.shape, transform=affine, fill=0, dtype="uint8")[rows, cols].astype(bool)
    except Exception:
        ag = np.ones(len(rows), bool)
    z0 = _GridMet.year(2025); glat, glon = z0["lat"], z0["lon"]; dlat, dlon = abs(glat[1] - glat[0]), abs(glon[1] - glon[0])
    iy = np.round((glat[0] - lat) / dlat).astype(int); ix = np.round((lon - glon[0]) / dlon).astype(int); ok = (iy >= 0) & (iy < len(glat)) & (ix >= 0) & (ix < len(glon))
    W = {}
    for i, c in enumerate(codes):
        m = (lab == i + 1) & ok; ma = m & ag; sel = ma if ma.sum() >= 20 else m
        W[c] = (iy[sel], ix[sel])
    _STATE["cells"] = W
    return W


def _extension(start: date, end: date):
    """County daily P, PET, dd32 for start..end from gridMET observations and forecast fill. Returns (dates, P, PET, dd32, info)."""
    from Agents.Hazard_Layers import _gm_extended
    W = _ag_cells(); codes = _base()["codes"]
    days, P, E, T, info = _gm_extended(start, end)
    keep = (days >= np.datetime64(start)) & (days <= np.datetime64(end)); days, P, E, T = days[keep], P[keep], E[keep], T[keep]
    TX = T - 273.15; n = len(days)
    oP = np.full((n, len(codes)), np.nan); oE = np.full_like(oP, np.nan); oH = np.full_like(oP, np.nan)
    for j, c in enumerate(codes):
        if c not in W:
            continue
        yi, xi = W[c]
        oP[:, j] = np.nanmean(P[:, yi, xi], axis=1); oE[:, j] = np.nanmean(E[:, yi, xi], axis=1); oH[:, j] = np.nanmean(np.maximum(TX[:, yi, xi] - 32, 0), axis=1)
    return days, oP, oE, oH, info


def _series_to(day: date):
    """Research series followed by gridMET/forecast days up to `day`: (DatetimeIndex, P, PET, dd32, info)."""
    import pandas as pd
    b = _base(); last = b["dates"][-1].date()
    if day <= last:
        keep = b["dates"] <= pd.Timestamp(day)
        return b["dates"][keep], b["P"][keep], b["PET"][keep], b["dd32"][keep], {"filled": 0, "last_obs": str(last)}
    days, P, E, H, info = _extension(last + timedelta(days=1), day)
    dates = b["dates"].append(pd.DatetimeIndex(days.astype("datetime64[ns]")))
    return dates, np.vstack([b["P"], P]), np.vstack([b["PET"], E]), np.vstack([b["dd32"], H]), info


# ----------------------------------------------------------------------------------------- the day record
def half_year_of(day) -> Dict[str, Any]:
    """The half-year the index of a date runs over: April to September, or October to March (named by the year of its October)."""
    d = date.fromisoformat(day) if isinstance(day, str) else day
    if 4 <= d.month <= 9:
        return {"half": "april_september", "label": "April to September", "year": d.year, "start": date(d.year, 4, 1), "end": date(d.year, 9, 30), "months": SEASON, "flash": FLASH, "heat": FLASH}
    y = d.year if d.month >= 10 else d.year - 1
    return {"half": "october_march", "label": "October to March", "year": y, "start": date(y, 10, 1), "end": date(y + 1, 3, 31), "months": WINTER, "flash": WINTER_FLASH, "heat": WINTER_HEAT}


def _index_values(dates, s120, s30, hh, day: date):
    """Dz and the mean 120-day deficit of the half-year of `day`, to `day` (as gate_season_v2.py, with the months of the half-year)."""
    fit = _fit(); P = fit["params"]; c, c2 = P["flash_share_c"], P["heat_coef"]; mu, sd = fit["gate_season"]["heat_z_stats_season"]
    hy = half_year_of(day); C = s120.shape[1]
    idx = np.where((dates >= np.datetime64(hy["start"])) & (dates <= np.datetime64(day)))[0]
    if len(idx) == 0:
        return np.zeros(C), np.zeros(C)
    fl = np.isin(dates.month.values, hy["flash"]); ht = np.isin(dates.month.values, hy["heat"]); n = np.arange(1, len(idx) + 1)[:, None]
    run = np.cumsum(s120[idx], axis=0) / n; f = np.maximum.accumulate(np.where(fl[idx, None], s30[idx], 0), axis=0); h = np.maximum.accumulate(np.where(ht[idx, None], hh[idx], 0), axis=0)
    return ((run + c * f) * np.exp(c2 * (h - mu) / sd))[-1], run[-1]


def _season_values(dates, s120, s30, hh, day: date):
    """Dz and the mean deficit of the half-year of `day`, and S by group for its crop year: the April to September value to `day`, final from October, zero before April
    (as gate_season_v2.py and finalize_v3.py)."""
    Z = _table(); D = Z["base"]; fit = _fit(); P = fit["params"]; groups = Z["groups"]
    c, c2, rho = P["flash_share_c"], P["heat_coef"], P["rho"]; muh, sdh = P["H30_z_stats"]
    C = s120.shape[1]; S = np.zeros((C, len(groups)))
    dz, slow = _index_values(dates, s120, s30, hh, day)
    if day.month <= 3:
        return dz, slow, S
    yrs = dates.year.values; mon = dates.month.values
    ins = np.isin(mon, SEASON); fl = np.isin(mon, FLASH)
    idx = np.where((yrs == day.year) & ins & (dates <= np.datetime64(min(day, date(day.year, 9, 30)))))[0]
    if len(idx) == 0:
        return dz, slow, S
    n = np.arange(1, len(idx) + 1)[:, None]
    doy = np.minimum(dates.dayofyear.values, 365)
    for gi, g in enumerate(groups):
        phi = D["phen"][g].values[doy - 1].clip(0.02, 1)
        runp = np.cumsum(s120[idx] * phi[idx, None], axis=0) / n; f30 = np.maximum.accumulate(np.where(fl[idx, None], s30[idx] * phi[idx, None], 0), axis=0)
        h30 = np.maximum.accumulate(np.where(fl[idx, None], hh[idx] * phi[idx, None], 0), axis=0)
        S[:, gi] = (1 - np.exp(-P["theta"][g] * (runp + c * f30) ** rho * np.exp(c2 * (h30 - muh) / sdh)))[-1]
    return dz, slow, S


def _winter_index(d: date):
    """Dz and the mean deficit of an October to March date inside the research series, from that series (the research table holds no index for these months)."""
    key = d.isoformat(); hit = _WINTER_INDEX.get(key)
    if hit is None:
        import pandas as pd
        dates, P, E, H, _info = _series_to(d)
        keep = dates >= pd.Timestamp(half_year_of(d)["start"] - timedelta(days=140))      # a full 120-day window on the first day of the half-year
        s120, s30, hh = _features(dates[keep], P[keep], E[keep], H[keep])
        hit = _index_values(dates[keep], s120, s30, hh, d)
        if len(_WINTER_INDEX) > 2000:
            _WINTER_INDEX.clear()
        _WINTER_INDEX[key] = hit
    return hit


def _table_has_season_keys() -> bool:
    """Does the research npz carry Dz_season and slow_season? A rebuild of the daily product without gate_season_v2.py drops them, and the table loader then falls back to D."""
    if "has_dz" not in _STATE:
        z = np.load(AP / "daily_drought_2004_2026.npz", allow_pickle=True)
        _STATE["has_dz"] = "Dz_season" in z.files and "slow_season" in z.files
    return _STATE["has_dz"]


def table_day(day: str) -> Optional[Dict[str, Any]]:
    """Research-table values of a date. S and D come from the table; Dz_season and the seasonal deficit too when the table has them, otherwise they are computed from the
    research series with the same recipe (identical to gate_season_v2.py)."""
    Z = _table(); t = Z["didx"].get(day)
    if t is None:
        return None
    out = {"date": day, "counties": Z["counties"], "groups": Z["groups"], "D": np.nan_to_num(Z["D"][t].astype(float)), "S": Z["S"][t].astype(float), "source": "research table 2004-2026-10", "forecast": False}
    d = date.fromisoformat(day)
    if not 4 <= d.month <= 9:      # October to March: the index of the date's own half-year, from the research series
        dz, slow = _winter_index(d)
        out.update({"Dz_season": np.nan_to_num(dz), "slow": np.nan_to_num(slow)})
    elif _table_has_season_keys():
        out.update({"Dz_season": np.nan_to_num(Z["Dz_season"][t].astype(float)), "slow": np.nan_to_num(Z["slow_season"][t].astype(float))})
    else:
        dates, P, E, H, _info = _series_to(d)
        s120, s30, hh = _features(dates, P, E, H)
        dz, slow, _S = _season_values(dates, s120, s30, hh, d)
        out.update({"Dz_season": dz, "slow": slow})
    return out


def _path(day: str) -> Path:
    return CACHE_DIR / f"{day}.json"


def cached_day(day: str) -> Optional[Dict[str, Any]]:
    p = _path(day)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
        return ({**d, **{k: np.array(d[k], dtype=float) for k in ("Dz_season", "slow", "D", "S")}}) if d.get("version") == param_version() else None
    hit = _MEMORY.get(day)
    if hit and time.time() - hit[0] < FORECAST_TTL_S and hit[1].get("version") == param_version():
        return hit[1]
    return None


def has_day(day: str) -> bool:
    return day in _table()["didx"] or cached_day(day) is not None


def compute_day(day: str) -> Dict[str, Any]:
    with _lock(day):
        hit = table_day(day) or cached_day(day)
        if hit is not None:
            return hit
        d = date.fromisoformat(day); Z = _table(); codes = [str(c) for c in Z["counties"]]
        if d < date(2004, 1, 1):
            raise ValueError("county drought values start on 2004-01-01")
        if d > _today() + timedelta(days=7):
            raise ValueError("forecast values run to 7 days ahead")
        through = d      # the index of every date reads the weather to that date
        dates, P, E, H, info = _series_to(through)
        s120, s30, hh = _features(dates, P, E, H)
        dz, slow, S = _season_values(dates, s120, s30, hh, d)
        rec = {"Dz_season": dz, "slow": slow, "D": s120[-1], "S": S}
        forecast = bool(info.get("filled")) or d >= _today()
        out = {"date": day, "counties": codes, "groups": list(Z["groups"]), **rec, "source": "live", "season_through": (str(through) if through else None), "filled_days": int(info.get("filled", 0)),
               "computed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "forecast": forecast, "version": param_version()}
        if forecast:
            _MEMORY[day] = (time.time(), out)
        else:
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                tmp = _path(day).with_suffix(f".tmp{os.getpid()}")
                tmp.write_text(json.dumps({k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in out.items()}), encoding="utf-8"); os.replace(tmp, _path(day))
            except OSError:
                _MEMORY[day] = (time.time(), out)
        return out


def season_of(day: str) -> Dict[str, Any]:
    """The April to September season whose loss a date reads, by crop year: the season to the date from April to September, its final value (30 September) from
    October to December, and no season yet from January to March (the loss of the new crop year is zero)."""
    d = date.fromisoformat(day)
    if 4 <= d.month <= 9:
        return {"year": d.year, "ended": False, "started": True, "reference_day": day}
    if d.month >= 10:
        return {"year": d.year, "ended": True, "started": True, "reference_day": f"{d.year}-09-30"}
    return {"year": d.year, "ended": False, "started": False, "reference_day": None}


def get_day(day: str, compute: bool = False) -> Optional[Dict[str, Any]]:
    hit = table_day(day) or cached_day(day)
    if hit is not None:
        return hit
    if compute:
        return compute_day(day)
    return None


def missing_days(day: str, n: int = 1) -> List[str]:
    return [] if has_day(day) else [day]


def window_values(day: str, n: int = 1) -> List[Dict[str, Any]]:
    rec = get_day(day)
    if rec is None:
        raise NotCached(day, [day])
    return [rec]


def start_job(day: str) -> Dict[str, Any]:
    with _GUARD:
        job = JOBS.get(day)
        if job and job["status"] == "running":
            return job
        miss = missing_days(day); job = {"date": day, "status": "done" if not miss else "running", "total": len(miss), "done": 0, "error": None}; JOBS[day] = job
        if not miss:
            return job

    def run():
        try:
            compute_day(day); job.update(status="done", done=job["total"])
        except Exception as exc:
            job.update(status="error", error=str(exc)[:300])
    threading.Thread(target=run, daemon=True, name=f"county-drought-{day}").start()
    return job


def job_status(day: str) -> Dict[str, Any]:
    miss = missing_days(day); job = JOBS.get(day)
    if not miss:
        return {"date": day, "status": "cached", "missing": 0}
    if job and job["status"] == "running":
        return {"date": day, "status": "running", "missing": 1, "done": job["done"], "total": job["total"]}
    if job and job["status"] == "error":
        return {"date": day, "status": "error", "missing": 1, "error": job["error"]}
    return {"date": day, "status": "not_cached", "missing": 1, "estimate_seconds": 60}


def county_d_collection(day: str) -> Dict[str, Any]:
    """County map of the drought-heat index Dz for one date, coloured by tier, with the deficits behind it. A date outside the research table is computed once and cached."""
    from Agents.Weather_Counties import county_domain
    hy = half_year_of(day); se = {"half_year": hy["label"], "year": hy["year"], "start": hy["start"].isoformat(), "end": hy["end"].isoformat()}
    rec = get_day(day, compute=True); features, _l, _a = county_domain(); idx = {str(c): i for i, c in enumerate(rec["counties"])}; out = []
    for f in features:
        i = idx.get(f["properties"]["COUNTY"])
        if i is None:
            continue
        dz = float(np.nan_to_num(rec["Dz_season"][i])); lvl = _tier(dz)
        comps = {"spei": {"label": "120-day SPEI deficit today", "units": "σ", "mean": round(float(np.nan_to_num(rec["D"][i])), 2)},
                 "season": {"label": f"Mean 120-day deficit since {hy['start'].isoformat()}", "units": "σ", "mean": round(float(np.nan_to_num(rec["slow"][i])), 2)}}
        out.append({"type": "Feature", "geometry": f["geometry"], "properties": {**f["properties"], "fips": "12" + f["properties"]["COUNTY"], "mean": round(dz, 3), "bin": lvl - 1, "level": lvl,
                                                                                   "available_area_mean": dz, "coverage_fraction": 1.0, "status": "complete", "components": comps}})
    through = rec.get("season_through")
    note = ("research table" if rec.get("source", "").startswith("research")
            else "computed from gridMET" + (f" with {rec['filled_days']} forecast day(s)" if rec.get("filled_days") else ""))
    return {"type": "FeatureCollection", "features": out, "layer": "dindex", "date": day, "source": f"gridMET 4 km agricultural cells, {note}",
            "metadata": {"units": "Dz", "aggregation": f"county value of Dz for the {hy['label']} half-year to the date", "season": se, "bins": TIER_BINS, "level_count": 4,
                         "bin_policy": "tiers of Dz: baseline below 1.34, elevated 1.34 to 1.77, likely 1.77 to 2.78, severe 2.78 and above", "temporal_complete": True, "source_times": [], "source_urls": [],
                         "collection": "gridMET", "data_kind": "forecast" if rec.get("forecast") else "historical", "warning": None, "persistence": "2004 to 2026-10-09 research table; other dates computed once and cached"}}
