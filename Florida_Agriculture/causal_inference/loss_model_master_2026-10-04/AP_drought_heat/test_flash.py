"""Declared follow-up: 2023 (largest drought/heat year, $45M) shows a Jul-Sep flash drought + heat that SPEI-120 missed (D≈0). Test adding a flash component to the season model: F30 = max over Jul-Sep of SPEI-30 deficit (phenology-weighted), and H30 = max over Jul-Sep of zheat30; as (a) multiplicative modifiers on D_phimean, (b) additive dose. Pre-registered sign positive. Permutation within county (100)."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
w = pd.read_csv(HERE / "panel_season_spei120.csv.gz", dtype={"county_code": str}); w["county_code"] = w.county_code.str.zfill(3)
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei30", "zheat30", "spei60"]); d["date"] = pd.to_datetime(d.date); d["year"] = d.date.dt.year; d = d[d.date.dt.month.isin([6, 7, 8, 9])]
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = d.date.dt.dayofyear.clip(1, 365).values
rows = []
for g in GROUPS:
    phi = ph[g].values[doy - 1].clip(0.02, 1); t = d.assign(f30=np.maximum(d.spei30.fillna(0), 0) * phi, f60=np.maximum(d.spei60.fillna(0), 0) * phi, h30=d.zheat30.fillna(0) * phi)
    s = t.groupby(["county_code", "year"]).agg(F30=("f30", "max"), F60=("f60", "max"), H30=("h30", "max")).reset_index(); s["group"] = g; rows.append(s)
w = w.merge(pd.concat(rows), on=["county_code", "year", "group"], how="left").fillna({"F30": 0, "F60": 0, "H30": 0}); ex = (w.D_phimean > 0).values; zz = lambda x: ((x - np.nanmean(x[ex])) / np.nanstd(x[ex])).fillna(0)
w["z_F30"] = zz(w.F30); w["z_F60"] = zz(w.F60); w["z_H30"] = zz(w.H30)
print("corr with D_phimean among exposed: F30 %.2f F60 %.2f H30 %.2f" % tuple(spearmanr(w[ex].D_phimean, w[ex][c])[0] for c in ("F30", "F60", "H30")))
def S_mult(x, df, mods): th, rho = np.exp(x[:8]), np.exp(x[8]); mult = np.exp(sum(x[9 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return 1 - np.exp(-th[df.g.values] * df.D_phimean.values ** rho * mult)
def S_add(x, df, addc): th, rho, c = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]); return 1 - np.exp(-th[df.g.values] * (df.D_phimean.values + c * df[addc].values) ** rho)
def loss(fn, x, df, arg): return float(np.sum(df.wt.values * (df.d.values - fn(x, df, arg)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(fn, df, arg, n_extra, x0=None): return minimize(lambda x: loss(fn, x, df, arg), np.r_[np.full(8, np.log(0.05)), np.log(0.6), np.zeros(n_extra)] if x0 is None else x0, method="L-BFGS-B").x
def loyo(fn, df, arg, n_extra):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = fn(fit(fn, df[tr], arg, n_extra), df[te], arg)
    return pred
def metrics(pred, e):
    r = {"spearman_exposed": round(float(spearmanr(pred[e], w.d[e])[0]), 3), "ratio": round(float((pred[e] * w.liability[e]).sum() / (w.d[e] * w.liability[e]).sum()), 3)}
    for g in ("peanut", "cotton", "grain_oilseed"): m = e & (w.group == g).values; r[g] = round(float(spearmanr(pred[m], w.d[m])[0]), 3)
    r["year2023_spearman"] = round(float(spearmanr(pred[e & (w.year == 2023).values], w.d[e & (w.year == 2023).values])[0]), 3); r["year2023_ratio"] = round(float((pred[e & (w.year == 2023).values] * w.liability[e & (w.year == 2023).values]).sum() / (w.d[e & (w.year == 2023).values] * w.liability[e & (w.year == 2023).values]).sum()), 2)
    return r
out = {"base": metrics(loyo(S_mult, w, [], 0), ex)}; print("base", out["base"])
rng = np.random.default_rng(0)
for mod in ("z_F30", "z_F60", "z_H30"):
    xf = fit(S_mult, w, [mod], 1); obs = float(xf[9]); null = []
    for _ in range(100):
        a = w.copy(); a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values)); null.append(float(fit(S_mult, a, [mod], 1, x0=xf)[9]))
    out["mult_" + mod] = {"coef": round(obs, 3), "perm_p95": round(float(np.quantile(np.abs(null), 0.95)), 3), "p": float((np.abs(null) >= abs(obs)).mean()), "loyo": metrics(loyo(S_mult, w, [mod], 1), ex)}; print("mult", mod, out["mult_" + mod])
for addc in ("F30", "F60"):
    ex2 = ((w.D_phimean > 0) | (w[addc] > 0)).values; xf = fit(S_add, w, addc, 1); out["add_" + addc] = {"c": round(float(np.exp(xf[9])), 3), "loyo_exposed_union": metrics(loyo(S_add, w, addc, 1), ex2)}; print("add", addc, out["add_" + addc])
json.dump(out, open(HERE / "test_flash.json", "w"), indent=1, default=float); print("DONE")
