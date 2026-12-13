"""Does T x rain survive once continuous wind dose is in the model? Pre-specified follow-up."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
exec(open(HERE / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
agg = pd.read_csv(HERE / "panel_FL_county_group_month.csv.gz")
lw = np.log1p(agg.w); agg["zw"] = (lw - lw.mean()) / lw.std(); agg["Txzw"] = agg["T"] * agg.zw
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
out = {}
out["a_T_zw_Txzw"] = fe_reg(agg, "d_w", ["T", "zw", "Txzw"], True)
out["b_T_zw_zr_Txzw_Txzr"] = fe_reg(agg, "d_w", ["T", "zw", "zr", "Txzw", "Txzr"], True)
out["c_zw_zr_zwxzr_treated_only"] = None
tr = agg[agg["T"] == 1].copy(); tr["zwxzr"] = tr.zw * tr.zr
out["c_zw_zr_zwxzr_treated_only"] = fe_reg(tr, "d_w", ["zw", "zr", "zwxzr"], True) if tr.unit.nunique() > 50 else None
for k, v in out.items():
    if v: print(k, f(v), "n", v["n"], "cl", v["clusters"])
rng = np.random.default_rng(2); null = []
for _ in range(200):
    a = agg.copy(); a["zr"] = a.groupby("county_code").zr.transform(lambda x: rng.permutation(x.values)); a["Txzr"] = a["T"] * a.zr
    null.append(fe_reg(a, "d_w", ["T", "zw", "zr", "Txzw", "Txzr"], True)["Txzr"]["beta"])
b = out["b_T_zw_zr_Txzw_Txzr"]["Txzr"]["beta"]
out["Txzr_perm_given_wind"] = {"obs": float(b), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(b)).mean())}
print("Txzr perm given wind:", out["Txzr_perm_given_wind"])
json.dump(out, open(HERE / "interaction_wind_control.json", "w"), indent=1); print("DONE")
