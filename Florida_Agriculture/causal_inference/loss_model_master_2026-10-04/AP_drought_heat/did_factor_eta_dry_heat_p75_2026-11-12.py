"""Fourth question, design test on eta for the freeze and dry-heat lines (post hoc, 2026-11-05), mirroring
AB_did_causal/run_interaction_wind_control.py for hurricanes:
  d = a_cg + l_t + b T + g z_m + th T z_m + de z_x + k T z_x + e,  weighted by liability, clustered by year,
with T the second-tier line used in did_freeze_drought.py, z_m the standardised main input, z_x a standardised factor.
Permutation null for eta: 200 shuffles of z_x within county (weather factor) or across counties (site factor), refit each time.
Freeze: winter panel, T = 1[Fz >= 4.8], z_m = z(F), factors TCC (cloud, expected -), W10N (expected -), WARM14 (expected +), SOIL (expected -).
Dry heat: season panel of field crops, T = 1[Dz_season >= 1.68], z_m = z(slow), factors heat (+), vpd (+), flash (+), irr (site, -).
Dry-heat part only, rerun on the current line (p75 of Dz_season = 1.775 after the AU refit; review item 15/34, 2026-11-12). Writes did_factor_eta_dry_heat_p75_2026-11-12.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
M = Path(__file__).resolve().parent.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])   # demean, fe_reg
z = lambda x: (x - x.mean()) / x.std()
def eta_test(df, y, mod, expected, static, seed, n=200):
    d = df.copy(); d["zx"] = d[mod]; d["Tzm"] = d["T"] * d.zm; d["Tzx"] = d["T"] * d.zx
    xs = ["T", "zm", "Tzm", "zx", "Tzx"]; r = fe_reg(d, y, xs, True); obs = r["Tzx"]["beta"]
    rng = np.random.default_rng(seed); null = []
    for _ in range(n):
        a = d.copy()
        if static:
            cm = a.drop_duplicates("county_code").set_index("county_code").zx; a["zx"] = a.county_code.map(pd.Series(rng.permutation(cm.values), index=cm.index))
        else:
            a["zx"] = a.groupby("county_code").zx.transform(lambda s: rng.permutation(s.values))
        a["Tzx"] = a["T"] * a.zx; null.append(fe_reg(a, y, xs, True)["Tzx"]["beta"])
    null = np.array(null)
    return {"coef": {x: {"beta": round(r[x]["beta"], 4), "ci": [round(c, 4) for c in r[x]["ci"]]} for x in xs}, "n": r["n"], "clusters": r["clusters"],
            "eta": round(obs, 4), "expected_sign": expected, "sign_ok": bool((obs > 0) == (expected == "+")), "ci_excludes_zero": bool(r["Tzx"]["ci"][0] > 0 or r["Tzx"]["ci"][1] < 0),
            "perm_p95_abs": round(float(np.quantile(np.abs(null), 0.95)), 4), "p_two_sided": round(float((np.abs(null) >= abs(obs)).mean()), 3), "permutation": "across counties" if static else "within county"}
out = {}
# ---- dry heat
s = pd.read_csv(M / "AP_drought_heat/panel_season_spei120.csv.gz", dtype={"county_code": str}); s["county_code"] = s.county_code.str.zfill(3)
Dz = pd.read_csv(M / "AP_drought_heat/county_season_Dz.csv", dtype={"county_code": str}); Dz["county_code"] = Dz.county_code.str.zfill(3)
s = s.merge(Dz[["county_code", "year", "Dz_season", "slow", "flash", "heat"]].rename(columns={"heat": "heat_season"}), on=["county_code", "year"], how="left").dropna(subset=["Dz_season"])
s = s[s.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])].copy(); s["unit"] = s.county_code + "_" + s.group; s["time"] = s.year.astype(str); s["cl"] = s.year.astype(str); LINE = json.load(open(M / "AP_drought_heat/fit_D_season_spei120.json"))["gate_season"]["tiers_Dz_season"]["likely"]; s["T"] = (s.Dz_season >= LINE).astype(float); s["zm"] = z(s.slow)
for col in ("heat_season", "flash", "vpd", "z_irr"): s[col] = s[col].fillna(s[col].mean())
s["zx_heat"] = z(s.heat_season); s["zx_flash"] = z(s.flash); s["zx_vpd"] = z(s.vpd); s["zx_irr"] = z(s.z_irr)
out["dry_heat"] = {"T": f"Dz_season >= {LINE:.3f} (current p75)", "z_m": "standardised slow season deficit (SPEI-120 part of Dz_season)", "rows": int(len(s)), "treated": int(s["T"].sum()),
                   "factors": {"heat": eta_test(s, "d", "zx_heat", "+", False, 10), "flash": eta_test(s, "d", "zx_flash", "+", False, 11), "vpd": eta_test(s, "d", "zx_vpd", "+", False, 12), "irr": eta_test(s, "d", "zx_irr", "-", True, 13)}}
for m, r in out["dry_heat"]["factors"].items(): print("dry_heat", m, "eta", r["eta"], r["coef"]["Tzx"]["ci"], "sign_ok", r["sign_ok"], "p95", r["perm_p95_abs"], "p", r["p_two_sided"], flush=True)
json.dump(out, open(M / "AP_drought_heat/did_factor_eta_dry_heat_p75_2026-11-12.json", "w"), indent=1); print("DONE")
