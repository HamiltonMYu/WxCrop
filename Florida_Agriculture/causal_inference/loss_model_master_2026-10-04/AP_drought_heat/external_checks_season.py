import sys, json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; FORM = sys.argv[1] if len(sys.argv) > 1 else "spei90"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(HERE / f"fit_D_season_{FORM}.json")); th = P["params"]["theta"]; rho = P["params"]["rho"]; Dcol = P["params"]["Dcol"]
w = pd.read_csv(HERE / f"panel_season_{FORM}.csv.gz", dtype={"county_code": str}); w["county_code"] = w.county_code.str.zfill(3)
# season S per county x group x year from panel features (covers insured units only) -> rebuild for all counties from daily features
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", FORM]); d["date"] = pd.to_datetime(d.date); d["year"] = d.date.dt.year; d = d[d.date.dt.month.isin([4, 5, 6, 7, 8, 9])]
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = d.date.dt.dayofyear.clip(1, 365).values
def S_season(g):
    phi = ph[g].values[doy - 1].clip(0.02, 1); t = d.assign(Dp=d[FORM].fillna(0).clip(lower=0) * phi); s = t.groupby(["county_code", "year"]).Dp.mean().rename("Dphi").reset_index(); s["S"] = 1 - np.exp(-th[g] * s.Dphi ** rho); s["group"] = g; return s
SS = pd.concat([S_season(g) for g in GROUPS]); out = {"form": FORM, "Dcol": Dcol}
L = pd.read_csv(M / "L_regional_yield_panel/cross_source_d_rma_vs_d_prod.csv.gz"); L = L[L.state_alpha == "FL"].copy(); L["county_code"] = L.geoid.astype(str).str[2:].str.zfill(3); L["group"] = L.crop.map({"COTTON": "cotton", "PEANUTS": "peanut", "CORN": "grain_oilseed", "SOYBEANS": "grain_oilseed"})
L = L.merge(SS, on=["county_code", "year", "group"], how="inner")
out["nass_fl_field_crops"] = {"n": int(len(L)), "spearman_S_vs_dprod": round(float(spearmanr(L.S, L.d_prod)[0]), 3), "spearman_Dphi_vs_dprod": round(float(spearmanr(L.Dphi, L.d_prod)[0]), 3), "by_crop": {c: (round(float(spearmanr(g.S, g.d_prod)[0]), 3), int(len(g))) for c, g in L.groupby("crop") if len(g) >= 30}, "dRMA_vs_dprod": round(float(spearmanr(L.d_rma, L.d_prod)[0]), 3)}
print("NASS FL field crops (season S):", out["nass_fl_field_crops"])
# USDM: county-season mean DSCI Apr-Sep vs crop-free Dphi (field crops phenology) and vs S peanut
u = pd.read_csv(HERE / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u["dsci"] = u.D0 + u.D1 + u.D2 + u.D3 + u.D4; u = u[u.date.dt.month.isin([4, 5, 6, 7, 8, 9])]; us = u.groupby(["county_code", u.date.dt.year.rename("year")]).dsci.mean().reset_index()
pe = SS[SS.group == "peanut"].merge(us, on=["county_code", "year"]); out["usdm_season"] = {"n": int(len(pe)), "spearman_Dphi_vs_dsci": round(float(spearmanr(pe.Dphi, pe.dsci)[0]), 3), "spearman_S_peanut_vs_dsci": round(float(spearmanr(pe.S, pe.dsci)[0]), 3)}; print("USDM season:", out["usdm_season"])
json.dump(out, open(HERE / f"external_checks_season_{FORM}.json", "w"), indent=1, default=float); print("DONE")
