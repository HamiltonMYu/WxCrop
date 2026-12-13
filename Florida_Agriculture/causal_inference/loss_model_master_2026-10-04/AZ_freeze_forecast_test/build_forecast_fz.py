#!/usr/bin/env python3
"""Forecast county freeze index Fz_C from archived NOAA NBM runs, along the deployed path (Agents/Hazard_Layers + Agents/County_Daily_Freeze rules), for the nights and leads of policy.json.
Run from the repo root with the venv python: .../python AZ_freeze_forecast_test/build_forecast_fz.py
Output county_night_forecast.csv: night, lead_h (nominal), lead_actual_h, issue_tmin, issue_cloud, county_code, F_deb, tmin_deb, F_raw, tmin_raw, tcc, mult, Fz_deb, Fz_raw, set."""
import sys, time, json, threading
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
ROOT = Path(__file__).resolve().parents[4]; sys.path.insert(0, str(ROOT))
import numpy as np, pandas as pd, requests
from rasterio.enums import Resampling
from Agents.Hazard_Layers import _NbmExtra, _nbm_tmin_debias, _reproject_to, PrismTminProvider, LM
from Agents.On_Demand_Weather import WeatherDataError
from Agents.County_Daily_Index import _project
from Agents.Weather_Counties import county_domain
from Agents import County_Daily_Freeze as CDF
HERE = Path(__file__).resolve().parent; AO = LM / "AO_freeze"
LEADS = [12, 24, 48, 72, 120, 168]; LEAD_B = 48
P = json.loads((AO / "fit_freeze_layer.json").read_text())["params"]; MU, SD, C = P["tcc_mean"], P["tcc_sd"], P["tcc_coef"]
z = np.load(AO / "daily_freeze_2004_2026.npz", allow_pickle=True); DATES = pd.to_datetime(z["dates"].astype(str)); CODES = [str(c) for c in z["counties"]]
FZ_AN = z["F"] * np.sqrt(z["tcc_mult"])
nbm = _NbmExtra(); TEMPLATE = PrismTminProvider().template(); cm = CDF._cellmap(); DESIGN = cm["design"]
features, labels, _a = county_domain(); BY = {f["properties"]["COUNTY"]: k for k, f in enumerate(features)}
LOG = open(HERE / "build.log", "a"); lock = threading.Lock()
def log(*a):
    with lock: print(*a, file=LOG, flush=True); print(*a, flush=True)

def nights():
    m = (DATES >= "2020-11-01") & (DATES <= "2026-03-31") & DATES.month.isin([11, 12, 1, 2, 3])
    allb = [d.date() for d in DATES[m]]; smax = np.nanmax(FZ_AN[m], axis=1); seta = [d for d, s in zip(allb, smax) if s >= 1.3]
    return seta, allb

def read(issue, L, suffix):
    try: return nbm._read(issue, L, suffix)
    except (WeatherDataError, requests.RequestException) as exc: return None

def tmin_field(valid, L):
    """TMIN 12-h min valid at `valid` from the cycle issued L h before; step back 6 h up to 4 times. Returns (v, tr, crs, issue, lead_actual) or None."""
    for k in range(5):
        issue = valid - timedelta(hours=L + 6 * k); La = L + 6 * k
        r = read(issue, La, f":TMIN:2 m above ground:{La-12}-{La} hour min fcst:")
        if r is not None:
            v, tr, crs = r; v = v - 273.15 if np.nanmean(v) > 100 else v; return v, tr, crs, issue, La
    return None

def cloud_field(night, issue0):
    """Mean TCDC at 12Z d, 18Z d, 00Z d+1, 06Z d+1 from the newest cycle at or before issue0 with all leads >= 1 h and present (<= 8 steps of 6 h). Returns (arr, tr, crs, issue) or None."""
    ends = [datetime(night.year, night.month, night.day, h % 24, tzinfo=timezone.utc) + timedelta(days=h // 24) for h in (12, 18, 24, 30)]
    issue = issue0
    for k in range(9):
        leads = [int((e - issue).total_seconds() // 3600) for e in ends]
        if all(1 <= L <= 240 for L in leads) and all((L <= 36) or (L <= 192 and L % 3 == 0) or (L % 6 == 0) for L in leads):
            vs = [read(issue, L, f":TCDC:surface:{L} hour fcst:") for L in leads]
            if all(v is not None for v in vs): return np.nanmean(np.stack([v[0] for v in vs]), axis=0), vs[0][1], vs[0][2], issue
        issue -= timedelta(hours=6)
    return None

def county_values(tmin_grid):
    """County F (farmland-weighted mean exceedance) and coldest farmland cell, the County_Daily_Freeze rule."""
    tmin = np.asarray(tmin_grid, "float64").ravel(); dep = np.maximum(DESIGN - tmin, 0)
    F = np.zeros(len(CODES)); tcold = np.full(len(CODES), np.nan)
    for i, cc in enumerate(CODES):
        if cc not in cm["map"]: continue
        u, aw = cm["map"][cc]; F[i] = float(np.nansum(dep[u] * aw)); tt = tmin[u]; sel = aw > 0
        if np.isfinite(tt[sel]).any(): tcold[i] = float(np.nanmin(tt[sel]))
    return F, tcold

def county_cloud(cloud_on_template):
    g = _project(cloud_on_template, TEMPLATE.transform, TEMPLATE.crs, Resampling.bilinear); out = np.full(len(CODES), np.nan)
    for i, cc in enumerate(CODES):
        k = BY.get(cc)
        if k is None: continue
        v = g[labels == k + 1]; v = v[np.isfinite(v)]
        if v.size >= 10: out[i] = float(v.mean()) / 100.0
    return out

def one(job):
    night, L, which = job; valid = datetime(night.year, night.month, night.day, 12, tzinfo=timezone.utc) + timedelta(days=1)
    t = tmin_field(valid, L)
    if t is None: log("MISSING tmin", night, L); return []
    v, tr, crs, issue, La = t
    deb = _reproject_to(_nbm_tmin_debias(v, La), tr, crs, TEMPLATE); raw = _reproject_to(v, tr, crs, TEMPLATE)
    F_d, tc_d = county_values(deb); F_r, tc_r = county_values(raw)
    c = cloud_field(night, issue)
    if c is None: log("MISSING cloud", night, L, "-> mult 1"); tcc = np.full(len(CODES), np.nan); issue_c = None
    else: tcc = county_cloud(_reproject_to(c[0], c[1], c[2], TEMPLATE)); issue_c = c[3].isoformat()
    mult = np.exp(C * ((np.where(np.isfinite(tcc), tcc, MU) - MU) / SD))
    rows = [{"night": str(night), "lead_h": L, "lead_actual_h": La, "issue_tmin": issue.isoformat(), "issue_cloud": issue_c, "county_code": cc, "F_deb": F_d[i], "tmin_deb": tc_d[i], "F_raw": F_r[i], "tmin_raw": tc_r[i],
             "tcc": tcc[i], "mult": mult[i], "Fz_deb": F_d[i] * np.sqrt(mult[i]), "Fz_raw": F_r[i] * np.sqrt(mult[i]), "set": which} for i, cc in enumerate(CODES)]
    return rows

if __name__ == "__main__":
    t0 = time.time(); seta, allb = nights(); log(len(seta), "freeze nights,", len(allb), "all nights")
    jobs = [(d, L, "a") for d in seta for L in LEADS] + [(d, LEAD_B, "b") for d in allb if d not in set(seta)]
    if len(sys.argv) > 1 and sys.argv[1] == "test": jobs = jobs[:2]
    log(len(jobs), "jobs"); done = [0]
    def run(j):
        r = one(j); done[0] += 1
        if done[0] % 50 == 0: log(f"{done[0]}/{len(jobs)} {time.time()-t0:.0f}s")
        return r
    with ThreadPoolExecutor(10) as ex: res = list(ex.map(run, jobs))
    R = pd.DataFrame([r for rs in res for r in rs]); R.to_csv(HERE / ("county_night_forecast_test.csv" if len(jobs) <= 2 else "county_night_forecast.csv"), index=False)
    log("rows", len(R), f"{time.time()-t0:.0f}s"); print(R.groupby(["set", "lead_h"]).night.nunique())
