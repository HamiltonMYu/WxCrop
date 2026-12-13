import json, sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
sys.path.insert(0, str(M / "C_censored_rma/pilot"))
src = open(M / "C_censored_rma/pilot/fit_censored_damage_model.py").read()
ns = {"__name__": "x", "__file__": str(M / "C_censored_rma/pilot/fit_censored_damage_model.py")}
exec(src.split("# ----------------------------------------------------------------------------- model")[0], ns)
invert_lc, LEVELS = ns["invert_lc"], ns["LEVELS"]
LC_COLS = [f"L_cov_{l:.2f}" for l in LEVELS]
WEATHER = {"Hurricane/Tropical Depression", "Hurricane", "Tropical Depression", "Tropical Storm",
           "Excess Moisture/Precipitation/Rain", "Wind/Excess Wind", "Flood"}
HUR = {"Hurricane/Tropical Depression", "Hurricane", "Tropical Depression", "Tropical Storm"}

# ---------- unit-level panel
u = pd.read_csv(M / "I_regional_expansion/regional_predictions.csv.gz")
ind = pd.read_csv(M / "I_regional_expansion/regional_indemnity_by_cause_month.csv.gz")
key = ["geoid", "commodity_code", "plan_code", "loss_ym"]
iw = ind[ind.cause.isin(WEATHER)].groupby(key).indemnity_usd.sum().rename("I_w").reset_index()
u = u.merge(iw, on=key, how="left"); u["I_w"] = u.I_w.fillna(0.0)
u["LC_w"] = np.clip(u.I_w / u.liability, 0, 1); u["LC_h"] = np.clip(u.I_h / u.liability, 0, 1)
W = u[LC_COLS].values; W = W / np.where(W.sum(1, keepdims=True) > 0, W.sum(1, keepdims=True), 1)
u["d_w"] = invert_lc(W, u.LC_w.values); u["d_h"] = invert_lc(W, u.LC_h.values)
# Florida U1 predictions (union-cause model) for FL model comparison
fl = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "commodity_code", "plan_code", "loss_ym", "lc_U1_final"])
fl["geoid"] = "12" + fl.county_code.astype(int).astype(str).str.zfill(3)
u["geoid"] = u.geoid.astype(str).str.zfill(5)
u = u.merge(fl.drop(columns="county_code"), on=key, how="left")

# ---------- aggregate to county x group x month
def wavg(g, c): return np.average(g[c], weights=g.liability) if g.liability.sum() > 0 else np.nan
agg = u.groupby(["geoid", "group", "state", "loss_ym", "year"]).apply(
    lambda g: pd.Series({"liability": g.liability.sum(), "w": g.w_h_p90.iloc[0],
                         **{c: wavg(g, c) for c in ("d_w", "d_h", "LC_w", "LC_h", "lc_regional", "lc_U1_final")}})).reset_index()
agg["unit"] = agg.geoid + "_" + agg.group; agg["time"] = agg.state + "_" + agg.loss_ym; agg["cl"] = agg.state + "_" + agg.year.astype(str)
agg["T"] = (agg.w >= 25).astype(float)
bins = [-0.001, 0, 10, 18, 25, 33, 42, 1e9]; agg["dose_bin"] = pd.cut(agg.w, bins, labels=["0", "0-10", "10-18", "18-25", "25-33", "33-42", "42+"])
# event-study leads/lags relative to treated months within unit
agg = agg.sort_values(["unit", "loss_ym"]).reset_index(drop=True)
agg["t_idx"] = (pd.to_datetime(agg.loss_ym).dt.year * 12 + pd.to_datetime(agg.loss_ym).dt.month)
for k in range(-3, 4):
    agg[f"L{k}"] = 0.0
for unit, g in agg.groupby("unit"):
    tr = g.t_idx[g["T"] == 1].values
    if len(tr) == 0: continue
    ti = g.t_idx.values
    for k in range(-3, 4):
        agg.loc[g.index, f"L{k}"] = np.isin(ti, tr + k).astype(float)
agg.to_csv(HERE / "panel_county_group_month.csv.gz", index=False)
print("panel rows", len(agg), "units", agg.unit.nunique(), "treated county-months", int(agg["T"].sum()), "clusters", agg.cl.nunique())

# ---------- two-way FE + cluster SE
def demean(df, cols, w, iters=50):
    X = df[cols].values.astype(float).copy(); u_ = df.unit.values; t_ = df.time.values
    for _ in range(iters):
        X0 = X.copy()
        for grp in (u_, t_):
            s = pd.DataFrame(X * w[:, None]).groupby(grp).transform("sum").values
            n = pd.Series(w).groupby(grp).transform("sum").values[:, None]
            X = X - s / n
        if np.abs(X - X0).max() < 1e-10: break
    return X
def fe_reg(df, y, xs, weighted):
    d = df.dropna(subset=[y] + xs).copy(); w = d.liability.values if weighted else np.ones(len(d)); w = w / w.mean()
    Z = demean(d, [y] + xs, w); Y, X = Z[:, 0], Z[:, 1:]
    sw = np.sqrt(w); Xw, Yw = X * sw[:, None], Y * sw
    XtX_inv = np.linalg.pinv(Xw.T @ Xw); beta = XtX_inv @ Xw.T @ Yw; e = Yw - Xw @ beta
    cl = d.cl.values; meat = np.zeros((X.shape[1], X.shape[1]))
    for c in np.unique(cl):
        m = cl == c; s = Xw[m].T @ e[m]; meat += np.outer(s, s)
    G = len(np.unique(cl)); V = XtX_inv @ meat @ XtX_inv * G / (G - 1); se = np.sqrt(np.diag(V))
    return {x: {"beta": float(b), "se": float(s_), "ci": [float(b - 1.96 * s_), float(b + 1.96 * s_)]} for x, b, s_ in zip(xs, beta, se)} | {"n": int(len(d)), "clusters": int(G)}

SAMPLES = {"9_states": None, "5_states": ["FL", "GA", "NC", "SC", "AL"], "FL": ["FL"]}
res = {}
for name, states in SAMPLES.items():
    df = agg if states is None else agg[agg.state.isin(states)]
    r = {}
    for y in ("d_w", "d_h", "LC_w", "LC_h"):
        for wt in (False, True):
            r[f"ATT_{y}_{'wt' if wt else 'unwt'}"] = fe_reg(df, y, ["T"], wt)
    # event study (weighted, d_w)
    r["event_study_d_w_wt"] = fe_reg(df, "d_w", [f"L{k}" for k in range(-3, 4)], True)
    r["event_study_d_h_wt"] = fe_reg(df, "d_h", [f"L{k}" for k in range(-3, 4)], True)
    # dose response (weighted, d_w and d_h), reference bin = 0
    dd = pd.get_dummies(df.dose_bin, prefix="dose").astype(float); dd = dd.drop(columns="dose_0"); df2 = pd.concat([df, dd], axis=1)
    r["dose_d_w_wt"] = fe_reg(df2, "d_w", list(dd.columns), True); r["dose_d_h_wt"] = fe_reg(df2, "d_h", list(dd.columns), True)
    # by crop group ATT (weighted d_w)
    gd = pd.get_dummies(df.group, prefix="T").astype(float).mul(df["T"], axis=0); df3 = pd.concat([df, gd], axis=1)
    r["ATT_by_group_d_w_wt"] = fe_reg(df3, "d_w", list(gd.columns), True)
    # model-implied ATT on same panel: LC outcomes
    if name == "FL": r["model_ATT_lc_U1_final_wt"] = fe_reg(df, "lc_U1_final", ["T"], True)
    r["model_ATT_lc_regional_hurricane_only_wt"] = fe_reg(df, "lc_regional", ["T"], True)
    res[name] = r; print(name, "ATT d_w wt", r["ATT_d_w_wt"]["T"], "| LC_h design", r["ATT_LC_h_wt"]["T"]["beta"], "model", r["model_ATT_lc_regional_hurricane_only_wt"]["T"]["beta"])
json.dump(res, open(HERE / "did_results.json", "w"), indent=1)
print("DONE")
