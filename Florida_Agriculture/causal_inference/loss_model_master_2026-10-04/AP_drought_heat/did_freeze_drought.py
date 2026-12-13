"""Design-based checks for the freeze and drought lines, mirroring AB (hurricane): (0) is there within-time cross-county variation in treatment? (1) TWFE DiD on d with county x group FE and time FE, cluster by year; (2) event study (freeze only; drought is seasonal); (3) dose-response bins; (4) model-implied ATT vs design ATT."""
import json, numpy as np, pandas as pd
from pathlib import Path
M = Path(__file__).resolve().parent.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])   # demean, fe_reg
out = {}
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
# ================= FREEZE: county x group x month, winter months, treatment = Fz_C >= 4.8 (likely tier)
w = pd.read_csv(M / "AO_freeze/panel_prism_winter.csv.gz", dtype={"county_code": str}); w["county_code"] = w.county_code.str.zfill(3)
P = json.load(open(M / "AO_freeze/fit_freeze_layer.json")); c, mu, sd = P["params"]["tcc_coef"], P["params"]["tcc_mean"], P["params"]["tcc_sd"]; w["Fz"] = w.F * np.exp(c * ((w.TCC.fillna(mu) - mu) / sd) / 2)
w["unit"] = w.county_code + "_" + w.group; w["time"] = w.loss_ym; w["cl"] = w.year.astype(str); w["T"] = (w.Fz >= 4.8).astype(float)
tm = w.groupby("time")["T"].agg(["mean", "size"]); mixed = tm[(tm["mean"] > 0) & (tm["mean"] < 1)]; out["freeze_variation"] = {"months_with_any_treated": int((tm["mean"] > 0).sum()), "months_mixed_treated_and_control": int(len(mixed)), "treated_rows": int(w["T"].sum()), "treated_rows_in_mixed_months": int(w[w.time.isin(mixed.index)]["T"].sum()), "within_month_share_of_T_variance": round(float(1 - w.groupby("time")["T"].transform("mean").var() / w["T"].var()), 3)}
print("freeze variation:", out["freeze_variation"])
out["freeze_ATT"] = fe_reg(w, "d_f", ["T"], True); print("freeze ATT d_f (Fz>=4.8):", f(out["freeze_ATT"])["T"], "clusters", out["freeze_ATT"]["clusters"])
w = w.sort_values(["unit", "loss_ym"]).reset_index(drop=True); w["t_idx"] = pd.to_datetime(w.loss_ym).dt.year * 12 + pd.to_datetime(w.loss_ym).dt.month
for k in range(-2, 3): w[f"L{k}"] = 0.0
for unit, g in w.groupby("unit"):
    tr = g.t_idx[g["T"] == 1].values
    if len(tr): 
        for k in range(-2, 3): w.loc[g.index, f"L{k}"] = np.isin(g.t_idx.values, tr + k).astype(float)
out["freeze_event_study"] = fe_reg(w, "d_f", [f"L{k}" for k in range(-2, 3)], True); print("freeze event study:", {k: v.split(" ")[0] for k, v in f(out["freeze_event_study"]).items()})
bins = [-0.001, 0.0001, 1.3, 3.0, 4.8, 6.2, 9.0, 100]; dd = pd.get_dummies(pd.cut(w.Fz, bins, labels=["z0", "b0_1.3", "b1.3_3", "b3_4.8", "b4.8_6.2", "b6.2_9", "b9p"]), dtype=float).drop(columns="z0"); w2 = pd.concat([w, dd], axis=1)
out["freeze_dose"] = fe_reg(w2, "d_f", list(dd.columns), True); print("freeze dose bins:", {k: v.split(" ")[0] for k, v in f(out["freeze_dose"]).items()})
# model-implied ATT: S_g from v6 params on the same rows
th = P["params"]["theta"]; gamma = P["params"]["gamma"]; w["S_model"] = [1 - np.exp(-th[g] * phi ** gamma * fz ** 2) for g, phi, fz in zip(w.group, w.phi, w.Fz)]; out["freeze_model_ATT"] = fe_reg(w, "S_model", ["T"], True); print("freeze model-implied ATT:", f(out["freeze_model_ATT"])["T"])
# ================= DROUGHT: county x group x season (year), treatment = Dz_season >= 1.68 (likely tier); time FE = year; cluster by year
s = pd.read_csv(M / "AP_drought_heat/panel_season_spei120.csv.gz", dtype={"county_code": str}); s["county_code"] = s.county_code.str.zfill(3)
Dz = pd.read_csv(M / "AP_drought_heat/county_season_Dz.csv", dtype={"county_code": str}); Dz["county_code"] = Dz.county_code.str.zfill(3); s = s.merge(Dz[["county_code", "year", "Dz_season", "slow"]], on=["county_code", "year"], how="left").dropna(subset=["Dz_season"])
s = s[s.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])].copy(); s["unit"] = s.county_code + "_" + s.group; s["time"] = s.year.astype(str); s["cl"] = s.year.astype(str); s["T"] = (s.Dz_season >= 1.68).astype(float)
ty = s.groupby("time")["T"].agg(["mean", "size"]); mixed = ty[(ty["mean"] > 0) & (ty["mean"] < 1)]; out["drought_variation"] = {"seasons_with_any_treated": int((ty["mean"] > 0).sum()), "seasons_mixed": int(len(mixed)), "treated_rows": int(s["T"].sum()), "within_season_share_of_T_variance": round(float(1 - s.groupby("time")["T"].transform("mean").var() / s["T"].var()), 3), "n_rows": int(len(s)), "clusters": int(s.cl.nunique())}
print("drought variation:", out["drought_variation"])
out["drought_ATT"] = fe_reg(s, "d", ["T"], True); print("drought ATT d (Dz_season>=1.68, field crops):", f(out["drought_ATT"])["T"])
qb = [-0.001, 0.93, 1.27, 1.68, 2.69, 100]; dd = pd.get_dummies(pd.cut(s.Dz_season, qb, labels=["q0", "q1", "q2", "q3", "q4"]), dtype=float).drop(columns="q0"); s2 = pd.concat([s, dd], axis=1); out["drought_dose"] = fe_reg(s2, "d", list(dd.columns), True); print("drought dose bins (ref: below p25):", {k: v.split(" ")[0] for k, v in f(out["drought_dose"]).items()})
Pd = json.load(open(M / "AP_drought_heat/fit_D_season_spei120.json"))["params"]; exf = ((s.D_phimean > 0) | (s.F30 > 0)).values if "F30" in s.columns else None
if "F30" in s.columns:
    muh, sdh = Pd["H30_z_stats"]; s["S_model"] = [1 - np.exp(-Pd["theta"][g] * max(dp + Pd["flash_share_c"] * f30, 0) ** Pd["rho"] * np.exp(Pd["heat_coef"] * (h - muh) / sdh)) for g, dp, f30, h in zip(s.group, s.D_phimean, s.F30, s.H30)]; out["drought_model_ATT"] = fe_reg(s, "S_model", ["T"], True); print("drought model-implied ATT:", f(out["drought_model_ATT"])["T"])
json.dump(out, open(M / "AP_drought_heat/did_freeze_drought.json", "w"), indent=1, default=float); print("DONE")
