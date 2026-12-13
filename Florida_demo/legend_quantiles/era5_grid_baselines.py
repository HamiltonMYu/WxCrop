"""Legend baselines on the ERA5 0.25-degree Florida grid (the earlier county-quantile experiment's databases, research/ipwt_daily/long_reference_data):
(1) wind gust: ERA5-cell daily maximum gust 2004-01-01..2014-07-29 mixed with the HRRR sample (hrrr_gust_hist.py) with weights by number of days each source serves in the layer;
(2) 7-day rain: AORC daily totals aggregated to ERA5 cells (county_quantiles_2026_09_30/rain/*.npz), 2004-2020, 7-day rolling sums.
Prints Q50/Q75/Q90/Q95/Q99. Run with the repository's Python after hrrr_gust_hist.py."""
import numpy as np, glob
from pathlib import Path
R = Path("/path/to/WxCrop/research/ipwt_daily"); CACHE = Path(__file__).resolve().parents[2] / "runtime" / "legend_quantiles"
land = np.load(R / "long_reference_data/era5_weights.npz")["full"] > 0
vals = []
for y in range(2004, 2015):
    z = np.load(glob.glob(str(R / f"long_reference_data/era5_yearly/**/{y}_daily.npz"), recursive=True)[0], allow_pickle=True)
    keep = z["dates"].astype("datetime64[D]") <= np.datetime64("2014-07-29"); vals.append(np.where(z["valid"], z["gust_m_s"], np.nan)[keep][:, land].ravel())
v = np.concatenate(vals); v = v[np.isfinite(v)]; EDGES = np.arange(0, 100.05, 0.05)
h_e = np.histogram(v[v > 0], bins=EDGES)[0]; h_h = np.load(CACHE / "hrrr_gust_hist.npz")["hist"]
d_e = (np.datetime64("2014-07-30") - np.datetime64("2004-01-01")).astype(int); d_h = (np.datetime64("2026-10-01") - np.datetime64("2014-07-30")).astype(int)
cdf = d_e / (d_e + d_h) * np.cumsum(h_e) / h_e.sum() + d_h / (d_e + d_h) * np.cumsum(h_h) / h_h.sum()
print("wind gust (ERA5 + HRRR mixed):", " / ".join(f"{EDGES[1:][np.searchsorted(cdf, q)]:.2f}" for q in (.5, .75, .9, .95, .99, .999)))
rain = np.concatenate([np.load(R / f"county_quantiles_2026_09_30/rain/{y}.npz", allow_pickle=True)["raw"] for y in range(2004, 2021)])
c = np.cumsum(np.nan_to_num(rain), axis=0, dtype=np.float64); r7 = np.full(rain.shape, np.nan, np.float32); r7[6:] = c[6:] - np.vstack([np.zeros((1, *rain.shape[1:])), c[:-7]])
x = r7[6:][:, land]; x = x[np.isfinite(x)]
print("AORC 7-day rain (mm, ERA5 cells):", " / ".join(f"{np.quantile(x, q):.1f}" for q in (.5, .75, .9, .95, .99, .999)))
