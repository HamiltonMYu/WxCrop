#!/usr/bin/env python3
"""Within-county spatial extremes of daily AORC rain from the cached reviewed coarse grids (30x33 blocks, county weight matrix from county_quantiles_2026_09_30)."""
import numpy as np, pandas as pd, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; R = Path("/path/to/WxCrop/research/ipwt_daily")
sys.path.insert(0, "/path/to/WxCrop"); from Agents.Weather_Counties import county_domain
codes = [f["properties"]["COUNTY"] for f in county_domain()[0]]
cm = np.load(R / "county_quantiles_2026_09_30/county_matrix.npz"); share = cm["weights"] / cm["area"][:, None]; assert share.shape[0] == len(codes)
big = share >= 0.05
def src(y): return next(p for p in [R / f"county_quantiles_2026_09_30/rain/{y}.npz", R / f"rma_hurricane_expansion_2026_10_01/coarse/rain/{y}.npz", R / f"monthly_county_grade_2026_10_01/rain/{y}.npz"] if p.exists())
rows = []
for y in range(2004, 2025):
    z = np.load(src(y)); raw = z["raw"].reshape(len(z["dates"]), -1); thr = z["thresholded"].reshape(len(z["dates"]), -1); assert raw.shape[1] == share.shape[1]
    r50 = np.nan_to_num(thr) @ share.T                                              # (nd, 67) county mean of rain on cells >= 50 mm
    rb = np.stack([np.nanmax(np.where(big[c][None, :], raw, np.nan), axis=1) for c in range(len(codes))], 1)  # (nd, 67) max block within county
    df = pd.DataFrame({"date": np.repeat(z["dates"], len(codes)), "county_code": np.tile(codes, len(z["dates"])), "r50": r50.ravel(), "rb": rb.ravel()})
    df["loss_ym"] = pd.to_datetime(df.date).dt.strftime("%Y-%m"); rows.append(df.groupby(["county_code", "loss_ym"]).agg(r50_max=("r50", "max"), r_bmax=("rb", "max")).reset_index()); print(y, src(y).parent.parent.name, f"r_bmax max {rb.max():.0f}", flush=True)
M = pd.concat(rows); M.to_csv(HERE / "county_month_rain_spatial.csv", index=False); print("DONE rain", len(M), M.describe().T[["50%", "max"]])
