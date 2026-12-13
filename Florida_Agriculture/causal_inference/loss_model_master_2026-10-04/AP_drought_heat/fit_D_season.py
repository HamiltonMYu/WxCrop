"""Season-level variant (declared deviation): drought claims are booked at harvest, not when the deficit occurs, so test county x group x crop-year with D_season = max and mean of SPEI-W over Apr-Sep (phenology-weighted mean too), d = season total weather-cause drought/heat d. LOYO over years."""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; FORM = sys.argv[1] if len(sys.argv) > 1 else "spei90"; W = int("".join(ch for ch in FORM if ch.isdigit()))
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", FORM, f"zheat{W}", f"zvpd{W}"]); d["date"] = pd.to_datetime(d.date); d["year"] = d.date.dt.year; d = d[d.date.dt.month.isin([4, 5, 6, 7, 8, 9])]
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = d.date.dt.dayofyear.clip(1, 365).values
rows = []
for g in GROUPS:
    phi = ph[g].values[doy - 1].clip(0.02, 1); t = d.assign(phi=phi, Dp=d[FORM].fillna(0).clip(lower=0) * phi)
    s = t.groupby(["county_code", "year"]).agg(D_max=(FORM, "max"), D_mean=(FORM, "mean"), D_phimean=("Dp", "mean"), phi_mean=("phi", "mean"), heat=(f"zheat{W}", "max"), vpd=(f"zvpd{W}", "max")).reset_index(); s["group"] = g; rows.append(s)
S = pd.concat(rows)
u = pd.read_csv(HERE / "rma_drought_heat_units.csv.gz", dtype={"county_code": str}); u["county_code"] = u.county_code.str.zfill(3)
sea = u.groupby(["county_code", "group", "commodity_year"]).apply(lambda g: pd.Series({"liability": g.liability.mean() * g.plan_code.nunique() if False else g.drop_duplicates(["commodity_code", "plan_code"]).liability.sum(), "I": g.I_dh.sum()})).reset_index().rename(columns={"commodity_year": "year"})
src = open(M / "C_censored_rma/pilot/fit_censored_damage_model.py").read(); ns = {"__name__": "x", "__file__": str(M / "C_censored_rma/pilot/fit_censored_damage_model.py")}; exec(src.split("# ----------------------------------------------------------------------------- model")[0], ns); invert_lc, LEVELS = ns["invert_lc"], ns["LEVELS"]
Wc = u.drop_duplicates(["county_code", "commodity_code", "plan_code", "commodity_year"]).groupby(["county_code", "group", "commodity_year"])[[f"L_cov_{l:.2f}" for l in LEVELS]].sum().reset_index().rename(columns={"commodity_year": "year"})
sea = sea.merge(Wc, on=["county_code", "group", "year"]); Wm = sea[[f"L_cov_{l:.2f}" for l in LEVELS]].values; Wm = Wm / np.where(Wm.sum(1, keepdims=True) > 0, Wm.sum(1, keepdims=True), 1); sea["LC"] = np.clip(sea.I / sea.liability, 0, 1); sea["d"] = invert_lc(Wm, sea.LC.values); sea["pos"] = sea.I > 0
w = sea.merge(S, on=["county_code", "group", "year"], how="left").dropna(subset=["D_max"]); w = w[(w.year >= 2004) & (w.year <= 2024)].reset_index(drop=True); w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean()
print(FORM, "season rows", len(w), "positive", int(w.pos.sum()), "| d>0 share %.2f" % (w.d > 0).mean())
def S_of(x, df, Dcol, mods): th, rho = np.exp(x[:8]), np.exp(x[8]); mult = np.exp(sum(x[9 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return 1 - np.exp(-th[df.g.values] * df[Dcol].values ** rho * mult)
def loss(x, df, Dcol, mods): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df, Dcol, mods)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, Dcol, mods, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(1.0), np.zeros(len(mods))] if x0 is None else x0, args=(df, Dcol, mods), method="L-BFGS-B").x
def loyo(df, Dcol, mods):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], Dcol, mods), df[te], Dcol, mods)
    return pred
def metrics(df, pred, ex):
    r = {"spearman_exposed": round(float(spearmanr(pred[ex], df.d[ex])[0]), 3), "ratio": round(float((pred[ex] * df.liability[ex]).sum() / (df.d[ex] * df.liability[ex]).sum()), 3)}
    for g in ("peanut", "cotton", "grain_oilseed", "citrus", "vegetable"):
        m = ex & (df.group == g).values; r[g] = round(float(spearmanr(pred[m], df.d[m])[0]), 3) if m.sum() > 30 else None
    return r
out = {"form": FORM, "rows": int(len(w))}
for Dcol in ("D_max", "D_mean", "D_phimean"):
    ex = (w[Dcol] > 0).values; out[Dcol] = metrics(w, loyo(w, Dcol, []), ex); print(Dcol, out[Dcol])
best = max(("D_max", "D_mean", "D_phimean"), key=lambda k: out[k]["spearman_exposed"]); ex = (w[best] > 0).values; zz = lambda x: ((x - np.nanmean(x[ex])) / np.nanstd(x[ex])).fillna(0); w["z_heat"] = zz(w.heat); w["z_vpd"] = zz(w.vpd)
irr = pd.read_csv(HERE / "county_group_irrigated_share_fsaid2023.csv", dtype={"county_code": str}); irr["county_code"] = irr.county_code.str.zfill(3); GMAP = {"citrus": "Citrus", "cotton": "Field Crops", "grain_oilseed": "Field Crops", "peanut": "Field Crops", "tobacco": "Field Crops", "vegetable": "Vegetables (Fresh Market)", "other_fruit": "Fruit (Non-citrus)", "sugarcane": "Sugarcane"}
im = {(r.county_code, r.CROP_Group): r.irrigated_share for r in irr.itertuples()}; w["z_irr"] = zz(pd.Series([im.get((c, GMAP[g]), np.nan) for c, g in zip(w.county_code, w.group)]))
rng = np.random.default_rng(0); EXPECT = {"z_heat": "+", "z_vpd": "+", "z_irr": "-"}
for mod in EXPECT:
    xf = fit(w, best, [mod]); obs = float(xf[9]); null = []
    for _ in range(100):
        a = w.copy()
        if mod == "z_irr": cm = a.drop_duplicates(["county_code", "group"]).set_index(["county_code", "group"])[mod]; sh = pd.Series(rng.permutation(cm.values), index=cm.index); a[mod] = [sh[(c, g)] for c, g in zip(a.county_code, a.group)]
        else: a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values))
        null.append(float(fit(a, best, [mod], x0=xf)[9]))
    out[f"{best}_{mod}"] = {"coef": round(obs, 3), "perm_p95": round(float(np.quantile(np.abs(null), 0.95)), 3), "p": float((np.abs(null) >= abs(obs)).mean()), "expected": EXPECT[mod], "sign_ok": (obs > 0) == (EXPECT[mod] == "+"), "loyo": metrics(w, loyo(w, best, [mod]), ex)}; print(best, mod, out[f"{best}_{mod}"])
xf = fit(w, best, []); out["params"] = {"Dcol": best, "rho": round(float(np.exp(xf[8])), 3), "theta": {g: round(float(np.exp(xf[i])), 4) for i, g in enumerate(GROUPS)}}
json.dump(out, open(HERE / f"fit_D_season_{FORM}.json", "w"), indent=1, default=float); w.to_csv(HERE / f"panel_season_{FORM}.csv.gz", index=False); print("DONE")
