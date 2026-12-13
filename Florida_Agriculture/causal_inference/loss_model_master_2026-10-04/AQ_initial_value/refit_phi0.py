import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; V5 = M / "C_censored_rma/pilot_v5"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
src = open(V5 / "build_daily_phenology.py").read(); ns = {"__file__": str(V5 / "build_daily_phenology.py")}
exec(src.split("\ncells = pd.read_csv(HERE.parent")[0], ns); cal, daily_curve, days = ns["cal"], ns["daily_curve"], ns["days"]
cells = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", dtype={"commodity_code": str}); liab = cells.groupby("commodity_code").liability.sum()
MAP = {"vegetable": {"0086": "Tomatoes", "0083": "Peppers", "0044": "SweetCorn", "0084": "Potatoes", "0072": "Cabbage", "0105": "SnapBeans", "0132": "Cucurbits"}, "peanut": {"0075": "Peanuts"}, "cotton": {"0021": "Cotton"},
       "grain_oilseed": {"0041": "FieldCorn", "0081": "Soybeans", "0011": "SmallGrains", "0016": "SmallGrains", "0051": "Sorghum", "0018": "FieldCorn"}, "tobacco": {"0229": "Tobacco_manual"}}
PHI0 = {"A": {"Tomatoes": .50, "Peppers": .65, "SweetCorn": .65, "Potatoes": 1.0, "Cabbage": 1.0, "SnapBeans": 1.0, "Cucurbits": 1.0, "Peanuts": 1.0, "Cotton": 1.0, "FieldCorn": 1.0, "Soybeans": 1.0, "SmallGrains": 1.0, "Sorghum": 1.0, "Tobacco_manual": 1.0},
        "B": {"Tomatoes": .20, "Peppers": .30, "SweetCorn": .13, "Potatoes": .30, "Cabbage": .15, "SnapBeans": .20, "Cucurbits": .30, "Peanuts": .24, "Cotton": .22, "FieldCorn": .20, "Soybeans": .20, "SmallGrains": .20, "Sorghum": .20, "Tobacco_manual": .25}}
def phi_tables(version, phi0=None):
    phi0 = phi0 or PHI0.get(version); out = {}
    for g, cm in MAP.items():
        w = np.array([liab.get(c, 0.0) for c in cm]); w = w / w.sum(); acc = 0
        for wi, k in zip(w, cm.values()):
            prog = daily_curve(cal[k]).clip(0, 1); acc = acc + wi * (prog if version == "v5" else phi0[k] + (1 - phi0[k]) * prog)
        out[g] = acc.clip(lower=0.02) if version == "v5" else acc
    for g in ("citrus", "sugarcane", "other_fruit"): out[g] = pd.Series(1.0, index=days.dayofyear)
    return pd.DataFrame(out)
p = pd.read_csv(AH / "panel_with_S.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["closest_time"] = pd.to_datetime(S_st.closest_time)
top = S_st.sort_values("w_h_p90", ascending=False).drop_duplicates(["county_code", "loss_ym"])[["county_code", "loss_ym", "closest_time"]]; top["doy"] = top.closest_time.dt.dayofyear.clip(1, 365)
p = p.merge(top[["county_code", "loss_ym", "doy"]], on=["county_code", "loss_ym"], how="left"); p["doy"] = p.doy.fillna(pd.to_datetime(p.loss_ym + "-15").dt.dayofyear).astype(int).clip(1, 365)
P = json.load(open(AH / "final_results.json"))["final_params"]; a, w0, rho = P["a_rain"], P["w0_ms"], P["rho"]
p["H"] = (np.maximum(p.w - w0, 0) / 15) ** rho * np.exp(a * p.r_t); p["g"] = p.group.map({g: i for i, g in enumerate(GROUPS)}); p["wt"] = p.liability / p.liability.mean(); p["month"] = p.loss_ym.str[5:7].astype(int); p = p.reset_index(drop=True)
def attach_phi(df, T): return np.array([T.loc[d, g] for d, g in zip(df.doy, df.group)])
def S_of(x, df, phi): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * phi ** gamma * df.H.values)
def loss(x, df, phi): return float(np.sum(df.wt.values * (df.d_w.values - S_of(x, df, phi)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, phi): return minimize(loss, np.r_[np.full(8, np.log(0.08)), np.log(0.45)], args=(df, phi), method="L-BFGS-B", options={"maxiter": 800}).x
def loyo(df, phi):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], phi[tr]), df[te], phi[te])
    return pred
def metrics(df, pred):
    st = (df.w >= 18).values; r = {"storm_spearman": round(float(spearmanr(pred[st], df.d_w[st])[0]), 3), "ratio": round(float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum()), 3)}
    bins = pd.cut(df.w, [18, 25, 33, 42, 100], right=False); r["bins"] = {str(b): round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2) for b, m in df.groupby(bins, observed=True).indices.items() for m in [np.array(m)]}
    for g in ("vegetable", "cotton", "peanut", "grain_oilseed", "citrus"):
        m = st & (df.group == g).values; r[g] = (round(float(spearmanr(pred[m], df.d_w[m])[0]), 3), round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2))
    vs = st & (df.group == "vegetable").values & df.month.isin([8, 9]).values; r["veg_Aug_Sep_storm_ratio_n"] = (round(float((pred[vs] * df.liability[vs]).sum() / max((df.d_w[vs] * df.liability[vs]).sum(), 1)), 2), int(vs.sum()))
    v17 = (df.group == "vegetable").values & (df.loss_ym == "2017-09").values; r["veg_2017-09_ratio"] = round(float((pred[v17] * df.liability[v17]).sum() / max((df.d_w[v17] * df.liability[v17]).sum(), 1)), 2)
    fc = st & df.group.isin(["cotton", "peanut", "grain_oilseed"]).values & df.month.isin([5, 6, 7]).values; r["fieldcrops_May_Jul_storm_ratio_n"] = (round(float((pred[fc] * df.liability[fc]).sum() / max((df.d_w[fc] * df.liability[fc]).sum(), 1)), 2), int(fc.sum()))
    return r
out = {}
for v in ("v5", "A", "B"):
    T = phi_tables(v); phi = attach_phi(p, T); pred = loyo(p, phi); xf = fit(p, phi)
    out[v] = {"loyo": metrics(p, pred), "gamma": round(float(np.exp(xf[8])), 3), "theta": {g: round(float(np.exp(xf[i])), 4) for i, g in enumerate(GROUPS)}, "phi_Sep1_veg_cotton_peanut_grain": [round(float(T.loc[244, g]), 3) for g in ("vegetable", "cotton", "peanut", "grain_oilseed")]}
    print(v, json.dumps(out[v]["loyo"]), "| gamma", out[v]["gamma"], "| phi Sep1", out[v]["phi_Sep1_veg_cotton_peanut_grain"], flush=True)
rng = np.random.default_rng(0); keys = list(PHI0["B"]); null = []
for i in range(60):
    perm = dict(zip(keys, rng.permutation([PHI0["B"][k] for k in keys]))); T = phi_tables("P", perm); phi = attach_phi(p, T); null.append(metrics(p, loyo(p, phi))["storm_spearman"])
out["perm_B"] = {"obs": out["B"]["loyo"]["storm_spearman"], "v5": out["v5"]["loyo"]["storm_spearman"], "null_p95": round(float(np.quantile(null, 0.95)), 3), "null_median": round(float(np.median(null)), 3), "p_obs_vs_null": float((np.array(null) >= out["B"]["loyo"]["storm_spearman"]).mean())}
print("perm B:", out["perm_B"], flush=True)
json.dump(out, open(HERE / "refit_phi0_results.json", "w"), indent=1, default=float); print("DONE")
