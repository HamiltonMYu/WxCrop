"""Season-level gate v2: quantile tiers on Dz_season (field-crop insured county-seasons), running season-to-date Dz_season stored in the daily npz; slow deficit kept as the USDM-comparable companion."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata
HERE = Path(__file__).resolve().parent
PP = json.load(open(HERE / "fit_D_season_spei120.json")); P = PP["params"]; c, c2 = P["flash_share_c"], P["heat_coef"]; mu, sd = PP["gate_season"]["heat_z_stats_season"]
S = pd.read_csv(HERE / "county_season_Dz.csv", dtype={"county_code": str}); S["county_code"] = S.county_code.str.zfill(3)
cg = pd.read_csv(HERE / "rma_drought_heat_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); fc = cg[cg.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])]
rs = fc.groupby(["county_code", "year"]).agg(pos=("pos", "max"), I=("I_dh", "sum"), L=("liability", "sum")).reset_index(); rs["year"] = rs.year.astype(int); rs["big"] = rs.I > 1e5; rs["lc"] = rs.I / rs.L
r = S.merge(rs, on=["county_code", "year"]); r = r[r.year <= 2024]
u = pd.read_csv(HERE / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u = u[u.date.dt.month.between(4, 9)]; u["year"] = u.date.dt.year; us = u.groupby(["county_code", "year"]).agg(wk_d2=("D2", lambda x: float((x >= 50).mean()))).reset_index(); m = S.merge(us, on=["county_code", "year"])
qs = r.Dz_season.quantile([0.25, 0.5, 0.75, 0.9]).values; bins = [-1e-9] + list(qs) + [100]; r["bin"] = pd.cut(r.Dz_season, bins); m["bin"] = pd.cut(m.Dz_season, bins)
tab = r.groupby("bin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_big=("big", "mean"), mean_loss_cost=("lc", "mean")).round(3).join(m.groupby("bin", observed=True).agg(p_usdm_quarter_weeks_D2=("wk_d2", lambda x: float((x >= 0.25).mean()))).round(2)); print("quantile tiers (p25/p50/p75/p90 of insured field-crop county-seasons):", qs.round(2)); print(tab.to_string())
tiers = {"elevated": float(qs[1]), "likely": float(qs[2]), "severe": float(qs[3])}
z = dict(np.load(HERE / "daily_drought_2004_2026.npz", allow_pickle=True)); dn = pd.to_datetime(z["dates"]); cs = [str(x) for x in z["counties"]]
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120", "spei30", "zheat30"]); d["date"] = pd.to_datetime(d.date); d = d[d.date >= "2004-01-01"]; didx = {t: i for i, t in enumerate(dn)}; cidx = {x: i for i, x in enumerate(cs)}; ti, ci = d.date.map(didx).values, d.county_code.map(cidx).values
s120 = np.zeros(z["D"].shape, "float32"); s120[ti, ci] = np.maximum(d.spei120.fillna(0), 0).values; s30 = np.zeros_like(s120); s30[ti, ci] = np.maximum(d.spei30.fillna(0), 0).values; hh = np.zeros_like(s120); hh[ti, ci] = d.zheat30.fillna(0).values
yrs = dn.year.values; ins = dn.month.isin([4, 5, 6, 7, 8, 9]); fl = dn.month.isin([6, 7, 8, 9]); Dzs = np.zeros_like(s120); slow = np.zeros_like(s120)
for y in np.unique(yrs):
    idx = np.where((yrs == y) & ins)[0]
    if len(idx) == 0: continue
    run = np.cumsum(s120[idx], axis=0) / np.arange(1, len(idx) + 1)[:, None]; f = np.maximum.accumulate(np.where(fl[idx, None], s30[idx], 0), axis=0); h = np.maximum.accumulate(np.where(fl[idx, None], hh[idx], 0), axis=0)
    Dzs[idx] = (run + c * f) * np.exp(c2 * (h - mu) / sd); slow[idx] = run; off = np.where((yrs == y) & ~ins & (dn.month > 9))[0]
    if len(off): Dzs[off] = Dzs[idx[-1]]; slow[off] = run[-1]
z["Dz_season"] = Dzs; z["slow_season"] = slow; np.savez_compressed(HERE / "daily_drought_2004_2026.npz", **z)
PP["gate_season"]["tiers_Dz_season"] = tiers; PP["gate_season"]["quantile_table"] = tab.reset_index().assign(bin=lambda x: x.bin.astype(str)).to_dict("records"); json.dump(PP, open(HERE / "fit_D_season_spei120.json", "w"), indent=1, default=float); print("tiers", {k: round(v, 2) for k, v in tiers.items()}, "DONE")
