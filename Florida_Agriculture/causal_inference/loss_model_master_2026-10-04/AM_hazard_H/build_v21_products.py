"""Adopt H4b: H = ((w - w0)+ / 15)^2 * exp(a r~), w0, a, gamma, theta_g refit (full sample). Rebuild daily H and S (v2.1) products; keep v2 files as *_v2_superseded."""
import json, shutil, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"
src = open(AH / "fit_new_S.py").read(); exec(src.split("# ---------- model")[0])
def unpack(x): return np.exp(x[:8]), np.exp(x[8]), x[9], 25 / (1 + np.exp(-x[10]))
def S_of(x, df):
    th, gamma, a, w0 = unpack(x); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * (np.maximum(df.w.values - w0, 0) / 15) ** 2 * np.exp(a * df.r_t.values))
def loss(x, df): return float(np.sum(df.wt.values * (df.d_w.values - S_of(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
x = minimize(loss, np.r_[np.full(8, np.log(0.15)), np.log(0.43), 0.22, 0.0], args=(p,), method="L-BFGS-B", options={"maxiter": 800}).x
th, gamma, a, w0 = unpack(x); params = {"theta": {g: round(float(th[i]), 4) for i, g in enumerate(GROUPS)}, "gamma": round(float(gamma), 3), "a_rain": round(float(a), 3), "w0_ms": round(float(w0), 2), "rho": 2.0, "r_standardization": {"mean_log1p_rmax": float(np.log1p(p.r).mean()), "sd_log1p_rmax": float(np.log1p(p.r).std())}, "form": "S_g = 1-exp(-theta_g phi_g^gamma H), H = ((w-w0)+/15)^2 exp(a r~)  [v2.1, pressure law]"}
print("v2.1 params", params)
zo = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zo["dates"]); cs = list(zo["counties"]); w_day = zo["w_day"].astype(float); r_t = zo["r_t"].astype(float)
H = (np.maximum(w_day - w0, 0) / 15) ** 2 * np.exp(a * r_t)
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dn.dayofyear.values.clip(1, 365)
S = np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * H) for i, g in enumerate(GROUPS)], axis=-1)
for f in ("daily_S_storm_2004_2024.npz", "daily_H_hazard_2004_2024.npz", "final_results.json"):
    if (AH / f).exists() and not (AH / f.replace(".", "_v2_superseded.", 1)).exists(): shutil.copy(AH / f, AH / f.replace(".", "_v2_superseded.", 1))
np.savez_compressed(AH / "daily_S_storm_2004_2024.npz", dates=zo["dates"], counties=zo["counties"], groups=np.array(GROUPS), S=S.astype("float32"), w_day=w_day.astype("float32"), r_t=r_t.astype("float32"), wind_rule=str(zo["wind_rule"]), version="v2.1 pressure-law core")
np.savez_compressed(AH / "daily_H_hazard_2004_2024.npz", dates=zo["dates"], counties=zo["counties"], H=H.astype("float32"), formula=f"H = ((w-{w0:.2f})+/15)^2 * exp({a:.3f} r~); weather-only hazard core of S_storm v2.1")
fr = json.load(open(AH / "final_results.json")); fr.setdefault("final_params_v2", fr.get("final_params")); fr["final_params_v21_pre_AU"] = fr.get("final_params"); fr["final_params"] = params; json.dump(fr, open(AH / "final_results.json", "w"), indent=1, default=float)
# H calibration table (claims) for the agent thresholds
Hm = pd.DataFrame(H, index=dn, columns=cs).resample("MS").max(); Hm.index = Hm.index.strftime("%Y-%m"); hm = Hm.stack().rename("H").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
u = pd.read_csv(M / "Y_tail_fix/predictions.csv.gz", dtype={"county_code": str}); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u["obs"] = u.LC * u.liability
cm = u.groupby(["county_code", "loss_ym"]).agg(obs=("obs", "sum"), d=("d_obs", lambda s: np.average(s, weights=u.loc[s.index, "liability"])), w=("w_h_p90", "first")).reset_index().merge(hm, on=["county_code", "loss_ym"])
bins = [0, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 100]; cm["bin"] = pd.cut(cm.H, bins, right=False)
tab = cm.groupby("bin", observed=True).agg(n=("obs", "size"), p_claim=("obs", lambda s: (s > 0).mean()), p_claim_gt100k=("obs", lambda s: (s > 1e5).mean()), mean_d=("d", "mean"), mean_wind=("w", "mean")).round(3); print(tab.to_string())
tab.reset_index().assign(bin=lambda d: d.bin.astype(str)).to_csv(HERE / "H_calibration_table_v21.csv", index=False); print("saved")
