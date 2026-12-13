import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
# ---------- panel
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "pheno_w", "r_sum"])
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u = u.drop_duplicates(["county_code", "group", "loss_ym"])
p = p.merge(u, on=["county_code", "group", "loss_ym"], how="left")
# 2026-10-19 (AU): storm-day phenology from the current pilot_v5 table (carries the establishment-cost floor); U1's pheno_w is the pre-AU value and stays as fallback.
_sd = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_stormday_weights.csv", dtype={"county_code": str}); _sd["county_code"] = _sd.county_code.str.zfill(3)
p = p.merge(_sd.rename(columns={"pheno_w_day": "pheno_w_au"}), on=["county_code", "group", "loss_ym"], how="left"); p["pheno_w"] = p.pheno_w_au.where(p.pheno_w_au.notna(), p.pheno_w)
wells = pd.read_csv(M / "AD_usgs_wells/county_month_well_anomaly.csv", dtype={"county_cd": str}).rename(columns={"county_cd": "county_code", "ym": "loss_ym"}); wells["county_code"] = wells.county_code.str.zfill(3)
px = pd.read_csv(M / "AE_bucket_proxy/county_month_bucket_proxy.csv", dtype={"county_code": str}); px["county_code"] = px.county_code.str.zfill(3)
p = p.merge(wells[["county_code", "loss_ym", "wt_z"]], on=["county_code", "loss_ym"], how="left").merge(px, on=["county_code", "loss_ym"], how="left")
p["h_meas_or_proxy"] = p.wt_z.where(p.wt_z.notna(), p.wt_proxy_z); p["h_source"] = np.where(p.wt_z.notna(), "well", "proxy")
zz = lambda x: (x - x.mean()) / x.std()
p["r_t"] = zz(np.log1p(p.r)); p["h_t"] = zz(p.h_meas_or_proxy.fillna(0)); p["h_proxy_t"] = zz(p.wt_proxy_z.fillna(0)); p["h_nwm_t"] = zz(np.log1p(p.h))
p["R"] = np.maximum(p.w - 18, 0) / 15; p["phi"] = p.pheno_w.fillna(1.0).clip(0.02, 1); p["g"] = p.group.map({g: i for i, g in enumerate(GROUPS)})
p = p.dropna(subset=["d_w"]).reset_index(drop=True); p["wt"] = p.liability / p.liability.mean()
print("panel", len(p), "storm rows (w>=18)", int((p.w >= 18).sum()), "wells share of county-months", round((p.h_source == "well").mean(), 3))
# ---------- model
def eta(params, df, hcol):
    th = np.exp(params[:8])[df.g.values]; gamma, a, b = np.exp(params[8]), params[9], params[10]
    return th * df.phi.values ** gamma * df.R.values * np.exp(a * df.r_t.values + b * df[hcol].values)
def S_of(params, df, hcol): return 1 - np.exp(-eta(params, df, hcol))
def loss(params, df, hcol, fix_ab=False):
    q = params.copy()
    if fix_ab: q[9] = q[10] = 0
    s = S_of(q, df, hcol); return float(np.sum(df.wt.values * (df.d_w.values - s) ** 2)) + 1e-3 * np.sum(params[:8] ** 2)
def fit(df, hcol, fix_ab=False, x0=None):
    x0 = np.r_[np.full(8, np.log(0.2)), np.log(0.3), 0.0, 0.0] if x0 is None else x0
    r = minimize(loss, x0, args=(df, hcol, fix_ab), method="L-BFGS-B", options={"maxiter": 500}); q = r.x.copy()
    if fix_ab: q[9] = q[10] = 0
    return q
def metrics(df, pred):
    st = df.w >= 18; sp = spearmanr(pred[st], df.d_w[st])[0]
    ratio = float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum())
    cm = df.assign(pred=pred).groupby(["county_code", "loss_ym"]).apply(lambda g: pd.Series({"obs": (g.d_w * g.liability).sum(), "pred": (g.pred * g.liability).sum()})).reset_index()
    top = cm.sort_values("obs", ascending=False).head(20); within2 = float(((top.pred / top.obs).between(0.5, 2)).mean())
    bins = pd.cut(df.w, [18, 25, 33, 42, 100], right=False); cal = {str(b): round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2) for b, m in df.groupby(bins, observed=True).indices.items() for m in [np.array(m)]}
    return {"storm_spearman": round(float(sp), 3), "storm_pooled_ratio": round(ratio, 3), "top20_within_2x": round(within2, 2), "dose_bin_ratio": cal}
# ---------- LOYO
def loyo(df, hcol, fix_ab=False):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = df.year != yr, df.year == yr; q = fit(df[tr], hcol, fix_ab); pred[te.values] = S_of(q, df[te], hcol)
    return pred
out = {}
variants = {"new_S": ("h_t", False), "wind_only": ("h_t", True), "wetness_proxy_only": ("h_proxy_t", False), "wetness_NWM_h": ("h_nwm_t", False)}
preds = {}
for name, (hcol, fix) in variants.items():
    pr = loyo(p, hcol, fix); preds[name] = pr; out[name] = metrics(p, pr); print(name, out[name])
q = fit(p, "h_t"); out["full_fit_params"] = {"theta": {g: round(float(np.exp(q[i])), 4) for i, g in enumerate(GROUPS)}, "gamma": round(float(np.exp(q[8])), 3), "a_rain": round(float(q[9]), 3), "b_wetness": round(float(q[10]), 3)}
print("full-fit params:", out["full_fit_params"])
# ---------- old equal-weight S on the same panel: monthly max of daily four-factor S
z = np.load(M / "_inputs/daily_factors.npz", allow_pickle=True); cand = json.load(open(M / "_inputs/candidate.json"))["q95"]
V = z["values"]; d = pd.to_datetime(z["dates"]); cs = list(z["counties"]); Sd = ((1 + V[..., 0] / cand["w"]) * (1 + V[..., 1] / cand["r"]) * (1 + V[..., 2] / cand["h"]) * (1 + V[..., 3] / cand["d"]) - 1) / 15
Sm = pd.DataFrame(Sd, index=d, columns=cs).resample("MS").max(); Sm.index = Sm.index.strftime("%Y-%m"); old = Sm.stack().rename("old_S").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
p2 = p.merge(old, on=["county_code", "loss_ym"], how="left"); st = p2.w >= 18
out["old_equal_weight_S"] = {"storm_spearman": round(float(spearmanr(p2.old_S[st], p2.d_w[st], nan_policy="omit")[0]), 3), "note": "old S has no crop/phenology term; ranking only"}
out["new_S_vs_old_S_all_months_spearman_with_d_w"] = {"new": round(float(spearmanr(preds["new_S"], p.d_w)[0]), 3), "old": round(float(spearmanr(p2.old_S, p2.d_w, nan_policy="omit")[0]), 3)}
print("old S storm Spearman:", out["old_equal_weight_S"], "| all-month:", out["new_S_vs_old_S_all_months_spearman_with_d_w"])
# ---------- permutation nulls for a and b (refit on shuffled column, full sample, 100 draws)
rng = np.random.default_rng(0); null_a, null_b = [], []
for i in range(100):
    pa = p.copy(); pa["r_t"] = pa.groupby("county_code").r_t.transform(lambda x: rng.permutation(x.values)); null_a.append(fit(pa, "h_t", x0=q)[9])
    pb = p.copy(); pb["h_t"] = pb.groupby("county_code").h_t.transform(lambda x: rng.permutation(x.values)); null_b.append(fit(pb, "h_t", x0=q)[10])
out["perm"] = {"a_obs": round(float(q[9]), 3), "a_null_p95": round(float(np.quantile(null_a, 0.95)), 3), "a_p": float((np.array(null_a) >= q[9]).mean()),
               "b_obs": round(float(q[10]), 3), "b_null_p95": round(float(np.quantile(null_b, 0.95)), 3), "b_p": float((np.array(null_b) >= q[10]).mean())}
print("perm:", out["perm"])
p.assign(S_new_loyo=preds["new_S"], S_wind_only_loyo=preds["wind_only"]).to_csv(HERE / "panel_with_S.csv.gz", index=False)
json.dump(out, open(HERE / "fit_results.json", "w"), indent=1, default=float); print("DONE")
