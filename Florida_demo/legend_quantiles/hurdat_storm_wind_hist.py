"""Pooled histogram of the HURDAT2 best-track parametric sustained-wind field (the wind layer's value on storm days) over Florida land, 2004-01-01..2025-12-31,
and the list of storm days. A storm day is a date on which HurdatFirstWindProvider returns the storm field (a cyclone put >= 10 m/s on Florida).
Outputs: runtime/legend_quantiles/hurdat_storm_days.json and hurdat_storm_hist.npz (git-ignored). Run: python hurdat_storm_wind_hist.py"""
import sys, json, time, numpy as np
from datetime import date, timedelta
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; sys.path.insert(0, str(ROOT))
CACHE = ROOT / "runtime" / "legend_quantiles"; CACHE.mkdir(parents=True, exist_ok=True)
from Agents.Hazard_Layers import HurdatFirstWindProvider
from Agents.On_Demand_Weather import FLORIDA_BBOX
from rasterio.features import geometry_mask
EDGES = np.arange(0, 100.05, 0.05)
p = HurdatFirstWindProvider(); feature = json.loads((ROOT / "Agents/data/florida_boundary.geojson").read_text())
hist = np.zeros(len(EDGES) - 1, np.int64); zeros = 0; days = []; t0 = time.time(); d = date(2004, 1, 1); n = 0
while d <= date(2025, 12, 31):
    hit = p._storm_field(d, FLORIDA_BBOX)
    if hit is not None:
        v, tr, used = hit
        m = geometry_mask([feature["geometry"]], v.shape, tr, invert=True); x = v[m]; x = x[np.isfinite(x)]
        hist += np.histogram(x[x > 0], bins=EDGES)[0]; zeros += int((x <= 0).sum()); days.append(d.isoformat()); n += 1
        if n % 25 == 0: print(n, "storm days, at", d, f"{time.time()-t0:.0f}s", flush=True)
    d += timedelta(days=1)
json.dump(days, open(CACHE / "hurdat_storm_days.json", "w")); np.savez(CACHE / "hurdat_storm_hist.npz", hist=hist, zeros=zeros, edges=EDGES)
c = zeros + np.cumsum(hist); tot = c[-1]; print("storm days", len(days), "land cells", int(tot))
for q in (.5, .75, .9, .95, .99, .999): print("Q%g sustained field on storm days (m/s): %.2f" % (q * 100, EDGES[1:][np.searchsorted(c, q * tot)]))
