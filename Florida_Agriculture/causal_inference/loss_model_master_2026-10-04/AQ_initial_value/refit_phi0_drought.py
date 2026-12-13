"""EXPERIMENT ONLY: drought-heat line (AP) with phi0 variants. D_phimean = season mean of D*phi (Apr-Sep), S_g = 1-exp(-theta_g D_phimean^rho); LOYO by crop year."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AP = M / "AP_drought_heat"
src = open(HERE / "refit_phi0_v2.py").read(); exec(src.split("# ---------- hurricane panel")[0])   # phi_tables, GROUPS, PHI0, days
d = pd.read_csv(AP / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120"]); d["date"] = pd.to_datetime(d.date); d["county_code"] = d.county_code.str.zfill(3); d["year"] = d.date.dt.year
d = d[d.date.dt.month.isin([4, 5, 6, 7, 8, 9])]; doy = d.date.dt.dayofyear.clip(1, 365).values; Dpos = d.spei120.fillna(0).clip(lower=0).values
panel = pd.read_csv(AP / "panel_season_spei120.csv.gz", dtype={"county_code": str}); panel["county_code"] = panel.county_code.str.zfill(3)
print("season panel", len(panel), "cols", [c for c in panel.columns][:16])
def season_table(T):
    rows = []
    for g in GROUPS:
        phi = T[g].values[doy - 1]; s = d.assign(Dp=Dpos * phi).groupby(["county_code", "year"]).Dp.mean().rename("D_phimean").reset_index(); s["group"] = g; rows.append(s)
    return pd.concat(rows)
def S_of(x, df): th, rho = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.D_phimean.values ** rho)
def loss(x, df): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df): return minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(1.0)], args=(df,), method="L-BFGS-B").x
out = {}
import os; VARIANTS = tuple(os.environ.get("VARIANTS", "v5,A,B").split(",")); OUT_SUFFIX = os.environ.get("OUT_SUFFIX", "")
for v in VARIANTS:
    T = phi_tables(v); st = season_table(T); w = panel.drop(columns=[c for c in panel.columns if c == "D_phimean"]).merge(st, on=["county_code", "year", "group"], how="inner")
    w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True); pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; pred[te] = S_of(fit(w[tr]), w[te])
    ex = (w.D_phimean > 0).values; xf = fit(w)
    r = {"n": int(len(w)), "exposed_spearman": round(float(spearmanr(pred[ex], w.d[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d[ex] * w.liability[ex]).sum()), 3), "rho": round(float(np.exp(xf[8])), 3)}
    for g in ("peanut", "cotton", "grain_oilseed", "vegetable", "citrus"):
        m = ex & (w.group == g).values; r[g] = (round(float(spearmanr(pred[m], w.d[m])[0]), 3), round(float((pred[m] * w.liability[m]).sum() / max((w.d[m] * w.liability[m]).sum(), 1)), 2))
    out[v] = r; print(v, json.dumps(r), flush=True)
json.dump(out, open(HERE / f"refit_phi0_drought_results{OUT_SUFFIX}.json", "w"), indent=1, default=float); print("DONE")
