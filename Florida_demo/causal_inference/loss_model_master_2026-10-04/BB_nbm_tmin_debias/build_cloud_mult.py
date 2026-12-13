#!/usr/bin/env python3
"""Forecast night-cloud multiplier per county for every night and lead of tmin_pairs.npz, from the NBM run of the tmin field (policy.json, data.forecast_cloud).
Same rule as AZ_freeze_forecast_test/build_forecast_fz.py cloud_field/county_cloud. Output cloud_mult.npz: nights, leads, counties, tcc[night, lead, county], mult[night, lead, county], issue_cloud[night, lead].
Run: /path/to/WxCrop/.venv/bin/python build_cloud_mult.py   (argument `test` = three jobs)"""
import sys, time, json, threading
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import numpy as np, pandas as pd, requests
from rasterio.enums import Resampling
from Agents.Hazard_Layers import _NbmExtra, _reproject_to, PrismTminProvider, LM
from Agents.On_Demand_Weather import WeatherDataError
from Agents.County_Daily_Index import _project
from Agents.Weather_Counties import county_domain
HERE = Path(__file__).resolve().parent; AO = LM / "AO_freeze"
P = json.loads((AO / "fit_freeze_layer.json").read_text())["params"]; MU, SD, C = P["tcc_mean"], P["tcc_sd"], P["tcc_coef"]
Z = np.load(HERE / "tmin_pairs.npz"); NIGHTS = [pd.Timestamp(str(x)).date() for x in Z["nights"]]; LEADS = [int(x) for x in Z["leads"]]; ISS = Z["issue"]; LA = Z["lead_actual"]
z = np.load(AO / "daily_freeze_2004_2026.npz", allow_pickle=True); CODES = [str(c) for c in z["counties"]]
nbm = _NbmExtra(); TEMPLATE = PrismTminProvider().template(); features, labels, _a = county_domain(); BY = {f["properties"]["COUNTY"]: k for k, f in enumerate(features)}
LOG = open(HERE / "build_cloud.log", "a"); lock = threading.Lock()
def log(*a):
    with lock: print(*a, file=LOG, flush=True); print(*a, flush=True)

def read(issue, L, suffix):
    try: return nbm._read(issue, L, suffix)
    except (WeatherDataError, requests.RequestException): return None

def cloud_field(night, issue0):
    """Mean TCDC at 12Z d, 18Z d, 00Z d+1, 06Z d+1 from the newest cycle at or before issue0 with all leads >= 1 h and present (<= 8 steps of 6 h)."""
    ends = [datetime(night.year, night.month, night.day, h % 24, tzinfo=timezone.utc) + timedelta(days=h // 24) for h in (12, 18, 24, 30)]; issue = issue0
    for k in range(9):
        leads = [int((e - issue).total_seconds() // 3600) for e in ends]
        if all(1 <= L <= 240 for L in leads) and all((L <= 36) or (L <= 192 and L % 3 == 0) or (L % 6 == 0) for L in leads):
            vs = [read(issue, L, f":TCDC:surface:{L} hour fcst:") for L in leads]
            if all(v is not None for v in vs): return np.nanmean(np.stack([v[0] for v in vs]), axis=0), vs[0][1], vs[0][2], issue
        issue -= timedelta(hours=6)
    return None

def county_cloud(cloud_on_template):
    g = _project(cloud_on_template, TEMPLATE.transform, TEMPLATE.crs, Resampling.bilinear); out = np.full(len(CODES), np.nan)
    for i, cc in enumerate(CODES):
        k = BY.get(cc)
        if k is None: continue
        v = g[labels == k + 1]; v = v[np.isfinite(v)]
        if v.size >= 10: out[i] = float(v.mean()) / 100.0
    return out

def one(job):
    i, j = job
    if LA[i, j] < 0: return i, j, None, ""
    issue0 = datetime.fromisoformat(str(ISS[i, j])); c = cloud_field(NIGHTS[i], issue0)
    if c is None: log("MISSING cloud", NIGHTS[i], LEADS[j]); return i, j, None, ""
    return i, j, county_cloud(_reproject_to(c[0], c[1], c[2], TEMPLATE)), c[3].isoformat()

if __name__ == "__main__":
    t0 = time.time(); N, K = len(NIGHTS), len(LEADS); jobs = [(i, j) for i in range(N) for j in range(K)]; test = len(sys.argv) > 1 and sys.argv[1] == "test"
    if test: jobs = [(30, 0), (30, 2), (30, 5)]
    log(len(jobs), "jobs"); done = [0]
    def run(job):
        r = one(job); done[0] += 1
        if done[0] % 200 == 0: log(f"{done[0]}/{len(jobs)} {time.time()-t0:.0f}s")
        return r
    TCC = np.full((N, K, len(CODES)), np.nan, "float32"); IC = np.full((N, K), "", dtype="U25")
    with ThreadPoolExecutor(12) as ex:
        for i, j, tcc, iss in ex.map(run, jobs):
            if tcc is not None: TCC[i, j] = tcc; IC[i, j] = iss
    MULT = np.exp(C * ((np.where(np.isfinite(TCC), TCC, MU) - MU) / SD)).astype("float32")
    if test: print(NIGHTS[30], TCC[30, [0, 2, 5], :3], MULT[30, [0, 2, 5], :3], IC[30]); sys.exit()
    np.savez_compressed(HERE / "cloud_mult.npz", nights=Z["nights"], leads=Z["leads"], counties=np.array(CODES), tcc=TCC, mult=MULT, issue_cloud=IC)
    nocloud = int(((IC == "") & (LA >= 0)).sum()); log("done", f"{time.time()-t0:.0f}s", "night-leads with tmin but no cloud", nocloud)
