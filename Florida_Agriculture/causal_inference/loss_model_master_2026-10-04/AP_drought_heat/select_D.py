"""Drought/heat hazard form selection by crop-free labels (USDM county-week % area >= D2 / DSCI), then RMA claim monotonicity. Candidates per policy.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent
d = pd.read_csv(HERE / "county_daily_2003_2026.csv.gz", dtype={"county_code": str}); d["date"] = pd.to_datetime(d.date); d = d.sort_values(["county_code", "date"]).reset_index(drop=True)
d["def"] = np.maximum(d.PET - d.P, 0); d["bal"] = d.P - d.PET
feat = {}
for W in (30, 60, 90):
    g = d.groupby("county_code")
    d[f"def{W}"] = g["def"].transform(lambda s: s.rolling(W, min_periods=int(W * 0.9)).sum()); d[f"bal{W}"] = g["bal"].transform(lambda s: s.rolling(W, min_periods=int(W * 0.9)).sum()); d[f"P{W}"] = g["P"].transform(lambda s: s.rolling(W, min_periods=int(W * 0.9)).sum())
    d[f"dd32_{W}"] = g["dd32"].transform(lambda s: s.rolling(W, min_periods=int(W * 0.9)).sum()); d[f"vpd{W}"] = g["VPD"].transform(lambda s: s.rolling(W, min_periods=int(W * 0.9)).mean())
# standardize by county x calendar month, climatology 2004-2024
d["mon"] = d.date.dt.month; base = d[(d.date.dt.year >= 2004) & (d.date.dt.year <= 2024)]
def zcol(col):
    cl = base.groupby(["county_code", "mon"])[col].agg(["mean", "std"]); key = pd.MultiIndex.from_arrays([d.county_code, d.mon]); mu = cl["mean"].reindex(key).values; sd = cl["std"].reindex(key).values; return (d[col].values - mu) / np.where(sd > 0, sd, np.nan)
for W in (30, 60, 90):
    d[f"zdef{W}"] = zcol(f"def{W}"); d[f"spei{W}"] = -zcol(f"bal{W}"); d[f"spi{W}"] = -zcol(f"P{W}"); d[f"zheat{W}"] = zcol(f"dd32_{W}"); d[f"zvpd{W}"] = zcol(f"vpd{W}")
CANDS = {}
for W in (30, 60, 90):
    CANDS[f"zdef{W}"] = np.maximum(d[f"zdef{W}"], 0); CANDS[f"spei{W}"] = np.maximum(d[f"spei{W}"], 0); CANDS[f"spi{W}"] = np.maximum(d[f"spi{W}"], 0)
    CANDS[f"zdef{W}_x_heat"] = np.maximum(d[f"zdef{W}"], 0) * np.exp(0.3 * d[f"zheat{W}"].fillna(0)); CANDS[f"zdef{W}_x_vpd"] = np.maximum(d[f"zdef{W}"], 0) * np.exp(0.3 * d[f"zvpd{W}"].fillna(0)); CANDS[f"zdef{W}_plus_heat"] = np.maximum(d[f"zdef{W}"], 0) + 0.5 * np.maximum(d[f"zheat{W}"].fillna(0), 0)
    CANDS[f"heat{W}_only"] = np.maximum(d[f"zheat{W}"].fillna(0), 0)
for k, v in CANDS.items(): d[k] = v
d.to_csv(HERE / "county_daily_features.csv.gz", index=False)
# ---- USDM weekly labels: % area >= D2 and DSCI, match by valid-start week
u = pd.read_csv(HERE / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u["dsci"] = u.D0 + u.D1 + u.D2 + u.D3 + u.D4; u["d2"] = u.D2 >= 50
m = u[(u.date >= "2004-01-01") & (u.date <= "2026-03-31")].merge(d[["county_code", "date"] + list(CANDS)], on=["county_code", "date"], how="inner"); print("USDM county-weeks matched:", len(m), "D2+ (>=50%% area) share %.3f" % m.d2.mean())
def auc(s, y): ok = np.isfinite(s); s, y = s[ok], y[ok]; rk = rankdata(s); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(s) - n1)))
res = {}
for k in CANDS:
    res[k] = {"usdm_D2_auc": round(auc(m[k].values, m.d2.values), 3), "spearman_dsci": round(float(spearmanr(m[k], m.dsci, nan_policy="omit")[0]), 3)}
# ---- RMA claim monotonicity (county x month, drought/heat cause)
cg = pd.read_csv(HERE / "rma_drought_heat_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3)
cm = cg.groupby(["county_code", "loss_ym"]).agg(pos=("pos", "max"), I=("I_dh", "sum")).reset_index(); d["loss_ym"] = d.date.dt.strftime("%Y-%m")
mon = d.groupby(["county_code", "loss_ym"])[list(CANDS)].max().reset_index(); cm = cm.merge(mon, on=["county_code", "loss_ym"], how="left")
for k in CANDS:
    x = cm[k].fillna(0); q = pd.qcut(x.rank(method="first"), 5, labels=False); tab = cm.groupby(q).pos.mean().round(3).tolist(); res[k]["rma_claim_by_quintile"] = tab; res[k]["rma_claim_auc"] = round(auc(x.values, cm.pos.values.astype(bool)), 3)
R = pd.DataFrame(res).T.sort_values("usdm_D2_auc", ascending=False); print(R.to_string()); json.dump(res, open(HERE / "select_D_results.json", "w"), indent=1, default=float); print("DONE")
