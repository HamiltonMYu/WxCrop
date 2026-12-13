"""v2 (declared deviation from policy): the dose shape R(w) is fitted, R(w) = ((w - w0)_+ / 15)^rho, because v1's fixed linear-from-18 shape mis-calibrated the 18-25 (0.61) and 25-33 (1.43) bins for every variant.
Adds variant 'wetness_measured_only': h~ = well anomaly where measured, 0 (multiplier 1) elsewhere."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_new_S.py").read(); exec(src.split("# ---------- model")[0])   # rebuild panel p
p["h_meas_only_t"] = np.where(p.h_source == "well", p.h_t, 0.0)
def unpack(params): return np.exp(params[:8]), np.exp(params[8]), params[9], params[10], 10 + 15 * (1 / (1 + np.exp(-params[11]))), np.exp(params[12])  # w0 in (10,25), rho>0
def eta(params, df, hcol):
    th, gamma, a, b, w0, rho = unpack(params); R = (np.maximum(df.w.values - w0, 0) / 15) ** rho
    return th[df.g.values] * df.phi.values ** gamma * R * np.exp(a * df.r_t.values + b * df[hcol].values)
def S_of(params, df, hcol): return 1 - np.exp(-eta(params, df, hcol))
def loss(params, df, hcol, fix_ab):
    q = params.copy()
    if fix_ab: q[9] = q[10] = 0
    return float(np.sum(df.wt.values * (df.d_w.values - S_of(q, df, hcol)) ** 2)) + 1e-3 * np.sum(params[:8] ** 2)
X0 = np.r_[np.full(8, np.log(0.2)), np.log(0.3), 0.0, 0.0, 0.0, 0.0]
def fit(df, hcol, fix_ab=False, x0=None):
    r = minimize(loss, X0 if x0 is None else x0, args=(df, hcol, fix_ab), method="L-BFGS-B", options={"maxiter": 800}); q = r.x.copy()
    if fix_ab: q[9] = q[10] = 0
    return q
def metrics(df, pred):
    st = df.w >= 18; sp = spearmanr(pred[st], df.d_w[st])[0]; ratio = float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum())
    cm = df.assign(pred=pred).groupby(["county_code", "loss_ym"]).apply(lambda g: pd.Series({"obs": (g.d_w * g.liability).sum(), "pred": (g.pred * g.liability).sum()})).reset_index()
    top = cm.sort_values("obs", ascending=False).head(20); within2 = float(((top.pred / top.obs).between(0.5, 2)).mean())
    bins = pd.cut(df.w, [18, 25, 33, 42, 100], right=False); cal = {str(b): round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2) for b, m in df.groupby(bins, observed=True).indices.items() for m in [np.array(m)]}
    return {"storm_spearman": round(float(sp), 3), "storm_pooled_ratio": round(ratio, 3), "top20_within_2x": round(within2, 2), "dose_bin_ratio": cal}
def loyo(df, hcol, fix_ab=False):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = df.year != yr, df.year == yr; q = fit(df[tr], hcol, fix_ab); pred[te.values] = S_of(q, df[te], hcol)
    return pred
out = {}; preds = {}
for name, (hcol, fix) in {"new_S_v2": ("h_t", False), "wind_only_v2": ("h_t", True), "wetness_measured_only_v2": ("h_meas_only_t", False)}.items():
    preds[name] = loyo(p, hcol, fix); out[name] = metrics(p, preds[name]); print(name, out[name])
for name, hcol in (("new_S_v2", "h_t"), ("wetness_measured_only_v2", "h_meas_only_t")):
    q = fit(p, hcol); th, gamma, a, b, w0, rho = unpack(q)
    out[name + "_params"] = {"theta": {g: round(float(th[i]), 4) for i, g in enumerate(GROUPS)}, "gamma": round(float(gamma), 3), "a_rain": round(float(a), 3), "b_wetness": round(float(b), 3), "w0": round(float(w0), 2), "rho": round(float(rho), 3)}
    print(name, "params", out[name + "_params"])
    rng = np.random.default_rng(1); na, nb = [], []
    for i in range(100):
        pa = p.copy(); pa["r_t"] = pa.groupby("county_code").r_t.transform(lambda x: rng.permutation(x.values)); na.append(unpack(fit(pa, hcol, x0=q))[2])
        pb = p.copy(); pb[hcol] = pb.groupby("county_code")[hcol].transform(lambda x: rng.permutation(x.values)); nb.append(unpack(fit(pb, hcol, x0=q))[3])
    out[name + "_perm"] = {"a_obs": round(float(a), 3), "a_null_p95": round(float(np.quantile(na, 0.95)), 3), "a_p": float((np.array(na) >= a).mean()), "b_obs": round(float(b), 3), "b_null_p95": round(float(np.quantile(nb, 0.95)), 3), "b_p": float((np.array(nb) >= b).mean())}
    print(name, "perm", out[name + "_perm"])
# per-group calibration of new_S_v2 in storm months
st = p.w >= 18; pr = preds["new_S_v2"]
out["new_S_v2_group_ratio_storm"] = {g: round(float((pr[st & (p.group == g)] * p.liability[st & (p.group == g)]).sum() / max((p.d_w[st & (p.group == g)] * p.liability[st & (p.group == g)]).sum(), 1)), 2) for g in GROUPS}
print("group ratios:", out["new_S_v2_group_ratio_storm"])
pd.read_csv(HERE / "panel_with_S.csv.gz", dtype={"county_code": str}).assign(S_new_v2_loyo=preds["new_S_v2"], S_wind_only_v2_loyo=preds["wind_only_v2"], S_meas_only_v2_loyo=preds["wetness_measured_only_v2"]).to_csv(HERE / "panel_with_S.csv.gz", index=False)
json.dump(out, open(HERE / "fit_results_v2.json", "w"), indent=1, default=float); print("DONE")
