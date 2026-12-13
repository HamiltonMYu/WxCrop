"""Does the winter segment topping out at the likely tier agree with the labels? (2026-12-10)
Winter index = implemented variant (half_year_check.py, A0), value on 31 March, tiers by the deployed boundaries.
Labels, as in gate_season_v2.py for the summer table: (1) U.S. Drought Monitor, a half-year is a drought half-year when D2 or worse covers at least half the county in at least a
quarter of its weeks, (2) RMA dry-heat payouts of field crops (peanut, cotton, grain and oilseed, tobacco), any payout and payouts above 100,000 USD.
The summer table is rebuilt the same way by tier so that the two halves can be read side by side."""
import json, numpy as np, pandas as pd
from pathlib import Path
OUT = Path(__file__).resolve().parent; AP = OUT.parent / "AP_drought_heat"
exec(open(OUT / "half_year_check.py").read().split('"""', 2)[2].split('R = {"params"')[0])
names = ["baseline", "elevated", "likely", "severe"]; tier = lambda v: pd.Categorical.from_codes(np.digitize(v, B[1:4]), names)
end = w[(w.month == 3) & (w.date.dt.day == 31)][["county_code", "wseason", "Dz_A0"]].copy(); end["tier"] = tier(end.Dz_A0.values)
peak = w.groupby(["county_code", "wseason"]).Dz_A0.max().reset_index().rename(columns={"Dz_A0": "peak"}); end = end.merge(peak, on=["county_code", "wseason"])
u = pd.read_csv(AP / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u["month"] = u.date.dt.month; u["year"] = u.date.dt.year
u["dsci"] = u.D0 + u.D1 + u.D2 + u.D3 + u.D4
def usdm_table(weeks, key):
    return weeks.groupby(["county_code", key]).agg(wk_d2=("D2", lambda x: float((x >= 50).mean())), wk_d3=("D3", lambda x: float((x >= 50).mean())), any_d3=("D3", lambda x: bool((x >= 50).any())), dsci=("dsci", "mean")).reset_index()
uw = u[~u.month.between(4, 9)].copy(); uw["wseason"] = np.where(uw.month >= 10, uw.year, uw.year - 1); uw = usdm_table(uw[(uw.wseason >= 2004) & (uw.wseason <= 2025)], "wseason")
us = usdm_table(u[u.month.between(4, 9) & (u.year >= 2004) & (u.year <= 2025)], "year")
S = pd.read_csv(AP / "county_season_Dz.csv", dtype={"county_code": str}); S["county_code"] = S.county_code.str.zfill(3); S["tier"] = tier(S.Dz_season.values)
def by_tier(t, cols):
    g = t.groupby("tier", observed=False); out = g.size().rename("n").to_frame()
    for name, f in cols.items(): out[name] = g.apply(f)
    return out.round(3)
ucols = {"drought_half_year": lambda x: float((x.wk_d2 >= 0.25).mean()) if len(x) else np.nan, "D3_quarter_of_weeks": lambda x: float((x.wk_d3 >= 0.25).mean()) if len(x) else np.nan, "any_D3_week": lambda x: float(x.any_d3.mean()) if len(x) else np.nan, "mean_dsci": lambda x: float(x.dsci.mean()) if len(x) else np.nan}
mw = end.merge(uw, on=["county_code", "wseason"]); ms = S.merge(us, on=["county_code", "year"])
R = {"tier_bounds": B[1:4], "definitions": __doc__}
R["usdm_by_tier_winter_31_mar"] = by_tier(mw, ucols).reset_index().to_dict("records"); R["usdm_by_tier_summer_30_sep"] = by_tier(ms, ucols).reset_index().to_dict("records")
print("USDM, winter half-years by tier of the 31 March value"); print(by_tier(mw, ucols).to_string()); print("USDM, summer seasons by tier of the season value"); print(by_tier(ms, ucols).to_string())
R["usdm_base_rates"] = {"winter_drought_half_years": round(float((mw.wk_d2 >= 0.25).mean()), 3), "summer_drought_seasons": round(float((ms.wk_d2 >= 0.25).mean()), 3), "winter_D3_quarter": round(float((mw.wk_d3 >= 0.25).mean()), 3), "summer_D3_quarter": round(float((ms.wk_d3 >= 0.25).mean()), 3), "n_winter": int(len(mw)), "n_summer": int(len(ms))}; print(R["usdm_base_rates"])
# the driest tenth of each half, whatever the boundary
for nm, t, col in (("winter", mw, "Dz_A0"), ("summer", ms, "Dz_season")):
    q = t[col].quantile(0.9); top = t[t[col] >= q]; R[f"top_tenth_{nm}"] = {"threshold": round(float(q), 3), "n": int(len(top)), "drought_half_year": round(float((top.wk_d2 >= 0.25).mean()), 3), "D3_quarter_of_weeks": round(float((top.wk_d3 >= 0.25).mean()), 3), "mean_dsci": round(float(top.dsci.mean()), 1)}; print("top tenth", nm, R[f"top_tenth_{nm}"])
# where the drought half-years sit
dr = mw[mw.wk_d2 >= 0.25]; R["winter_drought_half_years_by_tier"] = {k: int(v) for k, v in dr.tier.value_counts().reindex(names).items()}; ds = ms[ms.wk_d2 >= 0.25]; R["summer_drought_seasons_by_tier"] = {k: int(v) for k, v in ds.tier.value_counts().reindex(names).items()}
d3 = mw[mw.wk_d3 >= 0.25]; R["winter_D3_half_years_by_tier"] = {k: int(v) for k, v in d3.tier.value_counts().reindex(names).items()}; d3s = ms[ms.wk_d3 >= 0.25]; R["summer_D3_seasons_by_tier"] = {k: int(v) for k, v in d3s.tier.value_counts().reindex(names).items()}
print("drought half-years by tier: winter", R["winter_drought_half_years_by_tier"], "summer", R["summer_drought_seasons_by_tier"]); print("D3 half-years by tier: winter", R["winter_D3_half_years_by_tier"], "summer", R["summer_D3_seasons_by_tier"])
# RMA field-crop payouts
cg = pd.read_csv(AP / "rma_drought_heat_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cg["year"] = cg.year.astype(int); cg["month"] = cg.month.astype(int); cg = cg[(cg.year >= 2004) & (cg.year <= 2024)]
print("label file columns", list(cg.columns)); fc = cg[cg.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])]
rs = fc.groupby(["county_code", "year"]).agg(I=("I_dh", "sum"), L=("liability", "sum")).reset_index(); rs["pos"] = rs.I > 0; rs["big"] = rs.I > 1e5; rs["lc"] = rs.I / rs.L
rcols = {"any_payout": lambda x: float(x.pos.mean()) if len(x) else np.nan, "payout_above_100k": lambda x: float(x.big.mean()) if len(x) else np.nan, "mean_loss_cost": lambda x: float(x.lc.mean()) if len(x) else np.nan, "usd_m": lambda x: float(x.I.sum() / 1e6)}
sm = S.merge(rs, on=["county_code", "year"]); sm = sm[sm.year <= 2024]; R["rma_by_tier_summer"] = by_tier(sm, rcols).reset_index().to_dict("records"); print("RMA field crops, crop-year payouts by summer tier"); print(by_tier(sm, rcols).to_string())
for nm, mm in (("oct-mar", [10, 11, 12, 1, 2, 3]), ("jan-mar", [1, 2, 3])):
    x = fc[fc.month.isin(mm)].copy(); x["wseason"] = np.where(x.month >= 10, x.year, x.year - 1); x = x.groupby(["county_code", "wseason"]).agg(I=("I_dh", "sum")).reset_index()
    base = rs[["county_code", "year", "L"]].rename(columns={"year": "wseason"})      # insured field-crop counties of the crop year that the half-year follows
    t = end.merge(base, on=["county_code", "wseason"]).merge(x, on=["county_code", "wseason"], how="left").fillna({"I": 0.0}); t["pos"] = t.I > 0; t["big"] = t.I > 1e5; t["lc"] = t.I / t.L
    R[f"rma_by_tier_winter_recorded_{nm}"] = by_tier(t, rcols).reset_index().to_dict("records"); print(f"RMA field crops, payouts recorded in {nm}, by winter tier"); print(by_tier(t, rcols).to_string())
json.dump(R, open(OUT / "winter_tier_labels.json", "w"), indent=1, default=float); print("DONE")
