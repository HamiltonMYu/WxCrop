"""Zero-inflation / claim-probability layer on top of S v2.1: P_g = 1 - exp(-k_g * eta_g), eta_g = theta_g phi_g^gamma H_month_max. Fit k_g by Bernoulli ML on FL county x group x month (outcome: positive weather-cause indemnity), LOYO calibration check."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(AH / "final_results.json"))["final_params"]; th = np.array([P["theta"][g] for g in GROUPS]); gamma = P["gamma"]
zh = np.load(AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zh["dates"]); cs = list(zh["counties"]); H = zh["H"].astype(float)
Hm = pd.DataFrame(H, index=dn, columns=cs).resample("MS").max(); Hm.index = Hm.index.strftime("%Y-%m"); hm = Hm.stack().rename("H").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
u = pd.read_csv(M / "Y_tail_fix/predictions.csv.gz", dtype={"county_code": str}); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u["obs"] = u.LC * u.liability
p = u.groupby(["county_code", "group", "loss_ym", "year"]).agg(obs=("obs", "sum"), L=("liability", "sum")).reset_index().merge(hm, on=["county_code", "loss_ym"]); p["y"] = (p.obs > 0).astype(float)
pw = pd.read_csv(AH / "panel_with_S.csv.gz", dtype={"county_code": str})[["county_code", "group", "loss_ym", "phi"]]; pw["county_code"] = pw.county_code.str.zfill(3); p = p.merge(pw, on=["county_code", "group", "loss_ym"], how="left")
_sd = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_stormday_weights.csv", dtype={"county_code": str}); _sd["county_code"] = _sd.county_code.str.zfill(3)   # 2026-10-19 (AU): current storm-day phi
p = p.merge(_sd.rename(columns={"pheno_w_day": "phi_au"}), on=["county_code", "group", "loss_ym"], how="left"); p["phi"] = p.phi_au.where(p.phi_au.notna(), p.phi); p["phi"] = p.phi.fillna(1.0).clip(0.02, 1)
p["g"] = p.group.map({g: i for i, g in enumerate(GROUPS)}); p["eta"] = th[p.g.values] * p.phi.values ** gamma * p.H.values
def nll(x, df):
    k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values]))   # baseline claim prob per group (non-storm months) + storm-driven part
    P_ = 1 - (1 - b) * np.exp(-k * df.eta.values); P_ = np.clip(P_, 1e-6, 1 - 1e-6); return -float(np.sum(df.y.values * np.log(P_) + (1 - df.y.values) * np.log(1 - P_)))
X0 = np.r_[np.zeros(8), np.full(8, -1.6)]
def fit(df): return minimize(nll, X0, args=(df,), method="L-BFGS-B").x
def Pof(x, df):
    k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values])); return 1 - (1 - b) * np.exp(-k * df.eta.values)
pred = np.full(len(p), np.nan)
for yr in sorted(p.year.unique()):
    tr, te = p.year != yr, p.year == yr; pred[te.values] = Pof(fit(p[tr]), p[te])
xf = fit(p); k = np.exp(xf[:8]); b = 1 / (1 + np.exp(-xf[8:]))
out = {"kappa_claim": {g: round(float(k[i]), 3) for i, g in enumerate(GROUPS)}, "baseline_claim_prob": {g: round(float(b[i]), 3) for i, g in enumerate(GROUPS)}, "form": "P_g = 1 - (1 - b_g) * exp(-k_g * eta_g); eta_g = theta_g phi_g^gamma H_month_max"}
st = p.H >= 1; dec = pd.qcut(pred[st], 10, duplicates="drop"); cal = p[st].assign(pred=pred[st], dec=dec).groupby("dec", observed=True).agg(n=("y", "size"), pred=("pred", "mean"), obs=("y", "mean")).round(3)
brier = float(np.mean((pred[st] - p.y[st]) ** 2)); base = float(np.mean((p.y[st].mean() - p.y[st]) ** 2))
out["loyo_storm_months_H_ge_1"] = {"n": int(st.sum()), "brier": round(brier, 4), "brier_climatology": round(base, 4), "calibration_deciles": cal.reset_index().assign(dec=lambda d: d.dec.astype(str)).to_dict("records")}
print(out["kappa_claim"], out["baseline_claim_prob"]); print("Brier (H>=1 rows) %.4f vs climatology %.4f" % (brier, base)); print(cal.to_string())
fr = json.load(open(AH / "final_results.json")); fr["claim_layer_v21"] = out; json.dump(fr, open(AH / "final_results.json", "w"), indent=1, default=float); json.dump(out, open(HERE / "kappa_claim.json", "w"), indent=1, default=float); print("DONE")
