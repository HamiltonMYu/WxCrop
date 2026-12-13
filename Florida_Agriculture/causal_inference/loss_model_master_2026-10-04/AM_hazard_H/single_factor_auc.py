"""AUC for detecting tropical-cyclone county-days (NCEI Storm Events, Florida, 2004-2024) of each weather quantity on its own: wind (the H input, storm field on storm days and gust/1.3 otherwise), standardised log rain (the H input), NWM ponded depth and 7-day wet hours. Descriptive, rank-based (so any monotone transform gives the same AUC). Writes single_factor_auc.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; AA = M / "AA_noaa_stormevents"; IP = M / "_inputs"
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}
exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA)
yTC = nsAA["labels"]["TC"].ravel().astype(bool)
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); w = zn["w_day"].astype(float); r = zn["r_t"].astype(float)
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); keep = (dz >= "2004-01-01") & (dz <= "2024-12-31"); V = z["values"][keep].astype(float)
names = list(z["names"]); h = np.nan_to_num(V[..., names.index("h")]); d = np.nan_to_num(V[..., names.index("d")])
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
out = {"n_county_days": int(yTC.size), "tc_positives": int(yTC.sum())}
for k, a in (("wind", w), ("rain", r), ("ponding", h), ("wet_hours", d)):
    assert a.size == yTC.size, (k, a.shape, yTC.shape)
    out[k] = round(auc(np.nan_to_num(a).ravel(), yTC), 3); print(k, out[k])
json.dump(out, open(HERE / "single_factor_auc.json", "w"), indent=1); print(out)
