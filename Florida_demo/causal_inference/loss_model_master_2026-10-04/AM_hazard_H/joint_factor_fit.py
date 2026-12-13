"""Do ponding and wet hours add detection beyond wind and rain? Leave-one-year-out logistic regression of the Storm Events tropical-cyclone
county-days (same labels and same deployed inputs as single_factor_auc.py) on subsets of the four quantities, features z-scored on the
training years. Reports the held-out AUC of each subset. Writes joint_factor_fit.json. Run with the NASA-Graph-Agent venv."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; AA = M / "AA_noaa_stormevents"; IP = M / "_inputs"
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}
exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA)
yTC = nsAA["labels"]["TC"].astype(bool); dates = pd.to_datetime(nsAA["dates"]) if "dates" in nsAA else None
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); w = zn["w_day"].astype(float); r = zn["r_t"].astype(float); dn = pd.to_datetime(zn["dates"])
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); keep = (dz >= "2004-01-01") & (dz <= "2024-12-31"); V = z["values"][keep].astype(float)
names = list(z["names"]); h = np.nan_to_num(V[..., names.index("h")]); d = np.nan_to_num(V[..., names.index("d")])
assert w.shape == yTC.shape == h.shape, (w.shape, yTC.shape, h.shape)
T, C = w.shape; years = np.repeat(dn.year.values, C); y = yTC.ravel()
X = {"wind": np.nan_to_num(w).ravel(), "rain": np.nan_to_num(r).ravel(), "ponding": np.log1p(np.maximum(h.ravel(), 0)), "wet_hours": np.log1p(np.maximum(d.ravel(), 0))}
def auc(score, yy): rk = rankdata(score); n1 = yy.sum(); return float((rk[yy].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
def loyo(cols):
    A = np.column_stack([X[c] for c in cols]); pred = np.zeros(len(y)); coefs = []
    for yr in range(2004, 2025):
        tr, te = years != yr, years == yr; mu, sd = A[tr].mean(0), A[tr].std(0) + 1e-9
        m = LogisticRegression(C=1.0, max_iter=500).fit((A[tr] - mu) / sd, y[tr]); pred[te] = m.decision_function((A[te] - mu) / sd); coefs.append(m.coef_[0])
    return round(auc(pred, y), 4), [round(float(v), 2) for v in np.mean(coefs, 0)]
SUBSETS = [["wind"], ["rain"], ["ponding"], ["wet_hours"], ["wind", "rain"], ["wind", "ponding"], ["wind", "wet_hours"], ["wind", "rain", "ponding"], ["wind", "rain", "wet_hours"], ["wind", "ponding", "wet_hours"], ["wind", "rain", "ponding", "wet_hours"]]
out = {"n_county_days": int(y.size), "tc_positives": int(y.sum()), "single_auc_rank": {k: round(auc(X[k], y), 3) for k in X}, "loyo_logistic": {}}
for cols in SUBSETS:
    a, cf = loyo(cols); out["loyo_logistic"]["+".join(cols)] = {"heldout_auc": a, "mean_coef_z": dict(zip(cols, cf))}; print("+".join(cols), a, dict(zip(cols, cf)))
json.dump(out, open(HERE / "joint_factor_fit.json", "w"), indent=1)
