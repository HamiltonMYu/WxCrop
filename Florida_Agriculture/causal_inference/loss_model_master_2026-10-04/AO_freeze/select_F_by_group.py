"""Per-crop-group diagnosis: claim probability by freeze bin within citrus / vegetables / other_fruit (winter months), and LOYO with group-specific thresholds (citrus -2C degree-hours vs 0C; vegetables 0C)."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
n = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}); n["date"] = pd.to_datetime(n.date); n = n[n.date <= "2024-12-31"]; n["loss_ym"] = n.date.dt.strftime("%Y-%m")
n["dep0"] = np.maximum(0 - n.tmin_cold, 0); n["dep2"] = np.maximum(-2 - n.tmin_cold, 0)
clim = n[n.date.dt.month.isin([11, 12, 1, 2, 3])].groupby("county_code").tmin_cold.agg(p02=lambda x: x.quantile(0.02), p10=lambda x: x.quantile(0.10), sd="std").reset_index()
n = n.merge(clim, on="county_code", how="left"); n["anom02"] = np.maximum(n.p02 - n.tmin_cold, 0); n["anom10"] = np.maximum(n.p10 - n.tmin_cold, 0)
mon = n.groupby(["county_code", "loss_ym"]).agg(degh0=("degh0_cold", "max"), degh2=("degh2_cold", "max"), dep0=("dep0", "max"), dep2=("dep2", "max"), anom02=("anom02", "max"), anom10=("anom10", "max"), tmin=("tmin_cold", "min"), nights0=("dep0", lambda x: int((x > 0).sum()))).reset_index()
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left").fillna({"degh0": 0, "degh2": 0, "dep0": 0, "dep2": 0, "anom02": 0, "anom10": 0, "nights0": 0, "tmin": 15})
w = cg[cg.month.isin([11, 12, 1, 2, 3])].copy(); w["big"] = w.I_freeze > 1e5
print("winter rows", len(w), "positive", int(w.pos.sum()))
out = {}
for g in ("citrus", "vegetable", "other_fruit"):
    s = w[w.group == g]; bins = [-20, -6, -4, -2, 0, 2, 99]; s = s.assign(tbin=pd.cut(s.tmin, bins))
    cal = s.groupby("tbin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_big=("big", "mean"), mean_d=("d_f", "mean"), usd_M=("I_freeze", lambda x: x.sum() / 1e6)).round(3)
    out[f"{g}_claim_by_tmin"] = cal.reset_index().assign(tbin=lambda d: d.tbin.astype(str)).to_dict("records"); print(f"\n{g}: claim prob by county-month coldest-cell Tmin\n", cal.to_string())
# group-specific thresholds in the crop layer, LOYO on winter rows, all groups jointly
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True)
SPEC = {"all_0C_degh": {g: "degh0" for g in GROUPS}, "all_m2C_degh": {g: "degh2" for g in GROUPS}, "citrus_m2_others_0": {g: ("degh2" if g in ("citrus", "other_fruit") else "degh0") for g in GROUPS}, "depth_citrus_m2_others_0": {g: ("dep2" if g in ("citrus", "other_fruit") else "dep0") for g in GROUPS}, "anomaly_p02_all": {g: "anom02" for g in GROUPS}, "anomaly_p10_all": {g: "anom10" for g in GROUPS}}
def Fcol(df, spec): return np.array([df[spec[g]].values[i] for i, g in enumerate(df.group.values)])
def S_of(x, df, F): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * F)
def loss(x, df, F): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, F)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
for name, spec in SPEC.items():
    F = Fcol(w, spec); pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; x = minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(0.5)], args=(w[tr], F[tr]), method="L-BFGS-B").x; pred[te] = S_of(x, w[te], F[te])
    exp_ = F > 0; res = {"n_exposed": int(exp_.sum()), "spearman_exposed": round(float(spearmanr(pred[exp_], w.d_f[exp_])[0]), 3), "ratio_exposed": round(float((pred[exp_] * w.liability[exp_]).sum() / (w.d_f[exp_] * w.liability[exp_]).sum()), 3)}
    for g in ("citrus", "vegetable"):
        m = exp_ & (w.group == g).values; res[f"{g}_spearman"] = round(float(spearmanr(pred[m], w.d_f[m])[0]), 3); res[f"{g}_ratio"] = round(float((pred[m] * w.liability[m]).sum() / max((w.d_f[m] * w.liability[m]).sum(), 1)), 3)
    out[name] = res; print(name, res)
json.dump(out, open(HERE / "select_F_by_group.json", "w"), indent=1, default=float); print("DONE")
