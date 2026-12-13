"""Rerun of the dry-heat design checks of did_freeze_drought.py on the current line (review item 15/34, 2026-11-12).
The line is the second tier boundary, the 75th percentile of Dz_season over insured field-crop county-seasons: 1.68 at the 2026-10-19 run, 1.775 after the AU refit (fit_D_season_spei120.json gate_season.tiers_Dz_season). Dose bins are the current p25/p50/p75/p90. Writes did_drought_p75_2026-11-12.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
M = Path(__file__).resolve().parent.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])   # demean, fe_reg
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
G = json.load(open(M / "AP_drought_heat/fit_D_season_spei120.json")); tiers = G["gate_season"]["tiers_Dz_season"]; line = tiers["likely"]
qt = G["gate_season"]["quantile_table"]; edges = [float(b["bin"].split(",")[1].rstrip("]")) for b in qt[:-1]]   # p25, p50, p75, p90
assert abs(edges[2] - line) < 1e-2, (edges, line); edges = [edges[0], tiers["elevated"], tiers["likely"], tiers["severe"]]   # table edges are rounded
out = {"line": line, "tiers": tiers, "bin_edges_p25_p50_p75_p90": edges}
s = pd.read_csv(M / "AP_drought_heat/panel_season_spei120.csv.gz", dtype={"county_code": str}); s["county_code"] = s.county_code.str.zfill(3)
Dz = pd.read_csv(M / "AP_drought_heat/county_season_Dz.csv", dtype={"county_code": str}); Dz["county_code"] = Dz.county_code.str.zfill(3); s = s.merge(Dz[["county_code", "year", "Dz_season", "slow"]], on=["county_code", "year"], how="left").dropna(subset=["Dz_season"])
s = s[s.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])].copy(); s["unit"] = s.county_code + "_" + s.group; s["time"] = s.year.astype(str); s["cl"] = s.year.astype(str); s["T"] = (s.Dz_season >= line).astype(float)
ty = s.groupby("time")["T"].agg(["mean", "size"]); mixed = ty[(ty["mean"] > 0) & (ty["mean"] < 1)]
out["variation"] = {"seasons_with_any_treated": int((ty["mean"] > 0).sum()), "seasons_mixed": int(len(mixed)), "treated_rows": int(s["T"].sum()), "n_rows": int(len(s)), "clusters": int(s.cl.nunique())}; print(out["variation"])
out["ATT"] = fe_reg(s, "d", ["T"], True); print("check 1, ATT d (Dz_season >= %.3f):" % line, f(out["ATT"])["T"])
qb = [-0.001] + edges + [100]; dd = pd.get_dummies(pd.cut(s.Dz_season, qb, labels=["q0", "q1", "q2", "q3", "q4"]), dtype=float).drop(columns="q0"); s2 = pd.concat([s, dd], axis=1)
out["dose"] = fe_reg(s2, "d", list(dd.columns), True); print("check 3, bins (ref below p25):", {k: v for k, v in f(out["dose"]).items()})
# check 4: model-implied ATT on the same rows, with the season panel built as finalize_v3.py builds it (F30, H30 from test_flash.py)
Pd = G["params"]; _ns = {"__file__": str(M / "AP_drought_heat/test_flash.py")}; exec(open(M / "AP_drought_heat/test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0], _ns); w = _ns["w"]
w = w.merge(Dz[["county_code", "year", "Dz_season"]], on=["county_code", "year"], how="left").dropna(subset=["Dz_season"]); w = w[w.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])].copy()
w["unit"] = w.county_code + "_" + w.group; w["time"] = w.year.astype(str); w["cl"] = w.year.astype(str); w["T"] = (w.Dz_season >= line).astype(float); assert len(w) == len(s), (len(w), len(s))
muh, sdh = Pd["H30_z_stats"]; w["S_model"] = 1 - np.exp(-w.group.map(Pd["theta"]).values * np.maximum(w.D_phimean.values + Pd["flash_share_c"] * w.F30.values, 0) ** Pd["rho"] * np.exp(Pd["heat_coef"] * (w.H30.values - muh) / sdh))
out["model_ATT"] = fe_reg(w, "S_model", ["T"], True); print("check 4, model-implied ATT:", f(out["model_ATT"])["T"])
# the same at the old line, for the record
s["T"] = (s.Dz_season >= 1.68).astype(float); out["ATT_old_line_1.68"] = fe_reg(s, "d", ["T"], True); print("old line 1.68:", f(out["ATT_old_line_1.68"])["T"])
json.dump(out, open(M / "AP_drought_heat/did_drought_p75_2026-11-12.json", "w"), indent=1, default=float); print("DONE")
