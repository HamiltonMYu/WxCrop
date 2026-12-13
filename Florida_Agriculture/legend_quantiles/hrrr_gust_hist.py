"""Pooled histogram of HRRR daily-maximum surface gust over Florida land (3 km), for the wind-layer legend boundaries.
Samples 3 random days per month from 2014-08 to 2026-09 (seed fixed), takes the 24 hourly analyses of each day through the app's own HrrrWindProvider
(GRIB byte-range reads of the GUST message only, about 1.35 MB per hour), and keeps a 0.05 m/s histogram of the daily maximum per land cell.
Outputs go to the git-ignored runtime/legend_quantiles/ (per-day files, resumable). Run: python hrrr_gust_hist.py [--days N] [--workers K]"""
import sys, json, time, argparse, random, numpy as np
from datetime import date, timedelta
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1] / "runtime" / "legend_quantiles"; OUT = CACHE / "hrrr_days"; OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(HERE.parents[1]))
EDGES = np.arange(0, 100.05, 0.05)
def sample_days():
    f = CACHE / "hrrr_days.json"
    if f.exists(): return [date.fromisoformat(s) for s in json.load(open(f))]
    rng = random.Random(20261019); days = []
    y, m = 2014, 8
    while (y, m) <= (2026, 9):
        n = (date(y + (m == 12), m % 12 + 1, 1) - date(y, m, 1)).days
        days += [date(y, m, d) for d in sorted(rng.sample(range(1, n + 1), 3))]
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    json.dump([d.isoformat() for d in days], open(f, "w")); return days
def one(d):
    f = OUT / f"{d.isoformat()}.npz"
    if f.exists(): return d, 0.0, "cached"
    t0 = time.time()
    from Agents.On_Demand_Weather import HrrrWindProvider, FLORIDA_BBOX
    from Agents.Daily_Rain import _land_mask
    g = HrrrWindProvider().fetch(d, FLORIDA_BBOX)
    land = _land_mask(g); v = g.values[land]; fin = np.isfinite(v)
    hist = np.histogram(v[fin & (v > 0)], bins=EDGES)[0]
    np.savez(f, hist=hist, zeros=int((fin & (v <= 0)).sum()), nan=int((~fin).sum()), hours=len(g.source_times), cells=int(land.sum()))
    return d, time.time() - t0, f"{len(g.source_times)}/24 h"
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=0); ap.add_argument("--workers", type=int, default=4); a = ap.parse_args()
    days = sample_days(); days = days[:a.days] if a.days else days
    print("sampled days", len(days), days[0], days[-1], flush=True); t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for d, dt, note in ex.map(one, days): print(d, f"{dt:.0f}s", note, f"elapsed {time.time()-t0:.0f}s", flush=True)
    H = np.zeros(len(EDGES) - 1, np.int64); Z = N = 0; part = 0
    for f in sorted(OUT.glob("*.npz")):
        z = np.load(f); H += z["hist"]; Z += int(z["zeros"]); N += int(z["nan"]); part += int(z["hours"] < 24)
    np.savez(CACHE / "hrrr_gust_hist.npz", hist=H, zeros=Z, nan=N, edges=EDGES)
    c = np.cumsum(H); tot = c[-1]; print("land cell-days", int(tot) + Z, "zeros", Z, "partial days", part)
    for q in (.5, .75, .9, .95, .975, .99): print("Q%g gust (m/s): %.2f" % (q * 100, EDGES[1:][np.searchsorted(c, q * tot)]))
