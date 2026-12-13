"""Season-level drought gate: Dz_season = (mean_{Apr..Sep so far} SPEI120+ + 0.75 * max_{Jun..Sep so far} SPEI30+) * exp(0.116 z heat30 max). Evaluate at season end vs USDM season (mean DSCI, share of weeks D2+>=50%) and RMA season claims (county x crop-year, any field-crop drought/heat claim). Compare with month-level gate."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata, spearmanr
HERE = Path(__file__).resolve().parent
P = json.load(open(HERE / "fit_D_season_spei120.json"))["params"]; c, c2 = P["flash_share_c"], P["heat_coef"]
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120", "spei30", "zheat30"]); d["date"] = pd.to_datetime(d.date); d = d[(d.date >= "2004-01-01")].sort_values(["county_code", "date"]).reset_index(drop=True); d["year"] = d.date.dt.year; d["mon"] = d.date.dt.month
d["s120"] = np.maximum(d.spei120.fillna(0), 0); d["s30"] = np.maximum(d.spei30.fillna(0), 0); d["h"] = d.zheat30.fillna(0)
g = d[d.mon.between(4, 9)].groupby(["county_code", "year"]); fl = d[d.mon.between(6, 9)].groupby(["county_code", "year"])
S = g.s120.mean().rename("slow").reset_index().merge(fl.s30.max().rename("flash").reset_index(), how="left").merge(fl.h.max().rename("heat").reset_index(), how="left").fillna(0)
mu, sd = S.heat.mean(), S.heat.std(); S["Dz_season"] = (S.slow + c * S.flash) * np.exp(c2 * (S.heat - mu) / sd); S["slow_only"] = S.slow
u = pd.read_csv(HERE / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u = u[u.date.dt.month.between(4, 9)]; u["year"] = u.date.dt.year; u["dsci"] = u.D0 + u.D1 + u.D2 + u.D3 + u.D4
us = u.groupby(["county_code", "year"]).agg(dsci=("dsci", "mean"), wk_d2=("D2", lambda x: float((x >= 50).mean()))).reset_index(); us["usdm_drought_season"] = us.wk_d2 >= 0.25
cg = pd.read_csv(HERE / "rma_drought_heat_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); fc = cg[cg.group.isin(["peanut", "cotton", "grain_oilseed", "tobacco"])]
rs = fc.groupby(["county_code", "year"]).agg(pos=("pos", "max"), I=("I_dh", "sum"), L=("liability", "sum")).reset_index(); rs["big"] = rs.I > 1e5; rs["year"] = rs.year.astype(int)
m = S.merge(us, on=["county_code", "year"], how="inner"); r = S.merge(rs, on=["county_code", "year"], how="inner"); r = r[(r.year <= 2024)]
def auc(s, y): rk = rankdata(s); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(s) - n1)))
out = {}
for k in ("Dz_season", "slow_only"):
    out[k] = {"usdm_season_auc_D2_quarter_of_weeks": round(auc(m[k].values, m.usdm_drought_season.values), 3), "spearman_dsci_season": round(float(spearmanr(m[k], m.dsci)[0]), 3), "rma_fieldcrop_season_claim_auc": round(auc(r[k].values, r.pos.values.astype(bool)), 3), "rma_big_claim_auc": round(auc(r[k].values, r.big.values), 3), "n_usdm": int(len(m)), "n_rma": int(len(r))}
    q = pd.qcut(r[k].rank(method="first"), 5, labels=False); out[k]["rma_claim_by_quintile"] = r.groupby(q).pos.mean().round(3).tolist(); print(k, out[k])
bins = [-1e-9, 0.25, 0.5, 0.75, 1.0, 1.5, 100]; r["bin"] = pd.cut(r.Dz_season, bins); m["bin"] = pd.cut(m.Dz_season, bins)
tab = r.groupby("bin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_big=("big", "mean")).round(3).join(m.groupby("bin", observed=True).agg(n_usdm=("usdm_drought_season", "size"), p_usdm_drought=("usdm_drought_season", "mean"), dsci=("dsci", "mean")).round(2)); print(tab.to_string())
out["tiers_Dz_season"] = {"elevated": 0.25, "likely": 0.5, "severe": 1.0}; out["heat_z_stats_season"] = [float(mu), float(sd)]; out["table"] = tab.reset_index().assign(bin=lambda x: x.bin.astype(str)).to_dict("records")
PP = json.load(open(HERE / "fit_D_season_spei120.json")); PP["gate_season"] = out; json.dump(PP, open(HERE / "fit_D_season_spei120.json", "w"), indent=1, default=float); S.to_csv(HERE / "county_season_Dz.csv", index=False); print("DONE")
