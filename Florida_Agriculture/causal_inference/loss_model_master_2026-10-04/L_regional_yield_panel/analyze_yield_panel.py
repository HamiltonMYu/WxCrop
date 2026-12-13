#!/usr/bin/env python3
"""Regional NASS county yield panel (5 states x cotton/peanuts/corn/soybeans) vs HURDAT county dose; cross-source check vs RMA-implied d."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
D = pd.read_csv(HERE / "quickstats_county_rows.csv.gz", dtype={"county_code": str}); D["geoid"] = D.state_alpha.map({"AL": "01", "FL": "12", "GA": "13", "SC": "45", "NC": "37"}) + D.county_code.str.zfill(3)
Y = D[D.statisticcat_desc == "YIELD"].groupby(["geoid", "state_alpha", "county_name", "crop", "year"]).value_num.first().reset_index().rename(columns={"value_num": "yield"})
Y = Y[Y["yield"] > 0]
dose = pd.read_csv(M / "I_regional_expansion/regional_county_month_wind_dose.csv.gz", dtype={"geoid": str}); dose["year"] = dose.loss_ym.str[:4].astype(int); dose["m"] = dose.loss_ym.str[5:].astype(int)
season = dose[dose.m.between(6, 11)].groupby(["geoid", "year"]).w_h_p90.max().reset_index().rename(columns={"w_h_p90": "dose"})
Y = Y.merge(season, on=["geoid", "year"], how="left"); Y["dose"] = Y.dose.fillna(0.0)
# county-crop expected yield: median log yield over years with dose < 25 within +-6 years (local trend-robust baseline)
Y["ly"] = np.log(Y["yield"]); out = []
for (g, c), grp in Y.groupby(["geoid", "crop"]):
    grp = grp.sort_values("year")
    for r in grp.itertuples():
        ref = grp[(grp.year != r.year) & (abs(grp.year - r.year) <= 6) & (grp.dose < 25)]
        out.append({"geoid": g, "crop": c, "year": r.year, "base_ly": ref.ly.median() if len(ref) >= 3 else np.nan, "n_ref": len(ref)})
Y = Y.merge(pd.DataFrame(out), on=["geoid", "crop", "year"], how="left"); Y["anom"] = Y.ly - Y.base_ly; Y["d_prod"] = 1 - np.exp(Y.anom)
Y = Y[Y.anom.notna()]; Y.to_csv(HERE / "county_crop_year_yield_anomaly.csv.gz", index=False, compression="gzip")
exp_ = Y[Y.dose >= 25]
res = {"series": int(Y.groupby(["geoid", "crop"]).ngroups), "county_crop_years": int(len(Y)), "exposed_rows_dose_ge_25": int(len(exp_)), "exposed_rows_dose_ge_40": int((Y.dose >= 40).sum()),
       "spearman_anom_vs_dose_all": float(spearmanr(Y.anom, Y.dose).correlation), "spearman_anom_vs_dose_exposed": float(spearmanr(exp_.anom, exp_.dose).correlation),
       "mean_d_prod_by_dose_bin": Y.assign(bin=pd.cut(Y.dose, [-1, 10, 25, 33, 40, 50, 80])).groupby("bin", observed=True).agg(n=("d_prod", "size"), mean_d_prod=("d_prod", "mean"), median_d_prod=("d_prod", "median")).round(3).reset_index().astype({"bin": str}).to_dict(orient="records")}
events = [("Michael GA 2018", "GA", 2018), ("Michael AL/FL 2018", None, 2018), ("Helene GA 2024", "GA", 2024), ("Irma 2017", None, 2017), ("Florence NC 2018", "NC", 2018), ("Matthew NC 2016", "NC", 2016), ("Idalia 2023", None, 2023), ("Ian FL 2022", "FL", 2022)]
ev = {}
for name, st, yr in events:
    e = Y[(Y.year == yr) & ((Y.state_alpha == st) if st else True)]
    for crop, ge in e.groupby("crop"):
        if len(ge) < 8: continue
        ev[f"{name} | {crop}"] = {"n_counties": int(len(ge)), "spearman_anom_vs_dose": float(spearmanr(ge.anom, ge.dose).correlation), "mean_d_prod_dose_ge_40": float(ge[ge.dose >= 40].d_prod.mean()) if (ge.dose >= 40).any() else None, "mean_d_prod_dose_lt_25": float(ge[ge.dose < 25].d_prod.mean()) if (ge.dose < 25).any() else None}
res["events"] = ev
# cross-source: RMA-implied d (cotton/peanuts cells, hurricane-cause, storm months Aug-Nov) vs d_prod, GA/AL/FL/NC/SC
cells = pd.read_csv(M / "I_regional_expansion/regional_cells.csv.gz", dtype={"geoid": str, "commodity_code": str, "plan_code": str}); ind = pd.read_csv(M / "I_regional_expansion/regional_indemnity_by_cause_month.csv.gz", dtype={"geoid": str, "commodity_code": str, "plan_code": str, "cause_code": str, "loss_ym": str}).dropna(subset=["loss_ym"])
LC = sorted(c for c in cells.columns if c.startswith("L_cov_")); LEV = np.array([float(c.split("_")[-1]) for c in LC]); cells[LC] = cells[LC].fillna(0)
def invert(W, lc):
    lo, hi = np.zeros(len(lc)), np.ones(len(lc))
    for _ in range(60):
        mid = (lo + hi) / 2; f = (W * np.maximum(0, mid[:, None] - (1 - LEV)) / LEV).sum(1); hi = np.where(f >= lc, mid, hi); lo = np.where(f < lc, mid, lo)
    d = (lo + hi) / 2; d[lc <= 0] = 0; return d
CM = {"COTTON": ["0021", "0022"], "PEANUTS": ["0075"], "CORN": ["0041"], "SOYBEANS": ["0081"]}; cmp = []
for crop, codes in CM.items():
    cy = cells[cells.commodity_code.isin(codes)]; L = cy.groupby(["geoid", "commodity_year"]).agg(liability=("liability", "sum"), **{c: (c, "sum") for c in LC}).reset_index()
    hi = ind[ind.commodity_code.isin(codes) & ind.cause_code.isin(["92", "47", "46"])]; hi = hi[hi.loss_ym.str[5:].astype(int).between(8, 11)]; hi["year"] = hi.loss_ym.str[:4].astype(int)
    I = hi.groupby(["geoid", "commodity_year"]).indemnity_usd.sum().rename("I").reset_index(); L = L.merge(I, on=["geoid", "commodity_year"], how="left").fillna({"I": 0})
    W = L[LC].values / L.liability.values[:, None]; L["d_rma"] = invert(W, np.clip(L.I / L.liability, 0, 1)); L["year"] = L.commodity_year; L["crop"] = crop  # cotton/peanut/corn/soy commodity year = calendar year
    cmp.append(L[["geoid", "year", "crop", "liability", "I", "d_rma"]])
C = pd.concat(cmp).merge(Y[["geoid", "year", "crop", "dose", "d_prod", "state_alpha"]], on=["geoid", "year", "crop"], how="inner"); C.to_csv(HERE / "cross_source_d_rma_vs_d_prod.csv.gz", index=False, compression="gzip")
ex = C[C.dose >= 33]; pos = ex[ex.I > 0]
res["cross_source"] = {"county_crop_years_both": int(len(C)), "exposed_dose_ge_33": int(len(ex)), "exposed_with_positive_rma": int(len(pos)),
                       "spearman_d_rma_vs_d_prod_exposed": float(spearmanr(ex.d_rma, ex.d_prod).correlation) if len(ex) > 5 else None,
                       "spearman_positive": float(spearmanr(pos.d_rma, pos.d_prod).correlation) if len(pos) > 5 else None,
                       "median_ratio_d_rma_over_d_prod_positive(d_prod>0.05)": float((pos[pos.d_prod > 0.05].d_rma / pos[pos.d_prod > 0.05].d_prod).median()) if (pos.d_prod > 0.05).sum() > 5 else None,
                       "by_crop": {c: {"n": int(len(g)), "spearman": float(spearmanr(g.d_rma, g.d_prod).correlation) if len(g) > 5 else None} for c, g in ex.groupby("crop")}}
json.dump(res, open(HERE / "summary.json", "w"), indent=2, default=float); print(json.dumps(res, indent=1, default=float))
