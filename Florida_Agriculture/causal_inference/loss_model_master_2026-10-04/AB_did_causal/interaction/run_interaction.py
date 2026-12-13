import json, sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; AB = HERE.parent; M = AB.parent
src = AB.joinpath("run_did.py").read_text(); exec(src[src.index("def demean"):src.index("SAMPLES = ")], globals())   # demean, fe_reg
P = pd.read_csv(AB / "panel_county_group_month.csv.gz", dtype={"geoid": str}); P = P[P.state == "FL"].copy(); P["county_code"] = P.geoid.str[-3:]
U = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", dtype={"county_code": str}, usecols=["county_code", "loss_ym", "r_max", "r_sum", "r_sum_lag1"]).drop_duplicates(["county_code", "loss_ym"])
S = pd.read_csv(M / "T_moisture_candidates/county_month_soilm.csv", dtype={"county_code": str}, usecols=["county_code", "loss_ym", "sm1_p90_max", "sat_days_l1"])
P = P.merge(U, on=["county_code", "loss_ym"], how="left").merge(S, on=["county_code", "loss_ym"], how="left")
MODS = ["r_max", "r_sum", "r_sum_lag1", "sm1_p90_max", "sat_days_l1"]; res = {"n_panel": int(len(P)), "treated": int(P["T"].sum()), "coverage": {m: float(P[m].notna().mean()) for m in MODS}}
for m in MODS:
    d = P.dropna(subset=[m]).copy(); z = (d[m] - d[m].mean()) / d[m].std(); d["Z"] = z; d["TZ"] = d["T"] * z
    r = fe_reg(d, "d_w", ["T", "Z", "TZ"], True)
    q = d[m].quantile([1/3, 2/3]).values; d["ter"] = np.digitize(d[m], q)
    strat = {}
    for k in (0, 1, 2):
        dk = d.copy(); dk["Tk"] = ((dk["T"] == 1) & (dk.ter == k)).astype(float); dk["Tother"] = ((dk["T"] == 1) & (dk.ter != k)).astype(float)
        rk = fe_reg(dk, "d_w", ["Tk", "Tother"], True); strat[f"tercile_{k}"] = rk["Tk"] | {"n_treated": int(dk.Tk.sum())}
    res[m] = {"continuous": {k: r[k] for k in ("T", "Z", "TZ")}, "clusters": r["clusters"], "stratified": strat}
    print(m, "beta_T", round(r["T"]["beta"], 3), "beta_TZ", round(r["TZ"]["beta"], 3), [round(c, 3) for c in r["TZ"]["ci"]], "| tercile ATT", [round(strat[f"tercile_{k}"]["beta"], 3) for k in (0, 1, 2)], "n_treated", [strat[f"tercile_{k}"]["n_treated"] for k in (0, 1, 2)], flush=True)
json.dump(res, open(HERE / "interaction_results.json", "w"), indent=2); print("DONE")
