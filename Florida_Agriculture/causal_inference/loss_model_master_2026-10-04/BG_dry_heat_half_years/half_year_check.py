"""Winter segment, heat term (2026-12-10).
Found while implementing variant A: from December to March the 30-day degree-days above 32 C are zero in most Florida county-years, so their monthly standard deviation
is zero or close to zero and the standardised heat is undefined or explodes. Check: how often, and what the winter index gives with the heat term at its floor (z = 0),
which is the value the deployed April-September index carries in April and May, before its heat months begin.
A  = short deficit and heat over December-March (as tried before);  A0 = short deficit over December-March, heat at its floor."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr, rankdata
OUT = Path(__file__).resolve().parent; AP = OUT.parent / "AP_drought_heat"
PP = json.load(open(AP / "fit_D_season_spei120.json")); Pm = PP["params"]; c, c2 = Pm["flash_share_c"], Pm["heat_coef"]; mu, sd = PP["gate_season"]["heat_z_stats_season"]; T = PP["gate_season"]["tiers_Dz_season"]
B = [-1, T["elevated"], T["likely"], T["severe"], np.inf]
d = pd.read_csv(AP / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120", "spei30", "zheat30"]); d["date"] = pd.to_datetime(d.date); d = d[d.date >= "2004-01-01"].sort_values(["county_code", "date"])
d["county_code"] = d.county_code.str.zfill(3); d["s120"] = d.spei120.fillna(0).clip(lower=0); d["s30"] = d.spei30.fillna(0).clip(lower=0); d["h"] = d.zheat30.fillna(0); d["month"] = d.date.dt.month; d["year"] = d.date.dt.year
d["wseason"] = np.where(d.month >= 10, d.year, np.where(d.month <= 3, d.year - 1, -1))
def auc(s, y):
    y = np.asarray(y, bool)
    if y.sum() == 0 or y.sum() == len(y): return None
    rk = rankdata(s); n1 = y.sum(); return round(float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(s) - n1))), 3)
def sp(a, b): return round(float(spearmanr(a, b)[0]), 3)
w = d[d.wseason >= 0].copy(); g = w.groupby(["county_code", "wseason"]); w["slow_run"] = g.s120.cumsum() / (g.cumcount() + 1)
ok = w.month.isin([12, 1, 2, 3]); w["_f"] = np.where(ok, w.s30, 0); w["_h"] = np.where(ok, w.h, 0); gg = w.groupby(["county_code", "wseason"]); fmax = gg._f.cummax(); hmax = gg._h.cummax()
w["Dz_A"] = (w.slow_run + c * fmax) * np.exp(c2 * (hmax - mu) / sd); w["Dz_A0"] = (w.slow_run + c * fmax) * np.exp(c2 * (0 - mu) / sd); w["Dz_C"] = w.slow_run
R = {"params": {"c": c, "heat": c2, "heat_mu_sd": [mu, sd], "tier_bounds": B[1:4], "multiplier_at_floor": round(float(np.exp(c2 * (0 - mu) / sd)), 4)}}
# heat z in winter months
R["heat_z"] = {}
for mo in (10, 11, 12, 1, 2, 3, 6, 7, 8, 9):
    z = d[d.month == mo].zheat30; R["heat_z"][mo] = {"county_days": int(len(z)), "undefined_share": round(float(z.isna().mean()), 3), "max": round(float(z.max()), 1), "share_above_5": round(float((z > 5).mean()), 5), "share_above_10": round(float((z > 10).mean()), 5)}
dd = w[w.month.isin([12, 1, 2, 3])]; R["winter_A_artefacts"] = {"county_days_dec_mar": int(len(dd)), "Dz_above_6": int((dd.Dz_A > 6).sum()), "Dz_above_100": int((dd.Dz_A > 100).sum()), "max": float(dd.Dz_A.max()),
    "largest_deployed_summer_value": None, "share_where_heat_changes_the_value_by_over_5pct": round(float((np.abs(dd.Dz_A / dd.Dz_A0.where(dd.Dz_A0 > 0) - 1) > 0.05).mean()), 4)}
z = np.load(AP / "daily_drought_2004_2026.npz", allow_pickle=True); dn = pd.to_datetime(z["dates"]); cur = z["Dz_season"].astype(float); summ = cur[(dn.month >= 4) & (dn.month <= 9)]; R["winter_A_artefacts"]["largest_deployed_summer_value"] = round(float(summ.max()), 2)
print(json.dumps(R["heat_z"])); print(R["winter_A_artefacts"], flush=True)
# Drought Monitor
u = pd.read_csv(AP / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u["dsci"] = u.D0 + u.D1 + u.D2 + u.D3 + u.D4; u["d2"] = u.D2 >= 50      # severe drought (D2 or worse) over at least half of the county, as in two_segments.py
m = u[(u.date >= "2004-10-01") & (u.date <= "2026-03-31")].merge(w[["county_code", "date", "month", "wseason", "s120", "Dz_A", "Dz_A0", "Dz_C"]], on=["county_code", "date"]); R["usdm_weeks"] = {}
for nm, mm in (("oct-dec", [10, 11, 12]), ("jan-mar", [1, 2, 3]), ("oct-mar", [10, 11, 12, 1, 2, 3])):
    s = m[m.month.isin(mm)]; R["usdm_weeks"][nm] = {"county_weeks": int(len(s)), "severe_drought_weeks": int(s.d2.sum()), **{k: {"auc_d2": auc(s[k].values, s.d2.values), "spearman_dsci": sp(s[k], s.dsci)} for k in ("Dz_A", "Dz_A0", "Dz_C", "s120")}}; print(nm, R["usdm_weeks"][nm], flush=True)
end = w[(w.month == 3) & (w.date.dt.day == 31)][["county_code", "wseason", "Dz_A", "Dz_A0", "Dz_C"]]; us = m.groupby(["county_code", "wseason"]).agg(dsci=("dsci", "mean"), wk=("d2", "mean")).reset_index(); e = end.merge(us, on=["county_code", "wseason"])
R["usdm_half_year"] = {"county_half_years": int(len(e)), "share_half_years_with_severe_drought_in_a_quarter_of_weeks": round(float((e.wk >= 0.25).mean()), 3), **{k: {"auc": auc(e[k].values, (e.wk >= 0.25).values), "spearman_dsci": sp(e[k], e.dsci)} for k in ("Dz_A", "Dz_A0", "Dz_C")}}; print(R["usdm_half_year"], flush=True)
# the April-September half the same way: deployed season value on 30 September, Drought Monitor weeks of April-September, same seasons (2004-2025)
cs = [str(q).zfill(3) for q in z["counties"]]; k9 = (dn.month == 9) & (dn.day == 30) & (dn.year <= 2025); s9 = pd.DataFrame(cur[k9], index=dn[k9].year, columns=cs).stack().rename("Dz").reset_index(); s9.columns = ["year", "county_code", "Dz"]
ua = u[u.date.dt.month.between(4, 9) & (u.date.dt.year >= 2004) & (u.date.dt.year <= 2025)].assign(year=lambda t: t.date.dt.year).groupby(["county_code", "year"]).agg(dsci=("dsci", "mean"), wk=("d2", "mean")).reset_index(); es = s9.merge(ua, on=["county_code", "year"])
def auc_full(s, y): y = np.asarray(y, bool); rk = rankdata(s); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(s) - n1)))
R["usdm_half_year"]["april_september_deployed"] = {"county_half_years": int(len(es)), "share_with_severe_drought_in_a_quarter_of_weeks": round(float((es.wk >= 0.25).mean()), 3), "auc": auc(es.Dz.values, (es.wk >= 0.25).values), "spearman_dsci": sp(es.Dz, es.dsci)}
R["unrounded"] = {"auc_half_year_april_september": auc_full(es.Dz.values, (es.wk >= 0.25).values), "auc_half_year_october_march": auc_full(e.Dz_A0.values, (e.wk >= 0.25).values),
    "auc_weeks": {nm: auc_full(m[m.month.isin(mm)].Dz_A0.values, m[m.month.isin(mm)].d2.values) for nm, mm in (("oct-dec", [10, 11, 12]), ("jan-mar", [1, 2, 3]), ("oct-mar", [10, 11, 12, 1, 2, 3]))}}; print(R["usdm_half_year"]["april_september_deployed"], R["unrounded"], flush=True)
def shares(v): return [round(float(x), 3) for x in np.histogram(v, bins=B)[0] / len(v)]
sep = cur[(dn.month == 9) & (dn.day == 30) & (dn.year <= 2025)].ravel()
R["tier_shares_end"] = {"order": ["baseline", "elevated", "likely", "severe"], "summer_30_sep_deployed": shares(sep), **{f"winter_31_mar_{k}": shares(end[f"Dz_{k}"].values) for k in ("A", "A0", "C")}}
R["tier_shares_all_days"] = {"summer_deployed": shares(summ.ravel()), **{f"winter_{k}": shares(w[f"Dz_{k}"].values) for k in ("A", "A0", "C")}}
R["end_quantiles_p50_p75_p90_max"] = {"summer": [round(float(np.quantile(sep, q)), 2) for q in (0.5, 0.75, 0.9, 1)], **{k: [round(float(end[f"Dz_{k}"].quantile(q)), 2) for q in (0.5, 0.75, 0.9, 1)] for k in ("A", "A0", "C")}}
R["same_tier_A_vs_A0_share_of_winter_days"] = round(float((np.digitize(w.Dz_A, B[1:4]) == np.digitize(w.Dz_A0, B[1:4])).mean()), 4)
print(R["tier_shares_end"]); print(R["tier_shares_all_days"]); print(R["end_quantiles_p50_p75_p90_max"]); print(R["same_tier_A_vs_A0_share_of_winter_days"])
json.dump(R, open(OUT / "half_year_check.json", "w"), indent=1, default=float); print("DONE")
