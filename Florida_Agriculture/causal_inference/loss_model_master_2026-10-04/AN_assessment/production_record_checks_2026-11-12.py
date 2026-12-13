#!/usr/bin/env python3
"""Production-record checks of the deployed hurricane S_g (v2.1) in the form used by the paper (2026-11-12):
share of county pairs ordered as the records order them, the same share on pairs separated by >= a gap in predicted loss,
the same share for the insurance-implied damage fraction against the same records (label ceiling), and the quartile contrast.
Citrus: G table (NASS county citrus production shortfall vs previous season, 110 county-seasons).
Field crops: fl_field_crop_yield_vs_S_2026-11-12.csv (NASS county yields, Panhandle), storm-exposed county-seasons (county wind >= 18 m/s)."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
zn = np.load(M / "AH_new_S/daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); G = list(zn["groups"]); S = zn["S"].astype(float); cidx = {c: i for i, c in enumerate(cs)}
def win_max(c, d0, d1, g):
    m = (dn >= d0) & (dn <= d1); return float(S[m, cidx[c], G.index(g)].max()) if c in cidx else np.nan
def conc(x, y, gap=0.0):
    x = np.asarray(x, float); y = np.asarray(y, float); c = d = 0
    for i in range(len(x)):
        for j in range(i + 1, len(x)):
            if abs(x[i] - x[j]) <= gap: continue
            s = np.sign(x[i] - x[j]) * np.sign(y[i] - y[j]); c += s > 0; d += s < 0
    return {"share": round(c / (c + d), 3), "pairs": int(c + d)}
g = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); g["county_code"] = g.county_code.str.zfill(3)
g["S"] = [win_max(c, f"{y-1}-06-01", f"{y-1}-11-30", "citrus") for c, y in zip(g.county_code, g.season_end_year)]
gg = g.dropna(subset=["S", "d_prod_obs"]).reset_index(drop=True); q = gg.S.quantile([0.25, 0.75]); top = gg[gg.S >= q[0.75]]; bot = gg[gg.S <= q[0.25]]
ian = gg[gg.season_end_year == 2023]
cit = {"n": int(len(gg)), "seasons": sorted(int(y) for y in gg.season_end_year.unique()), "spearman": round(float(spearmanr(gg.S, gg.d_prod_obs).correlation), 3),
       "pairs_ordered": {f"gap_ge_{gap:.2f}": conc(gg.S, gg.d_prod_obs, gap) for gap in (0.0, 0.1, 0.2, 0.3)},
       "insurance_d_vs_production_pairs_ordered": conc(gg.d_rma, gg.d_prod_obs), "insurance_d_vs_production_spearman": round(float(spearmanr(gg.d_rma, gg.d_prod_obs).correlation), 3),
       "top_quartile": {"n": int(len(top)), "S_min": round(float(q[0.75]), 3), "mean_shortfall": round(float(top.d_prod_obs.mean()), 3), "median_shortfall": round(float(top.d_prod_obs.median()), 3)},
       "bottom_quartile": {"n": int(len(bot)), "S_max": round(float(q[0.25]), 3), "mean_shortfall": round(float(bot.d_prod_obs.mean()), 3), "median_shortfall": round(float(bot.d_prod_obs.median()), 3)},
       "top3_predicted": gg.nlargest(3, "S")[["county", "season_end_year", "S", "d_prod_obs"]].round(3).to_dict("records"),
       "ian_season": {"n": int(len(ian)), "spearman": round(float(spearmanr(ian.S, ian.d_prod_obs).correlation), 3), "pairs_ordered": conc(ian.S, ian.d_prod_obs)}}
Y = pd.read_csv(HERE / "fl_field_crop_yield_vs_S_2026-11-12.csv", dtype={"cc": str}); E = Y[Y.dose >= 18]; ct = E[E.crop == "COTTON"]
fc = {"n_exposed": int(len(E)), "counties": int(E.cc.nunique()), "spearman": round(float(spearmanr(E.S, E.d_prod).correlation), 3),
      "pairs_ordered": {f"gap_ge_{gap:.2f}": conc(E.S, E.d_prod, gap) for gap in (0.0, 0.1, 0.2)},
      "cotton": {"n": int(len(ct)), "spearman": round(float(spearmanr(ct.S, ct.d_prod).correlation), 3), "pairs_ordered": conc(ct.S, ct.d_prod)},
      "storm_free_shortfall_sd": round(float(Y[Y.dose < 18].d_prod.std()), 3)}
# within single storm seasons (Supplementary Table 2): model and insurance-implied d against the same production records
storm = {2005: "Charley, Frances, Jeanne", 2006: "Wilma", 2018: "Irma", 2023: "Ian", 2025: "Milton"}; seas = {}; cm = dm = ci = di = 0
for y, lab in storm.items():
    s_ = gg[gg.season_end_year == y]; a = conc(s_.S, s_.d_prod_obs); b = conc(s_.d_rma, s_.d_prod_obs)
    seas[f"{y-1}-{str(y)[2:]}"] = {"hurricanes": lab, "counties": int(len(s_)), "model": a["share"], "insurance": b["share"]}
    cm += a["share"] * a["pairs"]; dm += a["pairs"]; ci += b["share"] * b["pairs"]; di += b["pairs"]
seas["all_five"] = {"counties": int(sum(v["counties"] for v in seas.values())), "model": round(cm / dm, 3), "insurance": round(ci / di, 3), "pairs": int(dm)}
cit["within_storm_season"] = seas
# season rule (2026-11-13): seasons in which hurricane-force county wind (>=33 m/s) reached at least one citrus county of the record
Wd = zn["w_day"].astype(float)
def wmax(c, d0, d1):
    m = (dn >= d0) & (dn <= d1); return float(Wd[m, cidx[c]].max()) if c in cidx else np.nan
gg = gg.assign(wmax=[wmax(c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(gg.county_code, gg.season_end_year)])
rule = gg.groupby("season_end_year").wmax.max(); keep = sorted(int(y) for y in rule[rule >= 33].index); F = gg[gg.season_end_year.isin(keep)].reset_index(drop=True)
# shortfall baseline (2026-11-13): the most recent season without hurricane-force wind in a citrus county, net of the county's median
# log change over calm seasons (the de-trending of G). Only 2005-06 changes: its previous season 2004-05 was a hurricane season, so the
# baseline is 2003-04. The trend is recovered from G's d_prod_obs = 1 - exp(y - trend) on the unclipped rows of each county.
panel = pd.read_csv(M / "E_multisource/nass_citrus_county_panel/county_all_citrus_production_panel_1999_2025.csv").set_index(["county", "season_end_year"])
F["trend"] = [panel.loc[(c, y), "log_change_vs_prev"] - np.log(1 - d) if abs(d) < 0.999 else np.nan for c, y, d in zip(F.county, F.season_end_year, F.d_prod_obs)]
F["trend"] = F.groupby("county").trend.transform("median"); prev_calm = {y: max(k for k in range(1999, y) if k not in keep) for y in keep}
F["d_obs"] = [float(np.clip(1 - np.exp(np.log(panel.loc[(c, y), "all_citrus_kbox"] / panel.loc[(c, prev_calm[y]), "all_citrus_kbox"]) - (y - prev_calm[y]) * t), -1, 1)) for c, y, t in zip(F.county, F.season_end_year, F.trend)]
F["base_kbox"] = [panel.loc[(c, prev_calm[y]), "all_citrus_kbox"] for c, y in zip(F.county, F.season_end_year)]
F["tercile"] = F.groupby("season_end_year").S.transform(lambda x: pd.qcut(x.rank(method="first"), 3, labels=["low", "mid", "high"]))
cw = dw = cx = dx = 0
for i in range(len(F)):
    for j in range(i + 1, len(F)):
        s_ = np.sign(F.S[i] - F.S[j]) * np.sign(F.d_obs[i] - F.d_obs[j])
        if F.season_end_year[i] == F.season_end_year[j]: cw += s_ > 0; dw += s_ < 0
        else: cx += s_ > 0; dx += s_ < 0
def ter(g): return {k: {"n": int(len(h)), "mean_shortfall": round(float(h.d_obs.mean()), 3), "weighted_shortfall": round(float(np.average(h.d_obs, weights=h.base_kbox)), 3)} for k, h in g.groupby("tercile", observed=True)}
seas2 = {}; ci = di = 0; cm = dm = 0
for y in keep:
    s_ = F[F.season_end_year == y]; a = conc(s_.S, s_.d_obs); b = conc(s_.d_rma, s_.d_obs); cm += a["share"] * a["pairs"]; dm += a["pairs"]; ci += b["share"] * b["pairs"]; di += b["pairs"]
    seas2[f"{y-1}-{str(y)[2:]}"] = {"hurricanes": storm[y], "baseline_season": f"{prev_calm[y]-1}-{str(prev_calm[y])[2:]}", "max_county_wind": round(float(rule[y]), 1), "counties": int(len(s_)), "model": a["share"], "insurance": b["share"], "terciles": ter(s_)}
seas2["all_five"] = {"counties": int(len(F)), "pairs": int(dm), "model": round(cm / dm, 3), "insurance": round(ci / di, 3), "terciles": ter(F)}
cit["five_season_rule"] = {"rule": "season max county wind >= 33 m/s in a citrus county of the record; shortfall against the most recent season without such wind, net of the county trend", "seasons": keep,
    "max_wind_by_season": {int(y): round(float(v), 1) for y, v in rule.items()}, "n": int(len(F)), "within_season_pairs": {"share": round(cw / (cw + dw), 3), "pairs": int(cw + dw)},
    "cross_season_pairs": {"share": round(cx / (cx + dx), 3), "pairs": int(cx + dx)}, "spearman_70": round(float(spearmanr(F.S, F.d_obs).correlation), 3), "by_season": seas2}
F[["county", "county_code", "season_end_year", "d_obs", "S"]].rename(columns={"d_obs": "d_prod_obs", "S": "pred_S"}).to_csv(HERE / "citrus_within_season_70_2026-11-13.csv", index=False)
# UF/IFAS county reports: pairs within each storm (liability-weighted county S of AH_new_S/ufifas_county_event_vs_S.csv)
u = pd.read_csv(M / "AH_new_S/ufifas_county_event_vs_S.csv", dtype={"county_code": str}); cu = du = 0; ev = {}
for e, s_ in u.groupby("event"):
    a = conc(s_.S_val_weighted, s_.ratio); ev[e] = {"counties": int(len(s_)), "share": a["share"]}; cu += a["share"] * a["pairs"]; du += a["pairs"]
ev["all_five"] = {"counties": int(len(u)), "share": round(cu / du, 3), "pairs": int(du)}; out_uf = ev
# cotton and peanuts, pairs within each storm year (kept for the record, not in the paper)
CP = Y[Y.crop.isin(["COTTON", "PEANUTS"])]; cc_ = dd_ = 0
for y, s_ in CP.groupby("year"):
    if s_.dose.max() < 25: continue
    a = conc(s_.S, s_.d_prod); cc_ += a["share"] * a["pairs"]; dd_ += a["pairs"]
fc["cotton_peanuts_within_storm_year"] = {"share": round(cc_ / dd_, 3), "pairs": int(dd_)}
out = {"model": str(zn["version"]), "citrus": cit, "ufifas_within_storm": out_uf, "field_crops": fc}
json.dump(out, open(HERE / "production_record_checks_2026-11-12.json", "w"), indent=1); print(json.dumps(out, indent=1))
