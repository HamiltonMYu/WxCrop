import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"; AD = M / "AD_usgs_wells"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
z = np.load("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02/daily_factors.npz", allow_pickle=True)
dates = pd.to_datetime(z["dates"]); counties = list(z["counties"]); P = np.nan_to_num(z["values"][..., 1])  # county-day AORC rain mm
TAUS = [5, 10, 15, 20, 30, 45, 60, 90, 120, 180]
def bucket(P, tau):
    S = np.zeros_like(P); a = 1 - 1 / tau
    for t in range(1, len(P)): S[t] = a * S[t - 1] + P[t]
    return S
def monthly_z(S):
    df = pd.DataFrame(S, index=dates, columns=counties); m = df.resample("MS").max(); m = m[(m.index >= "2004-01-01")]
    mon = m.index.month; out = m.copy()
    for mo in range(1, 13):
        sel = mon == mo; out[sel] = (m[sel] - m[sel].mean()) / m[sel].std()
    return out
wells = pd.read_csv(AD / "county_month_well_anomaly.csv", dtype={"county_cd": str}); wells["county_cd"] = wells.county_cd.str.zfill(3)
cal = {}; Z = {tau: monthly_z(bucket(P, tau)) for tau in TAUS}
for c, g in wells.groupby("county_cd"):
    if c not in counties: continue
    best = None
    for tau in TAUS:
        s = Z[tau][c]; s.index = s.index.strftime("%Y-%m"); x = g.set_index("ym").wt_z.reindex(s.index)
        ok = x.notna(); rho = spearmanr(s[ok], x[ok])[0] if ok.sum() > 36 else np.nan
        if best is None or (rho == rho and rho > best[1]): best = (tau, rho)
    cal[c] = {"tau": best[0], "rho": round(float(best[1]), 3), "n_months": int(g.shape[0])}
    # rain-only baseline for the same county: monthly rain sum z
rain_m = monthly_z(P * 0 + P)  # tau→ no memory equivalent: use tau=1 handled separately
Z1 = monthly_z(bucket(P, 1.0000001))
for c in cal:
    s = Z1[c]; s.index = s.index.strftime("%Y-%m"); x = wells[wells.county_cd == c].set_index("ym").wt_z.reindex(s.index); ok = x.notna()
    cal[c]["rho_daily_max_rain_only"] = round(float(spearmanr(s[ok], x[ok])[0]), 3)
print("calibration (tau days, Spearman with measured well anomaly; vs daily-max-rain-only):"); print(pd.DataFrame(cal).T.to_string())
tau_default = int(np.median([v["tau"] for v in cal.values()])); print("default tau for counties without wells:", tau_default)
feat = pd.DataFrame({c: (Z[cal[c]["tau"]][c] if c in cal else Z[tau_default][c]) for c in counties}); feat.index = feat.index.strftime("%Y-%m")
feat = feat.stack().rename("wt_proxy_z").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
feat.to_csv(HERE / "county_month_bucket_proxy.csv", index=False)
# ---- design tests
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(feat, on=["county_code", "loss_ym"], how="left")
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_w"], p["z_r"], p["z_rs"], p["z_h"] = zl(p.w), zl(p.r), zl(p.r_sum.fillna(0)), zl(p.h); p["z_px"] = zz(p.wt_proxy_z.fillna(0)); p["cl"] = p.year.astype(str)
p["Txzw"], p["Txzr"], p["Txpx"] = p["T"] * p.z_w, p["T"] * p.z_r, p["T"] * p.z_px
pw = p.merge(wells.rename(columns={"county_cd": "county_code", "ym": "loss_ym"}), on=["county_code", "loss_ym"], how="inner"); pw["z_wt"] = zz(pw.wt_z); pw["Txwt"] = pw["T"] * pw.z_wt
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, src=None, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); col = src or target; a[col] = a.groupby("county_code")[col].transform(lambda x: rng.permutation(x.values))
        if src: a[target] = a["T"] * a[src]
        null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
base = ["z_w", "z_r", "z_rs"]; out = {"calibration": cal, "tau_default": tau_default}
print("\n(a) 13 well counties, n", len(pw)); out["a_well_counties"] = {}
for name, feat_, inter in (("measured", "z_wt", "Txwt"), ("proxy", "z_px", "Txpx")):
    r1 = fe_reg(pw, "d_w", base + [feat_], True); pm1 = perm(pw, "d_w", base + [feat_], feat_)
    r2 = fe_reg(pw, "d_w", ["T", "z_w", "z_r", feat_, "Txzw", "Txzr", inter], True); pm2 = perm(pw, "d_w", ["T", "z_w", "z_r", feat_, "Txzw", "Txzr", inter], inter, src=feat_, seed=1)
    out["a_well_counties"][name] = {"main": f(r1)[feat_], "main_perm": pm1, "interaction": f(r2)[inter], "interaction_perm": pm2}
    print(name, "main", f(r1)[feat_], pm1, "| T x", f(r2)[inter], pm2)
print("Spearman(proxy, measured) in panel:", round(float(spearmanr(pw.z_px, pw.z_wt)[0]), 3))
print("\n(b) all FL counties, n", len(p)); out["b_all_fl"] = {}
for name, df in {"all": p, "nonstorm_T0": p[p["T"] == 0], "storm_T1": p[p["T"] == 1]}.items():
    r1 = fe_reg(df, "d_w", base + ["z_px"], True); pm1 = perm(df, "d_w", base + ["z_px"], "z_px"); out["b_all_fl"][name] = {"main": f(r1)["z_px"], "perm": pm1}; print(name, "proxy main", f(r1)["z_px"], pm1)
    r3 = fe_reg(df, "d_w", base + ["z_h", "z_px"], True); out["b_all_fl"][name]["with_h"] = f(r3); print("   with NWM h:", f(r3))
r2 = fe_reg(p, "d_w", ["T", "z_w", "z_r", "z_px", "Txzw", "Txzr", "Txpx"], True); pm2 = perm(p, "d_w", ["T", "z_w", "z_r", "z_px", "Txzw", "Txzr", "Txpx"], "Txpx", src="z_px", seed=2)
out["b_all_fl"]["interaction"] = {"coef": f(r2)["Txpx"], "perm": pm2}; print("all FL T x proxy:", f(r2)["Txpx"], pm2)
json.dump(out, open(HERE / "bucket_results.json", "w"), indent=1, default=float); print("DONE")
