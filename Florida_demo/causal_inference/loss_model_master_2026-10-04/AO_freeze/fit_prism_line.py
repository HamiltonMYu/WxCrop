"""Freeze line on PRISM temperature: (1) choose F form among coldest-cell / ag-coldest / ag-weighted exposure (crop-free StormEvents AUC + RMA LOYO); (2) crop layer with ERA5 cloud multiplier; (3) re-test previously rejected modifiers on PRISM F; (4) event-level magnitude; (5) claim layer. Pre-registered in policy_v6 (this docstring): adopt the F form best on StormEvents AUC unless RMA citrus falls >0.02; modifiers adopted per policy_v4 rule."""
import json, glob, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AA = M / "AA_noaa_stormevents"; IP = M / "_inputs"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
n = pd.read_csv(HERE / "county_nightly_freeze_prism_2003_2026.csv.gz", dtype={"county_code": str}); n["date"] = pd.to_datetime(n.date); n["county_code"] = n.county_code.str.zfill(3)
clim = pd.read_csv(HERE / "county_design_temperature_prism.csv", dtype={"county_code": str}); clim["county_code"] = clim.county_code.str.zfill(3); n = n.merge(clim, on="county_code")
n["F_cold"] = np.maximum(n.p05_cold - n.tmin_cold, 0); n["F_agcold"] = np.maximum(n.p05_ag - n.tmin_ag_cold, 0); n["F_agmean"] = n.F_ag_mean; n["F_frac"] = n.F_cell_cold * n.ag_frac_exposed
# PRISM day = calendar day (morning low) -> night label = day-1 to align with ERA5 nightly & RMA/StormEvents conventions used before
n["night"] = n.date - pd.Timedelta(days=1); n["loss_ym"] = n.night.dt.strftime("%Y-%m")
tcc = pd.read_csv(HERE / "county_nightly_tcc_2004_2026.csv.gz", dtype={"county_code": str}); tcc["date"] = pd.to_datetime(tcc.date); tcc["county_code"] = tcc.county_code.str.zfill(3); n = n.merge(tcc.rename(columns={"date": "night"}), on=["night", "county_code"], how="left")
v5 = []
for f in sorted(glob.glob(str(HERE / "era5_t2m/*_v5.npz"))):
    z = np.load(f); W = np.load(HERE / "era5_county_weights.npz"); Wm = W["W"]; codes = [str(c) for c in W["county_codes"]]; dts = pd.to_datetime(z["dates"]); ok = np.isfinite(z["swvl1"][:, 0, 0])
    for ci, cc in enumerate(codes):
        m = Wm[ci] > 0; w_ = Wm[ci][m] / Wm[ci][m].sum(); v5.append(pd.DataFrame({"night": dts[ok], "county_code": cc, "W10N": (z["w10"][ok][:, m] * w_[None]).sum(axis=1), "SOIL": (z["swvl1"][ok][:, m] * w_[None]).sum(axis=1), "WARM14": (z["warm14"][ok][:, m] * w_[None]).sum(axis=1)}))
n = n.merge(pd.concat(v5), on=["night", "county_code"], how="left")
# ---- (1) StormEvents freeze detection (crop-free)
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA)
yF = nsAA["labels"]["FREEZE"].ravel(); dates = nsAA["dates"]; cs = nsAA["counties"]; didx = {d: i for i, d in enumerate(dates)}; cidx = {c: i for i, c in enumerate(cs)}
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
ti = n.night.map(didx); ci_ = n.county_code.map(cidx); okk = (ti.notna() & ci_.notna()).values
FORMS = ["F_cold", "F_agcold", "F_agmean", "F_frac"]; det = {}
for k in FORMS:
    A = np.zeros((len(dates), len(cs))); A[ti[okk].astype(int).values, ci_[okk].astype(int).values] = n.loc[okk, k].fillna(0).values; Aday = np.maximum(A, np.vstack([A[:1] * 0, A[:-1]])); det[k] = round(auc(Aday.ravel(), yF), 3)
print("StormEvents freeze AUC by form:", det, "(ERA5 F: 0.981)")
# ---- panel
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3)
def at_peak(d, k):
    i = d[k].idxmax(); r = d.loc[i]; return pd.Series({"F": r[k], "TCC": r.TCC, "W10N": r.W10N, "SOIL": r.SOIL, "WARM14": r.WARM14})
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
def panel(k):
    mon = n.groupby(["county_code", "loss_ym"]).apply(lambda d: at_peak(d, k)).reset_index(); w = cg.merge(mon, on=["county_code", "loss_ym"], how="left"); w = w[w.month.isin([11, 12, 1, 2, 3])].copy(); w["F"] = w.F.fillna(0)
    w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True); ex = (w.F > 0).values
    zz = lambda x: ((x - np.nanmean(x[ex])) / np.nanstd(x[ex])).fillna(0)
    for c in ("TCC", "W10N", "SOIL", "WARM14"): w["z_" + c] = zz(w[c])
    return w, ex
def S_of(x, df, mods): th, gamma = np.exp(x[:8]), np.exp(x[8]); mult = np.exp(sum(x[9 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df.F.values ** 2 * mult)
def loss(x, df, mods): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, mods)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, mods, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.004)), np.log(3.0), np.zeros(len(mods))] if x0 is None else x0, args=(df, mods), method="L-BFGS-B").x
def loyo(df, mods):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], mods), df[te], mods)
    return pred
def metrics(w, ex, pred):
    r = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d_f[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d_f[ex] * w.liability[ex]).sum()), 3), "n_exposed": int(ex.sum())}
    for g in ("citrus", "vegetable", "other_fruit", "sugarcane"):
        m = ex & (w.group == g).values; r[g] = round(float(spearmanr(pred[m], w.d_f[m])[0]), 3) if m.sum() > 30 else None
    return r
out = {"stormevents_auc": det}
for k in FORMS:
    w, ex = panel(k); out[k] = {"base": metrics(w, ex, loyo(w, [])), "with_tcc": metrics(w, ex, loyo(w, ["z_TCC"]))}; print(k, out[k])
best = max(FORMS, key=lambda k: det[k]); print("best form by StormEvents AUC:", best)
w, ex = panel(best); rng = np.random.default_rng(0); EXPECT = {"z_TCC": "-", "z_W10N": "+", "z_WARM14": "+", "z_SOIL": "-"}
def perm(df, mods, target_idx, mod, n_=100):
    xf = fit(df, mods); obs = float(xf[9 + target_idx]); null = []
    for _ in range(n_):
        a = df.copy(); a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values)); null.append(float(fit(a, mods, x0=xf)[9 + target_idx]))
    return obs, float(np.quantile(np.abs(null), 0.95)), float((np.abs(null) >= abs(obs)).mean())
out["modifiers_on_prism"] = {}
for mod in EXPECT:
    mods = ["z_TCC", mod] if mod != "z_TCC" else ["z_TCC"]; obs, p95, p = perm(w, mods, len(mods) - 1, mod); out["modifiers_on_prism"][mod] = {"coef": round(obs, 3), "perm_p95": round(p95, 3), "p": p, "expected": EXPECT[mod], "sign_ok": (obs > 0) == (EXPECT[mod] == "+"), "loyo": metrics(w, ex, loyo(w, mods))}; print(mod, out["modifiers_on_prism"][mod])
json.dump(out, open(HERE / "fit_prism_line.json", "w"), indent=1, default=float); w.to_csv(HERE / "panel_prism_winter.csv.gz", index=False); print("DONE")
