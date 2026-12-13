"""Crop layer for drought/heat: S_g = 1 - exp(-theta_g phi_g^gamma D^rho exp(sum c z)); D = chosen weather-only form (arg); LOYO 2004-2024 on RMA d_dh (growing-season rows); pre-registered interactions with within-county permutation; static modifiers permuted across counties."""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
FORM = sys.argv[1] if len(sys.argv) > 1 else "zdef60"; W = int("".join(ch for ch in FORM if ch.isdigit()) or 60)
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=lambda c: c in {"county_code", "date", "loss_ym", FORM, f"zheat{W}", f"zvpd{W}", f"spi90", f"zdef{W}", "P", "PET"} or c.startswith("spi90")); d["date"] = pd.to_datetime(d.date); d["loss_ym"] = d.date.dt.strftime("%Y-%m")
d = d.sort_values(["county_code", "date"]); d["ante90"] = d.groupby("county_code").P.transform(lambda s: s.shift(W).rolling(90, min_periods=60).sum())  # rain in the 90 d before the window
mon = d.groupby(["county_code", "loss_ym"]).agg(D=(FORM, "max"), heat=(f"zheat{W}", "max"), vpd=(f"zvpd{W}", "max"), ante=("ante90", "mean")).reset_index()
cg = pd.read_csv(HERE / "rma_drought_heat_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left")
irr = pd.read_csv(HERE / "county_group_irrigated_share_fsaid2023.csv", dtype={"county_code": str}); irr["county_code"] = irr.county_code.str.zfill(3)
GMAP = {"citrus": "Citrus", "cotton": "Field Crops", "grain_oilseed": "Field Crops", "peanut": "Field Crops", "tobacco": "Field Crops", "vegetable": "Vegetables (Fresh Market)", "other_fruit": "Fruit (Non-citrus)", "sugarcane": "Sugarcane"}
irr_map = {(r.county_code, r.CROP_Group): r.irrigated_share for r in irr.itertuples()}; cg["irr"] = [irr_map.get((c, GMAP[g]), np.nan) for c, g in zip(cg.county_code, cg.group)]
awc = pd.read_csv(HERE / "county_awc_ssurgo.csv", dtype={"county_code": str}); awc["county_code"] = awc.county_code.str.zfill(3); cg = cg.merge(awc[["county_code", "awc_cm"]], on="county_code", how="left")
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
w = cg[cg.month.isin([4, 5, 6, 7, 8, 9, 10])].copy(); w["D"] = w.D.fillna(0).clip(lower=0); w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True)
ex = (w.D > 0).values; zz = lambda x: ((x - np.nanmean(x[ex])) / np.nanstd(x[ex])).fillna(0)
w["z_heat"] = zz(w.heat); w["z_vpd"] = zz(w.vpd); w["z_ante"] = zz(np.log1p(w.ante)); w["z_irr"] = zz(w.irr); w["z_awc"] = zz(w.awc_cm)
print("growing-season rows", len(w), "exposed (D>0)", int(ex.sum()), "positive", int(w.pos.sum()), "| D exposed quantiles", np.quantile(w.D[ex], [.5, .9, .99]).round(2).tolist())
def S_of(x, df, mods): th, gamma, rho = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]); mult = np.exp(sum(x[10 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df.D.values ** rho * mult)
def loss(x, df, mods): return float(np.sum(df.wt.values * (df.d_dh.values - S_of(x, df, mods)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, mods, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(1.0), np.log(1.0), np.zeros(len(mods))] if x0 is None else x0, args=(df, mods), method="L-BFGS-B").x
def loyo(df, mods):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], mods), df[te], mods)
    return pred
def metrics(pred):
    r = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d_dh[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d_dh[ex] * w.liability[ex]).sum()), 3)}
    for g in ("peanut", "cotton", "grain_oilseed", "citrus", "vegetable"):
        m = ex & (w.group == g).values; r[g] = round(float(spearmanr(pred[m], w.d_dh[m])[0]), 3) if m.sum() > 50 else None
    return r
out = {"form": FORM, "base": metrics(loyo(w, []))}; xf = fit(w, []); out["base_params"] = {"gamma": round(float(np.exp(xf[8])), 3), "rho": round(float(np.exp(xf[9])), 3), "theta": {g: round(float(np.exp(xf[i])), 4) for i, g in enumerate(GROUPS)}}; print("base", out["base"], out["base_params"])
rng = np.random.default_rng(0); EXPECT = {"z_heat": "+", "z_vpd": "+", "z_ante": "-", "z_irr": "-", "z_awc": "-"}; STATIC = {"z_irr", "z_awc"}
def perm(df, mods, j, mod, n=100):
    xf = fit(df, mods); obs = float(xf[10 + j]); null = []
    for _ in range(n):
        a = df.copy()
        if mod in STATIC:
            cm = a.drop_duplicates(["county_code", "group"]).set_index(["county_code", "group"])[mod]; sh = pd.Series(rng.permutation(cm.values), index=cm.index); a[mod] = [sh[(c, g)] for c, g in zip(a.county_code, a.group)]
        else: a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values))
        null.append(float(fit(a, mods, x0=xf)[10 + j]))
    return obs, float(np.quantile(np.abs(null), 0.95)), float((np.abs(null) >= abs(obs)).mean())
for mod in EXPECT:
    obs, p95, p = perm(w, [mod], 0, mod); out[mod] = {"coef": round(obs, 3), "perm_p95": round(p95, 3), "p": p, "expected": EXPECT[mod], "sign_ok": (obs > 0) == (EXPECT[mod] == "+"), "loyo": metrics(loyo(w, [mod]))}; print(mod, out[mod])
keep = [m for m in EXPECT if out[m]["p"] <= 0.05 and out[m]["sign_ok"] and out[m]["loyo"]["spearman_exposed"] >= out["base"]["spearman_exposed"]]
if keep: xj = fit(w, keep); out["joint"] = {"mods": keep, "coefs": {m: round(float(xj[10 + j]), 3) for j, m in enumerate(keep)}, "loyo": metrics(loyo(w, keep))}; print("joint", out["joint"])
json.dump(out, open(HERE / f"fit_D_layer_{FORM}.json", "w"), indent=1, default=float); w.to_csv(HERE / f"panel_D_{FORM}.csv.gz", index=False); print("DONE")
