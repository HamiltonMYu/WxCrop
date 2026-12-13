#!/usr/bin/env python3
"""Raw NBM 12-h TMIN (deployed read path, bilinear onto the PRISM grid) vs PRISM observed tmin at the Florida farmland PRISM cells, for every Nov-Mar night
2020-11-01..2026-03-31 and leads 12/24/48/72/120/168 h. Output tmin_pairs.npz: nights, leads, cells, fc[night, lead, cell], obs[night, cell], lead_actual[night, lead], issue[night, lead]."""
import sys, time, threading
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import numpy as np, pandas as pd, requests, rasterio
from Agents.Hazard_Layers import _NbmExtra, _reproject_to, PrismTminProvider, LM
from Agents.On_Demand_Weather import WeatherDataError
from Agents import County_Daily_Freeze as CDF
HERE = Path(__file__).resolve().parent; AO = LM / "AO_freeze"; LEADS = [12, 24, 48, 72, 120, 168]
nbm = _NbmExtra(); TEMPLATE = PrismTminProvider().template(); cm = CDF._cellmap()
CELLS = np.unique(np.concatenate([u[aw > 0] for u, aw in cm["map"].values()]))
z = np.load(AO / "daily_freeze_2004_2026.npz", allow_pickle=True); DATES = pd.to_datetime(z["dates"].astype(str))
m = (DATES >= "2020-11-01") & (DATES <= "2026-03-31") & DATES.month.isin([11, 12, 1, 2, 3]); NIGHTS = [d.date() for d in DATES[m]]
LOG = open(HERE / "build.log", "a"); lock = threading.Lock()
def log(*a):
    with lock: print(*a, file=LOG, flush=True); print(*a, flush=True)

def read(issue, L, suffix):
    try: return nbm._read(issue, L, suffix)
    except (WeatherDataError, requests.RequestException): return None

def tmin_field(valid, L):
    for k in range(5):
        issue = valid - timedelta(hours=L + 6 * k); La = L + 6 * k
        r = read(issue, La, f":TMIN:2 m above ground:{La-12}-{La} hour min fcst:")
        if r is not None:
            v, tr, crs = r; v = v - 273.15 if np.nanmean(v) > 100 else v; return v, tr, crs, issue, La
    return None

def obs(night):
    p = PrismTminProvider.cache_dir / f"fl_tmin_{night + timedelta(days=1):%Y%m%d}.tif"
    if not p.exists(): raise RuntimeError(f"PRISM missing {p}")
    with rasterio.open(p) as src:
        a = src.read(1).astype("float32"); a[a == src.nodata] = np.nan
    return a.ravel()[CELLS]

def one(job):
    i, j = job; night, L = NIGHTS[i], LEADS[j]; valid = datetime(night.year, night.month, night.day, 12, tzinfo=timezone.utc) + timedelta(days=1)
    t = tmin_field(valid, L)
    if t is None: log("MISSING", night, L); return i, j, None, None, None
    v, tr, crs, issue, La = t; g = _reproject_to(v, tr, crs, TEMPLATE)
    return i, j, np.asarray(g, "float32").ravel()[CELLS], La, issue.isoformat()

if __name__ == "__main__":
    t0 = time.time(); N, K, C = len(NIGHTS), len(LEADS), len(CELLS); log(N, "nights", K, "leads", C, "cells")
    OBS = np.stack([obs(d) for d in NIGHTS]); log("obs read", OBS.shape, "nan share", float(np.isnan(OBS).mean()))
    FC = np.full((N, K, C), np.nan, "float32"); LA = np.full((N, K), -1, "int16"); ISS = np.full((N, K), "", dtype="U25")
    jobs = [(i, j) for i in range(N) for j in range(K)]
    if len(sys.argv) > 1 and sys.argv[1] == "test": jobs = jobs[:3]
    done = [0]
    def run(job):
        r = one(job); done[0] += 1
        if done[0] % 200 == 0: log(f"{done[0]}/{len(jobs)} {time.time()-t0:.0f}s")
        return r
    with ThreadPoolExecutor(10) as ex:
        for i, j, arr, La, iss in ex.map(run, jobs):
            if arr is not None: FC[i, j] = arr; LA[i, j] = La; ISS[i, j] = iss
    np.savez_compressed(HERE / ("tmin_pairs_test.npz" if len(jobs) <= 3 else "tmin_pairs.npz"), nights=np.array([str(d) for d in NIGHTS]), leads=np.array(LEADS), cells=CELLS, fc=FC, obs=OBS, lead_actual=LA, issue=ISS)
    log("done", f"{time.time()-t0:.0f}s", "missing night-leads", int((LA < 0).sum()), "lead stepped back", int(((LA > 0) & (LA != np.array(LEADS)[None, :])).sum()))
