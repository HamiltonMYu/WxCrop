"""Nine-state wind x rain DiD with gridMET rain (rules in policy.json)."""
import glob, json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
N = Path("/path/to/WxCrop/Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/AB_did_causal")
exec(open(M / "AB_did_causal/run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])   # demean, fe_reg
D = pd.concat([pd.read_csv(f, dtype={"geoid": str}) for f in sorted(glob.glob(str(HERE / "rain/county_daily_*.csv.gz")))]); D["date"] = pd.to_datetime(D.date); D["loss_ym"] = D.date.dt.strftime("%Y-%m")
R = D.groupby(["geoid", "loss_ym"]).P.agg(r_max="max", n="count").reset_index(); R = R[R.n >= 26]
P = pd.read_csv(N / "panel_county_group_month.csv.gz", dtype={"geoid": str}); P["geoid"] = P.geoid.str.zfill(5)
P = P.merge(R[["geoid", "loss_ym", "r_max"]], on=["geoid", "loss_ym"], how="left"); print("rows", len(P), "without rain", int(P.r_max.isna().sum()))
P = P.dropna(subset=["r_max", "d_w"]).reset_index(drop=True)
SAMPLES = {"9_states": None, "5_states": ["FL", "GA", "NC", "SC", "AL"], "FL": ["FL"]}
zz = lambda x: (x - x.mean()) / x.std(); rng = np.random.default_rng(0); res = {}
def prep(df):
    df = df.copy(); df["zr"] = zz(np.log1p(df.r_max)); df["zw"] = zz(np.log1p(df.w)); df["Txzr"] = df["T"] * df.zr; df["Txzw"] = df["T"] * df.zw
    h = (np.maximum(df.w - 4.73, 0) / 15) ** 2 * np.exp(0.221 * df.zr); df["Hh"] = h; df["T_H"] = (h >= 2).astype(float)
    bins = [-1e-9, 1e-9, 1, 2, 4, 1e9]; labs = ["h0", "h0_1", "h1_2", "h2_4", "h4p"]; dd = pd.get_dummies(pd.cut(h, bins, labels=labs), dtype=float).drop(columns="h0"); return pd.concat([df, dd], axis=1), list(dd.columns)
for name, st in SAMPLES.items():
    df, tiers = prep(P if st is None else P[P.state.isin(st)]); r = {"n": len(df), "treated_T": int(df["T"].sum()), "treated_T_H": int(df.T_H.sum())}
    r["T_zr"] = fe_reg(df, "d_w", ["T", "zr", "Txzr"], True); r["T_zr_wind_ctrl"] = fe_reg(df, "d_w", ["T", "zr", "zw", "Txzr", "Txzw"], True)
    obs = r["T_zr_wind_ctrl"]["Txzr"]["beta"]; null = []
    for _ in range(200):
        a = df.copy(); a["zr"] = a.groupby("geoid").zr.transform(lambda s: rng.permutation(s.values)); a["Txzr"] = a["T"] * a.zr
        null.append(fe_reg(a, "d_w", ["T", "zr", "zw", "Txzr", "Txzw"], True)["Txzr"]["beta"])
    r["perm_Txzr_wind_ctrl"] = {"obs": obs, "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p": float((np.abs(null) >= abs(obs)).mean())}
    r["ATT_T"] = fe_reg(df, "d_w", ["T"], True); r["ATT_T_H"] = fe_reg(df, "d_w", ["T_H"], True); r["dose_H_tiers"] = fe_reg(df, "d_w", tiers, True)
    res[name] = r; f = lambda y: f"{y['beta']:+.3f} [{y['ci'][0]:+.3f},{y['ci'][1]:+.3f}]"
    print(name, r["n"], "treated", r["treated_T"], r["treated_T_H"], "\n  Txzr", f(r["T_zr"]["Txzr"]), "| wind ctrl", f(r["T_zr_wind_ctrl"]["Txzr"]), "perm", r["perm_Txzr_wind_ctrl"], "\n  ATT T", f(r["ATT_T"]["T"]), "ATT T_H", f(r["ATT_T_H"]["T_H"]), "\n  tiers", {k: f(v) for k, v in r["dose_H_tiers"].items() if isinstance(v, dict)}, flush=True)
json.dump(res, open(HERE / "did_rain_results.json", "w"), indent=1); print("DONE")
