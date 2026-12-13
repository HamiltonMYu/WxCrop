"""Weather-only drought hazard with the adopted structure, crop-free: Dz = (SPEI120+ + c*SPEI30+) * exp(c2 * z(zheat30)) with c, c2 from the crop fit; compare with D (SPEI-120 only) on USDM and RMA claim monotonicity; set tiers; store in npz."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata, spearmanr
HERE = Path(__file__).resolve().parent
P = json.load(open(HERE / "fit_D_season_spei120.json"))["params"]; c, c2 = P["flash_share_c"], P["heat_coef"]
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120", "spei30", "zheat30"]); d["date"] = pd.to_datetime(d.date); d = d[d.date >= "2004-01-01"]
hz = d.zheat30.fillna(0); mu, sd = float(hz[(d.spei120 > 0) | (d.spei30 > 0)].mean()), float(hz[(d.spei120 > 0) | (d.spei30 > 0)].std())
d["D"] = np.maximum(d.spei120.fillna(0), 0); d["Dz"] = (d.D + c * np.maximum(d.spei30.fillna(0), 0)) * np.exp(c2 * (hz - mu) / sd)
u = pd.read_csv(HERE / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u["dsci"] = u.D0 + u.D1 + u.D2 + u.D3 + u.D4; u["d2"] = u.D2 >= 50
m = u.merge(d, on=["county_code", "date"], how="inner")
def auc(s, y): ok = np.isfinite(s); s, y = s[ok], y[ok]; rk = rankdata(s); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(s) - n1)))
cg = pd.read_csv(HERE / "rma_drought_heat_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cm = cg[cg.month.isin([5, 6, 7, 8, 9, 10])].groupby(["county_code", "loss_ym"]).agg(pos=("pos", "max"), I=("I_dh", "sum")).reset_index()
d["loss_ym"] = d.date.dt.strftime("%Y-%m"); mon = d.groupby(["county_code", "loss_ym"])[["D", "Dz"]].max().reset_index(); cm = cm.merge(mon, on=["county_code", "loss_ym"], how="left").fillna(0)
out = {}
for k in ("D", "Dz"):
    q = pd.qcut(cm[k].rank(method="first"), 5, labels=False); out[k] = {"usdm_D2_auc": round(auc(m[k].values, m.d2.values), 3), "spearman_dsci": round(float(spearmanr(m[k], m.dsci, nan_policy="omit")[0]), 3), "rma_claim_auc_growing_months": round(auc(cm[k].values, cm.pos.values.astype(bool)), 3), "rma_claim_by_quintile": cm.groupby(q).pos.mean().round(3).tolist(), "rma_big_claim_auc": round(auc(cm[k].values, (cm.I > 1e5).values), 3)}
    print(k, out[k])
bins = [-1e-9, 0.5, 1.0, 1.5, 2.0, 3.0, 100]; cm["bin"] = pd.cut(cm.Dz, bins); tab = cm.groupby("bin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_big=("I", lambda x: (x > 1e5).mean())).round(3); print("RMA claim rate by Dz bin (growing months):"); print(tab.to_string())
m["bin"] = pd.cut(m.Dz, bins); tu = m.groupby("bin", observed=True).agg(n=("d2", "size"), p_D2plus=("d2", "mean")).round(3); print("USDM D2+ by Dz bin:"); print(tu.to_string())
out["tiers_Dz"] = {"elevated": 0.5, "likely": 1.0, "severe": 2.0}; out["z_stats_heat_daily"] = [mu, sd]; out["rma_table"] = tab.reset_index().assign(bin=lambda x: x.bin.astype(str)).to_dict("records"); out["usdm_table"] = tu.reset_index().assign(bin=lambda x: x.bin.astype(str)).to_dict("records")
z = dict(np.load(HERE / "daily_drought_2004_2026.npz", allow_pickle=True)); cs = [str(x) for x in z["counties"]]; dn = pd.to_datetime(z["dates"]); Dz = np.zeros(z["D"].shape, "float32"); didx = {t: i for i, t in enumerate(dn)}; cidx = {x: i for i, x in enumerate(cs)}
dd = d[d.date.isin(didx)]; Dz[dd.date.map(didx).values, dd.county_code.map(cidx).values] = dd.Dz.values; z["Dz"] = Dz; np.savez_compressed(HERE / "daily_drought_2004_2026.npz", **z)
PP = json.load(open(HERE / "fit_D_season_spei120.json")); PP["gate"] = {"index": "Dz = (SPEI120+ + c*SPEI30+) * exp(c2 z_heat30): weather-only slow+flash deficit with heat amplification (crop-free)", **out}; json.dump(PP, open(HERE / "fit_D_season_spei120.json", "w"), indent=1, default=float); print("DONE")
