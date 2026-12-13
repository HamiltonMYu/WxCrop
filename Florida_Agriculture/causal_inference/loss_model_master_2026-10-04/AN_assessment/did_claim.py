"""Post-hoc (2026-11-11): design-based test of the claim layer P_g. Equation (did) of the manuscript with the
outcome replaced by pos = 1[any weather-cause payout in the county x group x month] (the label P_g is fitted to),
treatment T_H = 1[H >= 2], county x group and month fixed effects, clustered by year, liability weights, as in
AW_did_H/run_did_H.py. Checks: (1) pooled effect with interval, (2) leads/lags k = -3..+3, (3) H tiers,
(4) model-implied effect: the same regression with the fitted P_g (kappa_claim.json, full sample) as outcome,
pooled and by group, against the design intervals. Writes did_claim.json."""
import json, numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent; AW = HERE.parent / "AW_did_H"
src = open(AW / "run_did_H.py").read().split("out = {")[0]
o = {"__name__": "x", "__file__": str(AW / "run_did_H.py")}; exec(compile(src, str(AW / "run_did_H.py"), "exec"), o)
w, w2, w3, gd, dd, fe_reg = o["w"], o["w2"], o["w3"], o["gd"], o["dd"], o["fe_reg"]
kc = json.load(open(HERE / "kappa_claim.json")); G = sorted(w.group.unique())
k = np.array([kc["kappa_claim"][g] for g in G]); b = np.array([kc["baseline_claim_prob"][g] for g in G])
for df in (w, w2, w3):
    df["pos"] = (df.d_w > 0).astype(float); e = -np.log(np.clip(1 - df.S_model.values, 1e-12, 1)); df["P_model"] = 1 - (1 - b[df.g.values]) * np.exp(-k[df.g.values] * e)
r = lambda v: {kk: [round(x["beta"], 4), [round(z, 4) for z in x["ci"]]] for kk, x in v.items() if isinstance(x, dict) and "beta" in x}
out = {"n": int(len(w)), "treated": int(w.T_H.sum()), "share_pos_treated": round(float(w.pos[w.T_H == 1].mean()), 3), "share_pos_untreated": round(float(w.pos[w.T_H == 0].mean()), 3),
       "check1_ATT": r(fe_reg(w, "pos", ["T_H"], True)), "check2_leads_lags": r(fe_reg(w, "pos", [f"L{kk}" for kk in range(-3, 4)], True)),
       "check3_tiers": r(fe_reg(w2, "pos", list(dd.columns), True)), "check4_model_implied_ATT": r(fe_reg(w, "P_model", ["T_H"], True)),
       "by_group_design": r(fe_reg(w3, "pos", list(gd.columns), True)), "by_group_model_implied": r(fe_reg(w3, "P_model", list(gd.columns), True))}
des, mod = out["by_group_design"], out["by_group_model_implied"]
out["by_group_inside"] = {g: bool(des[g][1][0] <= mod[g][0] <= des[g][1][1]) for g in des}
c1 = out["check1_ATT"]["T_H"]; out["check4_inside"] = bool(c1[1][0] <= out["check4_model_implied_ATT"]["T_H"][0] <= c1[1][1])
json.dump(out, open(HERE / "did_claim.json", "w"), indent=1); print(json.dumps(out, indent=1))
