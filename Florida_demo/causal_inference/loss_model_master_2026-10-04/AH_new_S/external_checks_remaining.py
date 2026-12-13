"""S_storm on the remaining untested label sets: (1) FSA disaster-program payments by county x program year (FL); (2) NASS 5-state field-crop county yields (L) [wind-only S, rain unknown]; (3) FSA TAP tree-asset payments (citrus); (4) 9-state RMA hurricane-cause d (I) incl. the locked confirmation set [wind-only S]."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(HERE / "final_results.json"))["final_params"]; th = {g: P["theta"][g] for g in GROUPS}; gamma, a, w0, rho = P["gamma"], P["a_rain"], P["w0_ms"], P["rho"]
zn = np.load(HERE / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); S = zn["S"].astype(float); cidx = {c: i for i, c in enumerate(cs)}
def smax(c, d0, d1, gi=None):
    m = (dn >= d0) & (dn <= d1)
    if c not in cidx or not m.any(): return np.nan
    a_ = S[m, cidx[c]]; return float(a_[:, gi].max()) if gi is not None else float(a_.max())
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv")  # group, month, p
phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
def S_wind_only(group, w, month):
    R = (max(w - w0, 0) / 15) ** rho; phi = max(phm.get((group, month), 1.0), 0.02); return 1 - np.exp(-th[group] * phi ** gamma * R)
out = {}
# ---------- (1) FSA payments, FL county x program year
fsa = pd.read_csv(M / "E_multisource/fsa_payments/fl_disaster_program_payments_by_county_programyear.csv", dtype={"County FSA Code": str}); fsa["cc"] = fsa["County FSA Code"].str.zfill(3); fsa["py"] = fsa["Accounting Program Year"].astype(int); fsa["usd"] = pd.to_numeric(fsa.usd, errors="coerce").fillna(0)
tot = fsa.groupby(["cc", "py"]).usd.sum().reset_index()
rows = []
for cc in sorted(tot.cc.unique()):
    for y in range(2004, 2024):
        s_ = smax(cc, f"{y}-06-01", f"{y}-11-30"); u0 = float(tot[(tot.cc == cc) & (tot.py == y)].usd.sum()); u1 = float(tot[(tot.cc == cc) & (tot.py == y + 1)].usd.sum())
        if not np.isnan(s_): rows.append({"cc": cc, "year": y, "S": s_, "fsa_y": u0, "fsa_y_plus_1": u1, "fsa_y_y1": u0 + u1})
F = pd.DataFrame(rows); F["base"] = F.groupby("cc").fsa_y_y1.transform("median"); F["excess"] = F.fsa_y_y1 - F.base
def sp(x, y): return round(float(spearmanr(x, y, nan_policy="omit")[0]), 3)
out["1_fsa_payments"] = {"n_county_years": int(len(F)), "programs": sorted(fsa.program.unique().tolist()), "years_with_payments": sorted(fsa.py.unique().tolist()),
    "spearman_S_vs_payments_y+y1_all": sp(F.S, F.fsa_y_y1), "spearman_S_vs_excess_all": sp(F.S, F.excess),
    "by_storm_year_spearman_S_vs_payments_y+y1": {int(y): (sp(g.S, g.fsa_y_y1), int(len(g))) for y, g in F.groupby("year") if g.S.max() > 0.05 and (g.fsa_y_y1 > 0).sum() >= 8}}
print("1 FSA", out["1_fsa_payments"])
# ---------- (2) L: 5-state field-crop yields
L = pd.read_csv(M / "L_regional_yield_panel/cross_source_d_rma_vs_d_prod.csv.gz"); gmap = {"COTTON": "cotton", "PEANUTS": "peanut", "CORN": "grain_oilseed", "SOYBEANS": "grain_oilseed"}
L["group"] = L.crop.map(gmap); L["S"] = [S_wind_only(g, w, 9) for g, w in zip(L.group, L.dose)]; Lh = L[L.dose >= 18]
out["2_nass_5state_yields"] = {"n_all": int(len(L)), "n_dose_ge18": int(len(Lh)), "spearman_S_vs_dprod_dose_ge18": sp(Lh.S, Lh.d_prod), "spearman_dose_vs_dprod_dose_ge18": sp(Lh.dose, Lh.d_prod), "spearman_dRMA_vs_dprod_dose_ge18": sp(Lh.d_rma, Lh.d_prod),
    "by_state": {st: (sp(g.S, g.d_prod), int(len(g))) for st, g in Lh.groupby("state_alpha") if len(g) >= 20}, "by_crop": {c: (sp(g.S, g.d_prod), int(len(g))) for c, g in Lh.groupby("crop") if len(g) >= 20},
    "median_ratio_S/kappa_to_dprod_where_S>0.05_and_dprod>0.05": round(float(np.median(((Lh.S / 1.65) / Lh.d_prod)[(Lh.S > 0.05) & (Lh.d_prod > 0.05)])), 2)}
print("2 L", out["2_nass_5state_yields"])
# ---------- (3) TAP
T = pd.read_csv(M / "H_tap_tree_asset/tap_county_year_vs_dose.csv", dtype={"county_code": str}); T["cc"] = T.county_code.str.zfill(3)
T["S_cit"] = [smax(cc, f"{int(y)-1}-06-01", f"{int(y)-1}-11-30", 0) for cc, y in zip(T.cc, T.py)]; T2 = T.dropna(subset=["S_cit"])
out["3_tap"] = {"n": int(len(T2)), "spearman_S_vs_tap_excess": sp(T2.S_cit, T2.excess), "spearman_dose_vs_tap_excess": sp(T2.dose, T2.excess), "spearman_S_vs_tap_usd": sp(T2.S_cit, T2.tap_usd),
    "by_py": {int(y): (sp(g.S_cit, g.excess), int(len(g))) for y, g in T2.groupby("py") if len(g) >= 10 and g.S_cit.max() > 0.05}}
print("3 TAP", out["3_tap"])
# ---------- (4) 9-state RMA hurricane-cause d, wind-only S
R9 = pd.read_csv(M / "I_regional_expansion/regional_predictions.csv.gz", dtype={"geoid": str}); R9 = R9[R9.w_h_p90 >= 18].copy(); R9["month"] = R9.loss_ym.str[5:7].astype(int)
R9["S"] = [S_wind_only(g, w, m) for g, w, m in zip(R9.group, R9.w_h_p90, R9.month)]
agg = R9.groupby(["geoid", "group", "state", "loss_ym"]).apply(lambda g: pd.Series({"d": np.average(g.d_obs, weights=g.liability), "S": g.S.iloc[0], "lc_reg": np.average(g.lc_regional, weights=g.liability), "L": g.liability.sum(), "w": g.w_h_p90.iloc[0]})).reset_index()
out["4_regional_rma"] = {"n_storm_rows": int(len(agg)), "by_state_spearman_S_vs_d": {st: (sp(g.S, g.d), int(len(g))) for st, g in agg.groupby("state") if len(g) >= 30},
    "by_state_spearman_regionalmodel_vs_d": {st: sp(g.lc_reg, g.d) for st, g in agg.groupby("state") if len(g) >= 30},
    "by_state_pooled_ratio_S_vs_d": {st: round(float((g.S * g.L).sum() / max((g.d * g.L).sum(), 1)), 2) for st, g in agg.groupby("state") if len(g) >= 30}}
conf = agg[((agg.state == "GA") & (agg.loss_ym == "2018-10")) | ((agg.state.isin(["GA", "NC"])) & (agg.loss_ym == "2024-09"))]
out["4_regional_rma"]["confirmation_set"] = {k: {"n": int(len(g)), "spearman_S_vs_d": sp(g.S, g.d), "pooled_ratio": round(float((g.S * g.L).sum() / max((g.d * g.L).sum(), 1)), 2)} for k, g in conf.groupby(["state", "loss_ym"])}
out["4_regional_rma"]["confirmation_set"] = {f"{k[0]}_{k[1]}": v for k, v in out["4_regional_rma"]["confirmation_set"].items()}
print("4 regional", json.dumps(out["4_regional_rma"], indent=0))
json.dump(out, open(HERE / "external_checks_remaining.json", "w"), indent=1, default=float); print("DONE")
