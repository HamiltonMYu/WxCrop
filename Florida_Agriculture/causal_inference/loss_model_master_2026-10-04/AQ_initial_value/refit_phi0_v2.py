"""EXPERIMENT ONLY. Corrected phi0 (in-season gate: phi0 applies only while a planting is in the field; off-season stays at the v5 floor 0.02).
Covers: hurricane crop layer S (LOYO), hurricane claim layer P (LOYO Brier), freeze crop layer (winter months, monthly phi from the same daily curves), UF/IFAS external check for hurricane variants."""
import json, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; V5 = M / "C_censored_rma/pilot_v5"; AO = M / "AO_freeze"; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02")
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
src = open(V5 / "build_daily_phenology.py").read(); ns = {"__file__": str(V5 / "build_daily_phenology.py")}; exec(src.split("\ncells = pd.read_csv(HERE.parent")[0], ns); cal, daily_curve, days = ns["cal"], ns["daily_curve"], ns["days"]
cells = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", dtype={"commodity_code": str}); liab = cells.groupby("commodity_code").liability.sum()
MAP = {"vegetable": {"0086": "Tomatoes", "0083": "Peppers", "0044": "SweetCorn", "0084": "Potatoes", "0072": "Cabbage", "0105": "SnapBeans", "0132": "Cucurbits"}, "peanut": {"0075": "Peanuts"}, "cotton": {"0021": "Cotton"},
       "grain_oilseed": {"0041": "FieldCorn", "0081": "Soybeans", "0011": "SmallGrains", "0016": "SmallGrains", "0051": "Sorghum", "0018": "FieldCorn"}, "tobacco": {"0229": "Tobacco_manual"}}
PHI0 = {"A": {"Tomatoes": .50, "Peppers": .65, "SweetCorn": .65, "Potatoes": 1.0, "Cabbage": 1.0, "SnapBeans": 1.0, "Cucurbits": 1.0, "Peanuts": 1.0, "Cotton": 1.0, "FieldCorn": 1.0, "Soybeans": 1.0, "SmallGrains": 1.0, "Sorghum": 1.0, "Tobacco_manual": 1.0},
        "B": {"Tomatoes": .20, "Peppers": .30, "SweetCorn": .13, "Potatoes": .30, "Cabbage": .15, "SnapBeans": .20, "Cucurbits": .30, "Peanuts": .24, "Cotton": .22, "FieldCorn": .20, "Soybeans": .20, "SmallGrains": .20, "Sorghum": .20, "Tobacco_manual": .25}}
def in_season(entry):
    regions = entry.get("by_region") or {"ALL": {"plantings": entry.get("plantings", [])}}; acc = np.zeros(len(days))
    for reg, spec in regions.items():
        v = np.zeros(len(days))
        for pl in spec["plantings"]:
            start = pd.Timestamp(f"2001-{pl['start']}"); mat = pl["maturity_days"]
            for d0 in (start, start - pd.DateOffset(years=1), start + pd.DateOffset(years=1)):
                t = np.array([(d - d0).days for d in days]); v[(t >= 0) & (t <= mat + 21)] = 1.0
        acc += v
    return pd.Series(acc / len(regions), index=days.dayofyear)   # share of regions with a crop in the field
def phi_tables(version, phi0=None):
    add = version.endswith("+"); phi0 = phi0 or PHI0.get(version.rstrip("+")); out = {}   # "B+" = additive form phi = s*g + (1-s*g)*prog, g = in-season share
    for g, cm in MAP.items():
        w = np.array([liab.get(c, 0.0) for c in cm]); w = w / w.sum(); acc = 0
        for wi, k in zip(w, cm.values()):
            prog = daily_curve(cal[k]).clip(0, 1)
            sg = phi0[k] * in_season(cal[k]) if version != "v5" else 0.0   # gate: phi0 only while a planting is in the field
            acc = acc + wi * (prog if version == "v5" else (sg + (1 - sg) * prog if add else np.maximum(prog, sg)))
        out[g] = acc.clip(lower=0.02)
    for g in ("citrus", "sugarcane", "other_fruit"): out[g] = pd.Series(1.0, index=days.dayofyear)
    return pd.DataFrame(out)
# ---------- hurricane panel
p = pd.read_csv(AH / "panel_with_S.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["closest_time"] = pd.to_datetime(S_st.closest_time)
top = S_st.sort_values("w_h_p90", ascending=False).drop_duplicates(["county_code", "loss_ym"])[["county_code", "loss_ym", "closest_time"]]; top["doy"] = top.closest_time.dt.dayofyear.clip(1, 365)
p = p.merge(top[["county_code", "loss_ym", "doy"]], on=["county_code", "loss_ym"], how="left"); p["doy"] = p.doy.fillna(pd.to_datetime(p.loss_ym + "-15").dt.dayofyear).astype(int).clip(1, 365)
P = json.load(open(AH / "final_results.json"))["final_params"]; a, w0, rho = P["a_rain"], P["w0_ms"], P["rho"]
p["H"] = (np.maximum(p.w - w0, 0) / 15) ** rho * np.exp(a * p.r_t); p["g"] = p.group.map({g: i for i, g in enumerate(GROUPS)}); p["wt"] = p.liability / p.liability.mean(); p["month"] = p.loss_ym.str[5:7].astype(int); p["pos"] = (p.d_w > 0).astype(float); p = p.reset_index(drop=True)
def attach(df, T, col="doy"): return np.array([T.loc[d, g] for d, g in zip(df[col], df.group)])
def S_of(x, df, phi, hz="H"): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * phi ** gamma * df[hz].values)
def eta_of(x, df, phi, hz="H"): th, gamma = np.exp(x[:8]), np.exp(x[8]); return th[df.g.values] * phi ** gamma * df[hz].values
def loss(x, df, phi, hz, ycol): return float(np.sum(df.wt.values * (df[ycol].values - S_of(x, df, phi, hz)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, phi, hz="H", ycol="d_w"): return minimize(loss, np.r_[np.full(8, np.log(0.08)), np.log(0.45)], args=(df, phi, hz, ycol), method="L-BFGS-B", options={"maxiter": 800}).x
def loyo(df, phi, hz="H", ycol="d_w"):
    pred = np.full(len(df), np.nan); xs = {}
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; x = fit(df[tr], phi[tr], hz, ycol); xs[int(yr)] = x; pred[te] = S_of(x, df[te], phi[te], hz)
    return pred, xs
def nllP(z, df, eta):
    k = np.exp(z[df.g.values]); b = 1 / (1 + np.exp(-z[8 + df.g.values])); Pq = np.clip(1 - (1 - b) * np.exp(-k * eta), 1e-6, 1 - 1e-6); y = df.pos.values; return -float(np.sum(y * np.log(Pq) + (1 - y) * np.log(1 - Pq)))
def claim_loyo(df, phi, hz="H"):
    predP = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; x = fit(df[tr], phi[tr], hz); eta_tr = eta_of(x, df[tr], phi[tr], hz); eta_te = eta_of(x, df[te], phi[te], hz)
        z = minimize(nllP, np.r_[np.zeros(8), np.full(8, -2.0)], args=(df[tr], eta_tr), method="L-BFGS-B").x; k = np.exp(z[df[te].g.values]); b = 1 / (1 + np.exp(-z[8 + df[te].g.values])); predP[te] = 1 - (1 - b) * np.exp(-k * eta_te)
    return predP
def hmetrics(df, pred, predP):
    st = (df.w >= 18).values; r = {"storm_spearman": round(float(spearmanr(pred[st], df.d_w[st])[0]), 3), "ratio": round(float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum()), 3)}
    for g in ("vegetable", "cotton", "peanut", "grain_oilseed"):
        m = st & (df.group == g).values; r[g] = (round(float(spearmanr(pred[m], df.d_w[m])[0]), 3), round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2))
    vs = st & (df.group == "vegetable").values & df.month.isin([8, 9]).values; r["veg_Aug_Sep_ratio"] = round(float((pred[vs] * df.liability[vs]).sum() / max((df.d_w[vs] * df.liability[vs]).sum(), 1)), 2)
    fc = st & df.group.isin(["cotton", "peanut", "grain_oilseed"]).values & df.month.isin([5, 6, 7]).values; r["field_May_Jul_ratio"] = round(float((pred[fc] * df.liability[fc]).sum() / max((df.d_w[fc] * df.liability[fc]).sum(), 1)), 2)
    hs = (df.H >= 1).values; r["claim_brier_H>=1"] = round(float(np.mean((predP[hs] - df.pos[hs]) ** 2)), 4); r["claim_brier_clim"] = round(float(np.mean((df.pos[hs].mean() - df.pos[hs]) ** 2)), 4)
    return r
# ---------- UF/IFAS external for hurricane variants (daily S rebuilt with each phi table and full-fit params)
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); cidx = {c: i for i, c in enumerate(cs)}
Hd = (np.maximum(zn["w_day"].astype(float) - w0, 0) / 15) ** rho * np.exp(a * zn["r_t"].astype(float)); doyd = dn.dayofyear.values.clip(1, 365)
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3)
def ufifas(x, T):
    th, gamma = np.exp(x[:8]), np.exp(x[8]); Sd = np.stack([1 - np.exp(-th[i] * T[g].values[doyd - 1][:, None].clip(0.02, 1) ** gamma * Hd) for i, g in enumerate(GROUPS)], axis=-1).max(axis=-1)
    s = [float(Sd[(dn >= d0) & (dn <= d1), cidx[c]].max()) if c in cidx else np.nan for c, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.assign(s=s).dropna(subset=["s", "ratio"])
    return {"concord": concord(rr.s.values, rr.ratio.values), "by_event": {ev: round(float(spearmanr(g.s, g.ratio)[0]), 2) for ev, g in rr.groupby("event")}}
# ---------- freeze panel (monthly phi from the same daily tables; winter months; Fz = F^2 * tcc mult)
wf = pd.read_csv(AO / "panel_prism_winter.csv.gz", dtype={"county_code": str}); Pf = json.load(open(AO / "fit_freeze_layer.json")); c_t, mu_t, sd_t = Pf["params"]["tcc_coef"], Pf["params"]["tcc_mean"], Pf["params"]["tcc_sd"]
wf["Fz"] = wf.F ** 2 * np.exp(c_t * ((wf.TCC.fillna(mu_t) - mu_t) / sd_t)); wf["g"] = wf.group.map({g: i for i, g in enumerate(GROUPS)}); wf["wt"] = wf.liability / wf.liability.mean(); wf["pos"] = (wf.d_f > 0).astype(float); wf["d_w"] = wf.d_f; wf["mid_doy"] = pd.to_datetime(wf.loss_ym + "-15").dt.dayofyear.clip(1, 365); wf = wf.reset_index(drop=True)
def fmetrics(df, pred):
    ex = (df.F > 0).values; r = {"exposed_spearman": round(float(spearmanr(pred[ex], df.d_f[ex])[0]), 3), "ratio": round(float((pred[ex] * df.liability[ex]).sum() / (df.d_f[ex] * df.liability[ex]).sum()), 3)}
    for g in ("citrus", "vegetable", "other_fruit", "cotton", "peanut"):
        m = ex & (df.group == g).values; r[g] = (round(float(spearmanr(pred[m], df.d_f[m])[0]), 3) if m.sum() > 30 else None, round(float((pred[m] * df.liability[m]).sum() / max((df.d_f[m] * df.liability[m]).sum(), 1)), 2))
    return r
out = {}
import os; VARIANTS = tuple(os.environ.get("VARIANTS", "v5,A,B").split(",")); OUT_SUFFIX = os.environ.get("OUT_SUFFIX", "")
for v in VARIANTS:
    T = phi_tables(v); phi = attach(p, T); pred, _ = loyo(p, phi); predP = claim_loyo(p, phi); xf = fit(p, phi)
    hm = hmetrics(p, pred, predP); hm["gamma"] = round(float(np.exp(xf[8])), 3); hm["ufifas"] = ufifas(xf, T); hm["phi_Sep1_veg_cotton_peanut"] = [round(float(T.loc[244, g]), 3) for g in ("vegetable", "cotton", "peanut")]; hm["phi_Jan15_veg_cotton_peanut"] = [round(float(T.loc[15, g]), 3) for g in ("vegetable", "cotton", "peanut")]
    phif = attach(wf, T, "mid_doy"); predf, _ = loyo(wf, phif, "Fz", "d_f"); xff = fit(wf, phif, "Fz", "d_f"); fm = fmetrics(wf, predf); fm["gamma"] = round(float(np.exp(xff[8])), 3)
    out[v] = {"hurricane": hm, "freeze": fm}; print(v, "\n  hurricane", json.dumps(hm), "\n  freeze", json.dumps(fm), flush=True)
json.dump(out, open(HERE / f"refit_phi0_v2_results{OUT_SUFFIX}.json", "w"), indent=1, default=float); print("DONE")
