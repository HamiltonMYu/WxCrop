import json, numpy as np, pandas as pd
from pathlib import Path
M = Path(__file__).resolve().parent.parent; AB = M / "AB_did_causal"; HERE = M / "AP_drought_heat"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
exec(open(HERE / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0])   # w with D_phimean, F30, H30 (season panel, all groups)
P = json.load(open(HERE / "fit_D_season_spei120.json"))["params"]; muh, sdh = P["H30_z_stats"]
Dz = pd.read_csv(HERE / "county_season_Dz.csv", dtype={"county_code": str}); Dz["county_code"] = Dz.county_code.str.zfill(3); w = w.merge(Dz[["county_code", "year", "Dz_season"]], on=["county_code", "year"], how="left").dropna(subset=["Dz_season"])
s = w[w.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])].copy(); s["unit"] = s.county_code + "_" + s.group; s["time"] = s.year.astype(str); s["cl"] = s.year.astype(str); s["T"] = (s.Dz_season >= 1.68).astype(float)
s["S_model"] = [1 - np.exp(-P["theta"][g] * max(dp + P["flash_share_c"] * f30, 0) ** P["rho"] * np.exp(P["heat_coef"] * (h - muh) / sdh)) for g, dp, f30, h in zip(s.group, s.D_phimean, s.F30, s.H30)]
f = lambda r: f"{r['T']['beta']:+.4f} [{r['T']['ci'][0]:+.4f},{r['T']['ci'][1]:+.4f}]"
rd, rm = fe_reg(s, "d", ["T"], True), fe_reg(s, "S_model", ["T"], True); print("rows", rd["n"], "| design ATT on d:", f(rd), "| model-implied ATT:", f(rm))
o = json.load(open(HERE / "did_freeze_drought.json")); o["drought_model_ATT"] = rm; o["drought_ATT_same_rows"] = rd; json.dump(o, open(HERE / "did_freeze_drought.json", "w"), indent=1, default=float); print("DONE")
