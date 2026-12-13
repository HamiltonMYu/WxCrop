#!/usr/bin/env python3
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd, torch
from scipy.stats import spearmanr
torch.set_default_dtype(torch.float64)
HERE = Path(__file__).resolve().parent; M = HERE.parent
panel = pd.read_csv(M / "E_multisource/nass_citrus_county_panel/county_all_citrus_production_panel_1999_2025.csv")
dose = pd.read_csv(M / "C_censored_rma/pilot_v2/county_month_wind_dose.csv", dtype={"county_code": str})
wx = pd.read_csv("/path/to/WxCrop/research/ipwt_daily/monthly_county_grade_2026_10_01/monthly_weather.csv", dtype={"county_code": str}).rename(columns={"loss_month": "loss_ym"})
# county name -> code via the wind dose table (has both)
storm = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str})
name2code = {n.replace(" ", "").replace(".", ""): c for n, c in storm[["county", "county_code"]].drop_duplicates().values}
name2code.update({"StLucie": name2code.get("StLucie", name2code.get("StLucie")), "IndianRiver": name2code.get("IndianRiver"), "PalmBeach": name2code.get("PalmBeach"), "DeSoto": name2code.get("DeSoto")})
panel["county_code"] = panel.county.map(name2code)
panel = panel[panel.county_code.notna() & panel.log_change_vs_prev.notna()].copy()
# season exposure window Aug-Nov of season_end_year-1
def window(y): return [f"{y-1}-{m:02d}" for m in (8, 9, 10, 11)]
rows = []
for r in panel.itertuples():
    win = window(int(r.season_end_year))
    d = dose[(dose.county_code == r.county_code) & dose.loss_ym.isin(win)]
    w = wx[(wx.county_code == r.county_code) & wx.loss_ym.isin(win)]
    if len(w) < 4: continue
    rows.append({"county": r.county, "county_code": r.county_code, "season_end_year": int(r.season_end_year), "y": r.log_change_vs_prev, "prev_kbox": r.prev_all_citrus_kbox,
                 "w_h_p90": float(d.w_h_p90.max()) if len(d) else 0.0, "r_max": float(w.r_max.max()), "h_max": float(w.h_max.max()), "hurricane_season": r.hurricane_season})
D = pd.DataFrame(rows)
# de-trend: county median log change over non-TC seasons
calm = D[D.w_h_p90 < 25].groupby("county").y.median().rename("trend")
D = D.merge(calm, on="county", how="left"); D["trend"] = D.trend.fillna(D.y.median()); D["y_adj"] = D.y - D.trend
clim = {"r_max": float(wx.r_max.quantile(.5)), "h_max": float(wx.h_max.quantile(.5))}
TAU = {"w_h_p90": 25.0, **clim}; SCALE = {"w_h_p90": 25.0, "r_max": float(wx.r_max.quantile(.99) - clim["r_max"]), "h_max": float(wx.h_max.quantile(.99) - clim["h_max"])}
HAZ = ["w_h_p90", "r_max", "h_max"]
def feats(df):
    return torch.tensor(np.stack([np.maximum(0, df[h].values - TAU[h]) / SCALE[h] for h in HAZ], axis=1))
def fit(df):
    X = feats(df); y = torch.tensor(df.y_adj.values); wgt = torch.tensor(df.prev_kbox.values / df.prev_kbox.mean())
    P = {"log_theta": torch.full((3,), math.log(0.3), requires_grad=True), "c": torch.zeros(1, requires_grad=True)}
    def pred(P, X):
        g = 1 + 3 * torch.sigmoid(P["c"]); s = X.clone(); s[:, 0] = torch.pow(s[:, 0] + 1e-12, g[0]) * (s[:, 0] > 0)
        d = 1 - torch.exp(-(torch.exp(P["log_theta"])[None, :] * s).sum(1)); return torch.log(torch.clamp(1 - d, 1e-3, 1))
    opt = torch.optim.LBFGS(list(P.values()), lr=1, max_iter=300, line_search_fn="strong_wolfe")
    def closure():
        opt.zero_grad(); loss = (wgt * (y - pred(P, X)) ** 2).sum(); loss.backward(); return loss
    opt.step(closure)
    return {k: v.detach() for k, v in P.items()}, pred
out = []
for yr in sorted(D.season_end_year.unique()):
    tr, te = D[D.season_end_year != yr], D[D.season_end_year == yr].copy()
    P, pred = fit(tr)
    with torch.no_grad(): te["y_pred_adj"] = pred(P, feats(te)).numpy()
    te["d_prod_pred"] = 1 - np.exp(te.y_pred_adj); te["d_prod_obs"] = np.clip(1 - np.exp(te.y_adj), -1, 1)
    out.append(te)
R = pd.concat(out); R.to_csv(HERE / "county_season_predictions.csv", index=False)
Pf, predf = fit(D)
params = {"theta": dict(zip(HAZ, torch.exp(Pf["log_theta"]).numpy().round(4).tolist())), "gamma_w": float((1 + 3 * torch.sigmoid(Pf["c"])).item()), "tau": TAU, "scale": SCALE}
hs = R[R.hurricane_season.notna()]
by_season = hs.groupby("season_end_year").apply(lambda g: pd.Series({"n": len(g), "spearman_obs_pred": spearmanr(g.d_prod_obs, g.d_prod_pred).correlation if len(g) > 3 else np.nan,
    "obs_weighted_d": float(np.average(g.d_prod_obs, weights=g.prev_kbox)), "pred_weighted_d": float(np.average(g.d_prod_pred, weights=g.prev_kbox))})).round(3)
allsp = spearmanr(R.d_prod_obs, R.d_prod_pred).correlation
# cross-source: RMA-implied citrus d for storm months (from C cells) vs production-track observed d
cells = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", dtype={"county_code": str, "commodity_code": str, "plan_code": str})
ind = pd.read_csv(M / "C_censored_rma/indemnity_by_cause_loss_month.csv.gz", dtype={"county_code": str, "commodity_code": str, "plan_code": str, "cause_code": str, "loss_ym": str}).dropna(subset=["loss_ym"])
CIT = ["0201","0202","0203","0227","0245","0246","0247","0248","0249","0251","0252","0309","1302"]
LEV = np.array([.5,.55,.6,.65,.7,.75,.8,.85]); LC = [f"L_cov_{c:.2f}" for c in LEV]
def invert(W, lc):
    lo, hi = np.zeros(len(lc)), np.ones(len(lc))
    for _ in range(60):
        mid = (lo + hi) / 2; f = (W * np.maximum(0, mid[:, None] - (1 - LEV)) / LEV).sum(1); hi = np.where(f >= lc, mid, hi); lo = np.where(f < lc, mid, lo)
    d = (lo + hi) / 2; d[lc <= 0] = 0; return d
cmp = []
for yr in sorted(hs.season_end_year.unique()):
    win = window(yr); cy = cells[(cells.commodity_year == yr) & cells.commodity_code.isin(CIT)]
    L = cy.groupby("county_code").agg(liability=("liability", "sum"), **{c: (c, "sum") for c in LC}).reset_index()
    I = ind[(ind.commodity_year == yr) & ind.commodity_code.isin(CIT) & ind.loss_ym.isin(win) & ind.cause_code.isin(["92","47","46","61","31","51"])].groupby("county_code").indemnity_usd.sum().rename("I").reset_index()
    L = L.merge(I, on="county_code", how="left").fillna({"I": 0}); W = L[LC].values / L.liability.values[:, None]
    L["d_rma"] = invert(W, np.clip(L.I / L.liability, 0, 1)); L["season_end_year"] = yr
    cmp.append(L[["county_code", "season_end_year", "liability", "I", "d_rma"]])
C = pd.concat(cmp).merge(hs[["county_code", "season_end_year", "county", "d_prod_obs", "d_prod_pred", "prev_kbox", "w_h_p90"]], on=["county_code", "season_end_year"], how="inner")
C.to_csv(HERE / "cross_source_d_rma_vs_d_prod.csv", index=False)
pos = C[C.I > 0]
summary = {"rows": int(len(D)), "seasons": sorted(D.season_end_year.unique().tolist()), "params_full": params, "spearman_all_rows": float(allsp),
           "hurricane_seasons": by_season.to_dict(orient="index"),
           "cross_source": {"county_seasons_with_both": int(len(C)), "with_positive_rma": int(len(pos)),
                            "spearman_d_rma_vs_d_prod_obs_positive": float(spearmanr(pos.d_rma, pos.d_prod_obs).correlation) if len(pos) > 3 else None,
                            "spearman_d_rma_vs_d_prod_obs_all": float(spearmanr(C.d_rma, C.d_prod_obs).correlation),
                            "median_d_rma_over_d_prod_obs_positive": float((pos.d_rma / pos.d_prod_obs.clip(lower=0.02)).median()) if len(pos) else None,
                            "by_season": C.groupby("season_end_year").apply(lambda g: pd.Series({"n": len(g), "n_pos": int((g.I > 0).sum()), "spearman": spearmanr(g.d_rma, g.d_prod_obs).correlation if len(g) > 3 else np.nan,
                                                                                                  "mean_d_rma": g.d_rma.mean(), "mean_d_prod_obs": g.d_prod_obs.mean()})).round(3).to_dict(orient="index")}}
json.dump(summary, open(HERE / "summary.json", "w"), indent=2, default=float)
print(json.dumps(summary, indent=1, default=float))
print(C.sort_values(["season_end_year", "prev_kbox"], ascending=[True, False]).groupby("season_end_year").head(6)[["season_end_year", "county", "w_h_p90", "d_prod_obs", "d_prod_pred", "d_rma", "I"]].round(2).to_string(index=False))
