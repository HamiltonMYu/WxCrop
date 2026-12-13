"""Declared tests for missing-variable hypotheses on the season panel (field crops):
 (1) soil-water-balance dose: daily bucket with capacity AWC (SSURGO, county) fed by P, drained by PET; deficit = (AWC - storage)/AWC; season phenology-weighted mean + flash max, heat multiplier  (replaces SPEI, which ignores storage).
 (2) stage-specific dose: deficit during the reproductive window only (peanut/cotton Jul-Aug, corn/soy Jun-Jul) added to the season dose.
 Compare with v3 structure C on the same rows (LOYO)."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0])   # w: season panel with D_phimean, F30, z_H30, H30
d = pd.read_csv(HERE / "county_daily_2003_2026.csv.gz", dtype={"county_code": str}); d["date"] = pd.to_datetime(d.date); d = d.sort_values(["county_code", "date"]).reset_index(drop=True)
awc = pd.read_csv(HERE / "county_awc_ssurgo.csv", dtype={"county_code": str}).set_index("county_code").awc_cm * 10  # mm
feat = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei30", "spei120"]); feat["date"] = pd.to_datetime(feat.date); d = d.merge(feat, on=["county_code", "date"], how="left")
rows = []
for c, g in d.groupby("county_code"):
    cap = float(awc.get(c, 100.0)); st = cap * 0.7; S = np.empty(len(g)); P_, E_ = g.P.values, g.PET.values
    for i in range(len(g)):
        st = min(cap, max(0.0, st + P_[i] - 0.8 * E_[i] * (st / cap) ** 0.5)); S[i] = st   # simple bucket: ET limited by storage
    rows.append(pd.DataFrame({"county_code": c, "date": g.date.values, "sdef": 1 - S / cap}))
d = d.merge(pd.concat(rows), on=["county_code", "date"]); d["year"] = d.date.dt.year; d["mon"] = d.date.dt.month
base = d[(d.year >= 2004) & (d.year <= 2024)]; cl = base.groupby(["county_code", "mon"]).sdef.agg(["mean", "std"]); key = pd.MultiIndex.from_arrays([d.county_code, d.mon]); d["zsdef"] = np.maximum((d.sdef.values - cl["mean"].reindex(key).values) / cl["std"].reindex(key).values, 0)
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); dd = d[d.mon.between(4, 9)].copy(); doy = dd.date.dt.dayofyear.clip(1, 365).values
WIN = {"peanut": (7, 8), "cotton": (7, 8), "grain_oilseed": (6, 7), "tobacco": (6, 7)}; parts = []
for g in GROUPS:
    phi = ph[g].values[doy - 1].clip(0.02, 1); t = dd.assign(bp=dd.zsdef.fillna(0) * phi, sp=np.maximum(dd.spei120.fillna(0), 0) * phi, stage=np.where(dd.mon.between(*WIN.get(g, (13, 13))), np.maximum(dd.spei30.fillna(0), 0), 0))
    s = t.groupby(["county_code", "year"]).agg(B_phimean=("bp", "mean"), STG=("stage", "max")).reset_index(); s["group"] = g; parts.append(s)
w = w.merge(pd.concat(parts), on=["county_code", "year", "group"], how="left").fillna({"B_phimean": 0, "STG": 0}); ex = ((w.D_phimean > 0) | (w.F30 > 0)).values
print("corr(B_phimean, D_phimean) exposed: %.2f | corr(STG, F30): %.2f" % (spearmanr(w[ex].B_phimean, w[ex].D_phimean)[0], spearmanr(w[ex].STG, w[ex].F30)[0]))
def mk(kind):
    def S(x, df):
        th, rho = np.exp(x[:8]), np.exp(x[8])
        if kind == "C_v3": dose = df.D_phimean.values + np.exp(x[9]) * df.F30.values; mult = np.exp(x[10] * df.z_H30.values)
        elif kind == "bucket": dose = df.B_phimean.values + np.exp(x[9]) * df.F30.values; mult = np.exp(x[10] * df.z_H30.values)
        elif kind == "C_plus_stage": dose = df.D_phimean.values + np.exp(x[9]) * df.F30.values + np.exp(x[11]) * df.STG.values; mult = np.exp(x[10] * df.z_H30.values)
        elif kind == "bucket_plus_stage": dose = df.B_phimean.values + np.exp(x[9]) * df.F30.values + np.exp(x[11]) * df.STG.values; mult = np.exp(x[10] * df.z_H30.values)
        return 1 - np.exp(-th[df.g.values] * np.maximum(dose, 0) ** rho * mult)
    return S
NX = {"C_v3": 11, "bucket": 11, "C_plus_stage": 12, "bucket_plus_stage": 12}
def loss(S, x, df): return float(np.sum(df.wt.values * (df.d.values - S(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(S, df, n): return minimize(lambda x: loss(S, x, df), np.r_[np.full(8, np.log(0.05)), np.log(0.5), np.log(0.7), 0.1, np.log(0.5)][:n], method="L-BFGS-B").x
out = {}
for kind in NX:
    S = mk(kind); pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; pred[te] = S(fit(S, w[tr], NX[kind]), w[te])
    xf = fit(S, w, NX[kind]); out[kind] = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d[ex] * w.liability[ex]).sum()), 3), "rho": round(float(np.exp(xf[8])), 2), "extra": [round(float(v), 3) for v in xf[9:]], **{g: round(float(spearmanr(pred[ex & (w.group == g).values], w.d[ex & (w.group == g).values])[0]), 3) for g in ("peanut", "cotton", "grain_oilseed")}}
    print(kind, out[kind])
json.dump(out, open(HERE / "test_bucket_stage.json", "w"), indent=1); print("DONE")
