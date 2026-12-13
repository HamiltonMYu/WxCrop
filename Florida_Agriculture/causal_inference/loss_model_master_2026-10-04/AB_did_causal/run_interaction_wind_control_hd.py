"""Same test as run_interaction_wind_control.py for the other two quantities: does T x ponding (continuous, log1p z-score) or T x wet hours survive
once continuous wind dose and its interaction are in the model, with 200 within-county permutations of the modifier. Writes interaction_wind_control_hd.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
exec(open(HERE / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
agg = pd.read_csv(HERE / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); agg["county_code"] = agg.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "d_hours"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u = u.drop_duplicates(["county_code", "group", "loss_ym"])
agg = agg.merge(u, on=["county_code", "group", "loss_ym"], how="left"); agg["dh"] = agg.d_hours.fillna(0)
z = lambda x: (np.log1p(x) - np.log1p(x).mean()) / np.log1p(x).std()
agg["zw"] = z(agg.w); agg["zh"] = z(agg.h.fillna(0)); agg["zdh"] = z(agg.dh); agg["Txzw"] = agg["T"] * agg.zw
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
out = {}
for var in ("zh", "zdh"):
    agg["Tx" + var] = agg["T"] * agg[var]; xs = ["T", "zw", var, "Txzw", "Tx" + var]
    r = fe_reg(agg, "d_w", xs, True); b = r["Tx" + var]["beta"]; print(var, f(r), "n", r["n"], "cl", r["clusters"], flush=True)
    rng = np.random.default_rng(2); null = []
    for _ in range(200):
        a = agg.copy(); a[var] = a.groupby("county_code")[var].transform(lambda x: rng.permutation(x.values)); a["Tx" + var] = a["T"] * a[var]
        null.append(fe_reg(a, "d_w", xs, True)["Tx" + var]["beta"])
    out[var] = {"model": f(r), "n": r["n"], "clusters": r["clusters"], "perm_given_wind": {"obs": float(b), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(b)).mean())}}
    print(var, "perm given wind:", out[var]["perm_given_wind"], flush=True)
json.dump(out, open(HERE / "interaction_wind_control_hd.json", "w"), indent=1); print("DONE")
