"""External checks for the drought line: (1) NASS FL field-crop county yields (L table: cotton/peanut/corn/soy) -> d_prod vs S_g season max (production scale); (2) citrus county production panel; (3) USDM DSCI season mean vs S (crop-free already in select)."""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; FORM = sys.argv[1] if len(sys.argv) > 1 else "zdef60"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(HERE / f"fit_D_layer_{FORM}.json")); th = P["base_params"]["theta"]; gamma = P["base_params"]["gamma"]; rho = P["base_params"]["rho"]
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", FORM]); d["date"] = pd.to_datetime(d.date); d["year"] = d.date.dt.year
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv")
def S_season(cc, year, g, m0=4, m1=10):
    s = d[(d.county_code == cc) & (d.year == year) & (d.date.dt.month >= m0) & (d.date.dt.month <= m1)]
    if len(s) == 0: return np.nan
    doy = s.date.dt.dayofyear.clip(1, 365).values; phi = ph[g].values[doy - 1].clip(0.02, 1); D = s[FORM].fillna(0).clip(lower=0).values; return float((1 - np.exp(-th[g] * phi ** gamma * D ** rho)).max())
out = {}
L = pd.read_csv(M / "L_regional_yield_panel/cross_source_d_rma_vs_d_prod.csv.gz"); L = L[L.state_alpha == "FL"].copy(); L["cc"] = L.geoid.astype(str).str[2:].str.zfill(3); gmap = {"COTTON": "cotton", "PEANUTS": "peanut", "CORN": "grain_oilseed", "SOYBEANS": "grain_oilseed"}; L["group"] = L.crop.map(gmap)
L["S"] = [S_season(c, int(y), g) for c, y, g in zip(L.cc, L.year, L.group)]; Lh = L.dropna(subset=["S"])
out["nass_fl_field_crops"] = {"n": int(len(Lh)), "spearman_S_vs_dprod": round(float(spearmanr(Lh.S, Lh.d_prod)[0]), 3), "by_crop": {c: (round(float(spearmanr(g.S, g.d_prod)[0]), 3), int(len(g))) for c, g in Lh.groupby("crop") if len(g) >= 30}, "spearman_dRMA_vs_dprod_same_rows": round(float(spearmanr(Lh.d_rma, Lh.d_prod)[0]), 3)}
yrs = {int(y): (round(float(spearmanr(g.S, g.d_prod)[0]), 2), int(len(g))) for y, g in Lh.groupby("year") if len(g) >= 10}; out["nass_fl_field_crops"]["by_year"] = yrs
print("NASS FL field crops:", {k: v for k, v in out["nass_fl_field_crops"].items() if k != "by_year"}); print("  by year:", yrs)
# five-state L (wind-only earlier gave 0.10) — drought hazard needs gridMET outside FL: not available here; note.
G = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); G["county_code"] = G.county_code.str.zfill(3)
G["S"] = [S_season(c, int(y) - 1, "citrus", 4, 10) for c, y in zip(G.county_code, G.season_end_year)]; Gh = G.dropna(subset=["S"])
out["nass_citrus"] = {"n": int(len(Gh)), "spearman": round(float(spearmanr(Gh.S, Gh.d_prod_obs)[0]), 3)}; print("NASS citrus (hurricane seasons; drought S):", out["nass_citrus"])
json.dump(out, open(HERE / f"external_checks_{FORM}.json", "w"), indent=1, default=float); print("DONE")
