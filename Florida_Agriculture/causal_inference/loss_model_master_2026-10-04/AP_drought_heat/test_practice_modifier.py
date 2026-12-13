"""Pre-registered modifier re-test with a better variable: RMA non-irrigated liability share (county x group x year, time-varying) in place of the static FSAID share. Expected sign POSITIVE on loss (more non-irrigated -> more drought loss). Structure C season model; within-county permutation 100."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0])
pr = pd.read_csv(HERE / "rma_practice_by_county_commodity_year.csv.gz", dtype={"county_code": str, "commodity_code": str}); pr["county_code"] = pr.county_code.str.zfill(3)
u = pd.read_csv(HERE / "rma_drought_heat_units.csv.gz", dtype={"county_code": str, "commodity_code": str}, usecols=["commodity_code", "group"]).drop_duplicates(); u["commodity_code"] = u.commodity_code.astype(str).str.zfill(4); pr["commodity_code"] = pr.commodity_code.str.zfill(4); pr = pr.merge(u, on="commodity_code", how="inner")
pg = pr.groupby(["county_code", "group", "year"]).apply(lambda g: pd.Series({"nonirr_share": (g.L_nonirr.sum() / max((g.L_nonirr + g.L_irr).sum(), 1)) if (g.L_nonirr + g.L_irr).sum() > 0 else np.nan, "spec": (g.L_nonirr + g.L_irr).sum() / max(g[[c for c in g.columns if c.startswith("L_")]].sum().sum(), 1)})).reset_index()
w = w.merge(pg, on=["county_code", "group", "year"], how="left"); ex = ((w.D_phimean > 0) | (w.F30 > 0)).values
fcm = w.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"]).values; print("field-crop rows with practice share:", int((fcm & w.nonirr_share.notna()).sum()), "of", int(fcm.sum()), "| nonirr share quantiles:", np.nanquantile(w.nonirr_share[fcm], [.1, .5, .9]).round(2).tolist())
w["z_irr"] = ((w.nonirr_share - np.nanmean(w.nonirr_share[ex])) / np.nanstd(w.nonirr_share[ex])).fillna(0)
def S_of(x, df, mods): th, rho, c, c2 = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10]; mult = np.exp(c2 * df.z_H30.values + sum(x[11 + j] * df[m].values for j, m in enumerate(mods))); return 1 - np.exp(-th[df.g.values] * np.maximum(df.D_phimean.values + c * df.F30.values, 0) ** rho * mult)
def loss(x, df, mods): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df, mods)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, mods, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(0.5), np.log(0.7), 0.1, np.zeros(len(mods))] if x0 is None else x0, args=(df, mods), method="L-BFGS-B").x
def loyo(df, mods):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], mods), df[te], mods)
    return pred
def metrics(pred): r = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d[ex] * w.liability[ex]).sum()), 3)}; [r.__setitem__(g, round(float(spearmanr(pred[ex & (w.group == g).values], w.d[ex & (w.group == g).values])[0]), 3)) for g in ("peanut", "cotton", "grain_oilseed")]; return r
out = {"base_C": metrics(loyo(w, []))}; xf = fit(w, ["z_irr"]); obs = float(xf[11]); rng = np.random.default_rng(3); null = []
for _ in range(100):
    a = w.copy(); a["z_irr"] = a.groupby("county_code").z_irr.transform(lambda s: rng.permutation(s.values)); null.append(float(fit(a, ["z_irr"], x0=xf)[11]))
out["nonirr_share"] = {"coef": round(obs, 3), "perm_p95_abs": round(float(np.quantile(np.abs(null), 0.95)), 3), "p": float((np.abs(null) >= abs(obs)).mean()), "expected": "+", "sign_ok": obs > 0, "loyo": metrics(loyo(w, ["z_irr"]))}
print("base", out["base_C"]); print("non-irrigated share modifier", out["nonirr_share"])
json.dump(out, open(HERE / "test_practice_modifier.json", "w"), indent=1, default=float); print("DONE")
