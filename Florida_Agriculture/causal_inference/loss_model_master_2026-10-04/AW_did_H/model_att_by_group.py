"""Post-hoc (2026-11-09): per-group version of check 4. Same regression as ATT_by_group in
run_did_H.py but with the fitted S_g (S_model) as outcome, so that the model-implied effect
of each crop group can be compared with the design-based beta_g interval. Reuses run_did_H.py
up to its output dict; writes model_att_by_group.json and does not touch did_H_results.json."""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = open(HERE / "run_did_H.py").read().split("out = {")[0]
ns = {"__name__": "x", "__file__": str(HERE / "run_did_H.py")}
exec(compile(src, str(HERE / "run_did_H.py"), "exec"), ns)
w3, gd, fe_reg = ns["w3"], ns["gd"], ns["fe_reg"]
design = fe_reg(w3, "d_w", list(gd.columns), True)
model = fe_reg(w3, "S_model", list(gd.columns), True)
rows = {}
for k in gd.columns:
    b, m = design[k], model[k]
    rows[k] = {"beta_g": round(b["beta"], 4), "ci": [round(x, 4) for x in b["ci"]],
               "model_beta_g": round(m["beta"], 4), "inside": bool(b["ci"][0] <= m["beta"] <= b["ci"][1])}
n_in = sum(r["inside"] for r in rows.values())
out = {"n_groups": len(rows), "n_inside": n_in, "by_group": rows,
       "theta_used": "AW full-sample fit of S_of (same as model_ATT_T_H in did_H_results.json)"}
json.dump(out, open(HERE / "model_att_by_group.json", "w"), indent=1)
print(json.dumps(out, indent=1))
