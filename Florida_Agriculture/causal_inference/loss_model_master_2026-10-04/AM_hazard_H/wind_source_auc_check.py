"""Item 6 of the 2026-11-12 review: does the AUC of H against Storm Events cyclone days depend on the wind source switching to HURDAT2 on storm days?
AUC of H (v2.1 formula, w0=4.73, a=0.221) under three wind rules, on all county-days and within storm-affected days only."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata
M = Path(__file__).resolve().parents[1]; AH = M/"AH_new_S"; AA = M/"AA_noaa_stormevents"; IP = M/"_inputs"
srcAA = open(AA/"fit_s_vs_stormevents.py").read(); ns = {}
exec(srcAA.split("# ---------------- detection metrics")[0].replace("from sklearn.linear_model import LogisticRegression", "").replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), ns)
yTC = ns["labels"]["TC"].astype(bool)                      # (days, counties)
zo = np.load(AH/"daily_S_storm_2004_2024.npz", allow_pickle=True); dates = pd.to_datetime(zo["dates"]); cs = list(zo["counties"]); w_day = zo["w_day"].astype(float); r_t = zo["r_t"].astype(float)
z = np.load(IP/"daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); keep = (dz >= "2004-01-01") & (dz <= "2024-12-31"); w_era = np.nan_to_num(z["values"][keep][..., 0].astype(float))
assert w_era.shape == w_day.shape == yTC.shape, (w_era.shape, w_day.shape, yTC.shape)
# HURDAT county p90 on closest day +-1
S_st = pd.read_csv(M/"C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
w_h = np.zeros_like(w_era); didx = {d: i for i, d in enumerate(dates)}; cidx = {c: i for i, c in enumerate(cs)}
for _, r in S_st.iterrows():
    if r.day in didx and r.county_code in cidx:
        for off in (-1, 0, 1):
            t = didx[r.day] + off
            if 0 <= t < len(dates): w_h[t, cidx[r.county_code]] = max(w_h[t, cidx[r.county_code]], r.w_h_p90)
w0, a = 4.73, 0.221
H = lambda w: (np.maximum(w - w0, 0) / 15) ** 2 * np.exp(a * r_t)
def auc(score, y):
    score = score.ravel(); y = y.ravel(); rk = rankdata(score); n1 = y.sum(); return round(float((rk[y].sum() - n1*(n1+1)/2) / (n1*(len(score)-n1))), 3)
rules = {"deployed (HURDAT on storm days, gust/1.3 otherwise)": w_day,
         "single source: gust/1.3 on all days": w_era/1.3,
         "single source: raw gust on all days": w_era,
         "HURDAT only, zero elsewhere": w_h}
anyday = (w_h > 0).any(axis=1)              # a cyclone within range of some FL county that day
pm3 = anyday.copy()
for off in range(-3, 4): pm3 |= np.roll(anyday, off)
out = {"n_county_days": int(yTC.size), "tc_positives": int(yTC.sum()), "storm_affected_days": int(anyday.sum()), "tc_positives_on_storm_affected_days": int(yTC[anyday].sum()), "pm3_days": int(pm3.sum()), "tc_positives_pm3": int(yTC[pm3].sum())}
for name, w in rules.items():
    h = H(w)
    out[name] = {"auc_H_all_days": auc(h, yTC), "auc_wind_all_days": auc(w, yTC),
                 "auc_H_within_storm_affected_days": auc(h[anyday], yTC[anyday]),
                 "auc_H_within_pm3_days": auc(h[pm3], yTC[pm3])}
    print(name, out[name])
json.dump(out, open(Path(__file__).resolve().parent/"wind_source_auc_check.json", "w"), indent=1); print("DONE")
