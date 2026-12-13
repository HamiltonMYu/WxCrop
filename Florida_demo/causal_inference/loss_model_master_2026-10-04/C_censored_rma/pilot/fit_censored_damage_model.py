#!/usr/bin/env python3
"""Censored damage-fraction model on RMA county x commodity x plan x calendar-month units (policy.json).
Local CPU only. Outputs: universe.csv.gz, predictions.csv.gz, fold_metrics.csv, calibration.csv, summary.json, params_full.json
"""
from __future__ import annotations
import json, time, math
from pathlib import Path
import numpy as np, pandas as pd, torch
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score
from sklearn.linear_model import TweedieRegressor

torch.set_default_dtype(torch.float64)
HERE = Path(__file__).resolve().parent
C = HERE.parent
R = C.parent / "_inputs/monthly_county_grade_2026_10_01"   # monthly_weather.csv, dataset.csv (copied from the NASA-Graph-Agent research tree, 2026-10-19)
POLICY = json.load(open(HERE / "policy.json"))
GROUPS = {"citrus": ["0201","0202","0203","0227","0245","0246","0247","0248","0249","0251","0252","0309","1302"], "sugarcane": ["0038"],
          "peanut": ["0075"], "cotton": ["0021"], "grain_oilseed": ["0011","0016","0018","0041","0051","0081"], "tobacco": ["0229"],
          "vegetable": ["0044","0072","0083","0084","0086","0105","0132"], "other_fruit": ["0012","0019"]}
GLIST = list(GROUPS); GMAP = {c: g for g, cs in GROUPS.items() for c in cs}
WEATHER_CAUSES = {"92", "47", "46", "31", "51", "61", "63", "64"}  # 47 Hurricane / 46 Tropical Storm are the post-2024 RMA codes
HURR_CAUSES = {"92", "47", "46"}
HAZ = ["w_max", "r_max", "h_max", "d_hours"]
LEVELS = np.array([0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85])
LCOLS = [f"L_cov_{c:.2f}" for c in LEVELS]
KEY = ["county_code", "commodity_code", "plan_code"]
LAMBDA = 1.0
GH_X, GH_W = np.polynomial.hermite.hermgauss(40)

# ----------------------------------------------------------------------------- data
def cutoffs(ind: pd.DataFrame) -> dict:
    out = {}
    ind = ind.assign(off=ind.loss_ym.str[:4].astype(int) - ind.commodity_year, m=ind.loss_ym.str[5:].astype(int))
    for g, d in ind.groupby("group"):
        score = lambda c: (d.indemnity_usd * (((d.m >= c) & (d.off == -1)) | ((d.m < c) & (d.off == 0)))).sum()
        out[g] = int(max(range(1, 14), key=score))
    return out

def build_universe() -> tuple[pd.DataFrame, dict]:
    cells = pd.read_csv(C / "insurance_cells_liability_by_coverage_level.csv.gz", dtype={k: str for k in KEY})
    ind = pd.read_csv(C / "indemnity_by_cause_loss_month.csv.gz", dtype={**{k: str for k in KEY}, "cause_code": str, "loss_ym": str}).dropna(subset=["loss_ym"])
    cells["group"] = cells.commodity_code.map(GMAP); ind["group"] = ind.commodity_code.map(GMAP)
    assert cells.group.notna().all() and ind.group.notna().all()
    cut = cutoffs(ind)
    keys = cells[KEY + ["group"]].drop_duplicates()
    months = pd.period_range("2004-01", "2024-12", freq="M")
    uni = keys.merge(pd.DataFrame({"loss_ym": [str(p) for p in months]}), how="cross")
    uni["year"] = uni.loss_ym.str[:4].astype(int); uni["month"] = uni.loss_ym.str[5:].astype(int)
    uni["commodity_year"] = uni.year + (uni.month >= uni.group.map(cut)).astype(int)
    cellcols = KEY + ["commodity_year", "liability"] + LCOLS
    uni = uni.merge(cells[cellcols], on=KEY + ["commodity_year"], how="left")
    # weather-cause outcome aggregated per key x loss month (recorded commodity year may differ from mapped)
    w = ind[ind.cause_code.isin(WEATHER_CAUSES)]
    agg = w.groupby(KEY + ["loss_ym"]).agg(I_weather=("indemnity_usd", "sum"),
                                          I_hurricane=("indemnity_usd", lambda s: s[w.loc[s.index, "cause_code"].isin(HURR_CAUSES)].sum()),
                                          rec_year=("commodity_year", "max")).reset_index()
    uni = uni.merge(agg, on=KEY + ["loss_ym"], how="outer", indicator=True)
    added = uni._merge.eq("right_only").sum()
    # rows from payouts outside universe or with no mapped cell: use recorded cell's liability / mix
    need = uni.liability.isna() & uni.rec_year.notna()
    if need.any():
        fill = uni.loc[need, KEY + ["rec_year"]].rename(columns={"rec_year": "commodity_year"}).merge(cells[cellcols], on=KEY + ["commodity_year"], how="left")
        for c in ["commodity_year", "liability"] + LCOLS: uni.loc[need, c] = fill[c].values
        uni.loc[need, "group"] = uni.loc[need, "commodity_code"].map(GMAP)
        uni.loc[need, "year"] = uni.loc[need, "loss_ym"].str[:4].astype(int); uni.loc[need, "month"] = uni.loc[need, "loss_ym"].str[5:].astype(int)
    uni = uni[uni.liability.notna() & (uni.liability > 0)].copy()
    uni[["I_weather", "I_hurricane"]] = uni[["I_weather", "I_hurricane"]].fillna(0.0)
    uni["LC"] = uni.I_weather / uni.liability; uni["LC_h"] = uni.I_hurricane / uni.liability
    # coverage mixture, censor threshold, inverted d_obs
    W = uni[LCOLS].values / uni.liability.values[:, None]
    uni["censor_c"] = 1 - np.array([LEVELS[row >= 0.05].max() if (row >= 0.05).any() else LEVELS[row.argmax()] for row in W])
    uni["d_obs"] = invert_lc(W, np.clip(uni.LC.values, 0, 1)); uni["d_obs_h"] = invert_lc(W, np.clip(uni.LC_h.values, 0, 1))
    # weather
    wx = pd.read_csv(R / "monthly_weather.csv", dtype={"county_code": str}).rename(columns={"loss_month": "loss_ym"})[["loss_ym", "county_code"] + HAZ + ["r_sum"]]
    uni = uni.merge(wx, on=["loss_ym", "county_code"], how="left")
    miss = uni[HAZ].isna().any(axis=1)
    # storm-catalogue month flag
    ds = pd.read_csv(R / "dataset.csv", dtype={"county_code": str}, usecols=["county_code", "year", "month", "month_group"])
    ds["storm_month"] = ds.month_group.ne("no_catalogue_storm_month")
    uni = uni.merge(ds[["county_code", "year", "month", "storm_month"]], on=["county_code", "year", "month"], how="left")
    uni["storm_month"] = uni.storm_month.fillna(False).astype(bool)
    info = {"cutoff_month_by_group": cut, "rows_total": int(len(uni)), "rows_added_from_payouts_outside_mapped_universe": int(added),
            "rows_missing_weather_dropped": int(miss.sum()), "usd_missing_weather_dropped": float(uni.loc[miss, "I_weather"].sum()),
            "positive_weather_rows": int((uni.I_weather > 0).sum()), "positive_hurricane_rows": int((uni.I_hurricane > 0).sum()),
            "total_weather_usd": float(uni.I_weather.sum()), "total_hurricane_usd": float(uni.I_hurricane.sum()),
            "lc_above_1_rows": int((uni.LC > 1).sum()), "storm_month_rows": int(uni.storm_month.sum())}
    uni = uni[~miss].reset_index(drop=True)
    return uni, info

def lc_of_d(d: np.ndarray, W: np.ndarray) -> np.ndarray:
    """d: (...,) or (n,q); W: (n,8). Returns LC with same shape as d."""
    ded = 1 - LEVELS
    if d.ndim == 1:
        return (W * np.maximum(0.0, d[:, None] - ded) / LEVELS).sum(axis=1)
    return (W[:, None, :] * np.maximum(0.0, d[:, :, None] - ded) / LEVELS).sum(axis=2)

def invert_lc(W: np.ndarray, lc: np.ndarray) -> np.ndarray:
    lo, hi = np.zeros(len(lc)), np.ones(len(lc))
    for _ in range(60):
        mid = 0.5 * (lo + hi); f = lc_of_d(mid, W)
        hi = np.where(f >= lc, mid, hi); lo = np.where(f < lc, mid, lo)
    d = 0.5 * (lo + hi); d[lc <= 0] = 0.0
    return d

# ----------------------------------------------------------------------------- model
class DamageModel:
    def __init__(self, clim: dict, censored: bool):
        self.clim, self.censored = clim, censored
        self.p50 = torch.tensor([clim[h]["p50"] for h in HAZ]); self.p95 = torch.tensor([clim[h]["p95"] for h in HAZ])
        self.scale = torch.tensor([clim[h]["p99"] - clim[h]["p50"] for h in HAZ])
    def init_params(self):
        return {"a": torch.zeros(4, requires_grad=True), "log_theta": torch.full((4,), math.log(0.3), requires_grad=True),
                "delta": torch.zeros((len(GLIST), 4), requires_grad=True), "log_sigma": torch.tensor(math.log(0.15), requires_grad=True)}
    def mu(self, P, X, G):
        tau = self.p50 + (self.p95 - self.p50) * torch.sigmoid(P["a"])
        s = torch.relu(X - tau) / self.scale
        theta = torch.exp(P["log_theta"])[None, :] * torch.exp(P["delta"])[G]
        return 1 - torch.exp(-(theta * s).sum(dim=1))
    def nll(self, P, X, G, d_obs, pos, cstar):
        mu = self.mu(P, X, G); sigma = torch.exp(P["log_sigma"])
        z_pos = (d_obs - mu) / sigma
        ll_pos = -0.5 * z_pos**2 - torch.log(sigma) - 0.5 * math.log(2 * math.pi)
        if self.censored:
            ll_zero = torch.special.log_ndtr((cstar - mu) / sigma)
        else:
            ll_zero = -0.5 * ((0.0 - mu) / sigma) ** 2 - torch.log(sigma) - 0.5 * math.log(2 * math.pi)
        ll = torch.where(pos, ll_pos, ll_zero).sum()
        return -ll + LAMBDA * (P["delta"] ** 2).sum()
    def fit(self, df: pd.DataFrame, dcol: str, poscol: str):
        X = torch.tensor(df[HAZ].values); G = torch.tensor(df.gidx.values); d = torch.tensor(df[dcol].values)
        pos = torch.tensor(df[poscol].values.astype(bool)); cs = torch.tensor(df.censor_c.values)
        P = self.init_params(); opt = torch.optim.LBFGS(list(P.values()), lr=1, max_iter=400, tolerance_grad=1e-7, tolerance_change=1e-10, history_size=50, line_search_fn="strong_wolfe")
        def closure():
            opt.zero_grad(); loss = self.nll(P, X, G, d, pos, cs); loss.backward(); return loss
        opt.step(closure)
        with torch.no_grad(): final = self.nll(P, X, G, d, pos, cs).item()
        self.P = {k: v.detach().clone() for k, v in P.items()}; self.final_nll = final
        return self
    def predict(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        with torch.no_grad():
            mu = self.mu(self.P, torch.tensor(df[HAZ].values), torch.tensor(df.gidx.values)).numpy(); sigma = math.exp(self.P["log_sigma"].item())
        W = df[LCOLS].values / df.liability.values[:, None]
        dstar = np.clip(mu[:, None] + sigma * math.sqrt(2) * GH_X[None, :], 0, 1)          # (n,40)
        elc = (lc_of_d(dstar, W) * (GH_W / math.sqrt(math.pi))[None, :]).sum(axis=1)
        return elc, mu
    def params_json(self):
        tau = (self.p50 + (self.p95 - self.p50) * torch.sigmoid(self.P["a"])).numpy()
        theta = (torch.exp(self.P["log_theta"])[None, :] * torch.exp(self.P["delta"])).numpy()
        return {"tau": dict(zip(HAZ, tau.round(4).tolist())), "scale": dict(zip(HAZ, self.scale.numpy().round(4).tolist())),
                "theta_global": dict(zip(HAZ, torch.exp(self.P["log_theta"]).numpy().round(4).tolist())),
                "theta_by_group": {g: dict(zip(HAZ, theta[i].round(4).tolist())) for i, g in enumerate(GLIST)},
                "sigma": round(math.exp(self.P["log_sigma"].item()), 4), "final_penalized_nll": self.final_nll}

def tweedie_fit_predict(tr: pd.DataFrame, te: pd.DataFrame) -> np.ndarray:
    def feats(d):
        F = np.log1p(d[HAZ + ["r_sum"]].values); Gd = np.eye(len(GLIST))[d.gidx.values]
        return np.hstack([F, Gd, np.log(d.liability.values)[:, None]])
    m = TweedieRegressor(power=1.5, link="log", alpha=0.01, max_iter=2000)
    m.fit(feats(tr), tr.I_weather.values)
    return m.predict(feats(te)) / te.liability.values

# ----------------------------------------------------------------------------- evaluation
def wmae(lc_obs, lc_pred, L): return float((L * np.abs(lc_obs - lc_pred)).sum() / L.sum())
def wrmse(lc_obs, lc_pred, L): return float(np.sqrt((L * (lc_obs - lc_pred) ** 2).sum() / L.sum()))
def county_month_spearman(df, pred_usd):
    g = df.assign(pred=pred_usd).groupby(["county_code", "loss_ym"]).agg(obs=("I_weather", "sum"), pred=("pred", "sum"))
    if g.obs.nunique() < 3 or g.pred.nunique() < 3: return float("nan")
    return float(spearmanr(g.obs, g.pred).correlation)

def evaluate(df: pd.DataFrame, preds: dict, year: int, subset: str) -> list[dict]:
    rows = []
    L = df.liability.values; obs = df.LC.values; obs_usd = df.I_weather.values
    y = (obs_usd > 0).astype(int)
    for name, lc in preds.items():
        usd = lc * L
        rows.append({"year": year, "subset": subset, "model": name, "n": int(len(df)), "n_pos": int(y.sum()),
                     "obs_usd": float(obs_usd.sum()), "pred_usd": float(usd.sum()),
                     "ratio_pred_obs": float(usd.sum() / obs_usd.sum()) if obs_usd.sum() > 0 else float("nan"),
                     "wMAE_lc": wmae(obs, lc, L), "wRMSE_lc": wrmse(obs, lc, L),
                     "spearman_county_month": county_month_spearman(df, usd),
                     "AP": float(average_precision_score(y, lc)) if 0 < y.sum() < len(y) and name != "zero" else float("nan")})
    return rows

def main():
    t0 = time.time()
    uni, info = build_universe()
    uni["gidx"] = uni.group.map({g: i for i, g in enumerate(GLIST)})
    uni["pos"] = uni.I_weather > 0; uni["pos_h"] = uni.I_hurricane > 0
    wx = pd.read_csv(R / "monthly_weather.csv")
    clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in HAZ}
    uni.to_csv(HERE / "universe.csv.gz", index=False, compression="gzip")
    print(json.dumps(info, indent=1)); print("climatology:", clim, flush=True)
    years = sorted(uni.year.unique()); metrics = []; pred_rows = []
    for yr in years:
        tr, te = uni[uni.year != yr], uni[uni.year == yr].copy()
        preds = {"zero": np.zeros(len(te))}
        preds["tweedie"] = tweedie_fit_predict(tr, te)
        m_c = DamageModel(clim, censored=True).fit(tr, "d_obs", "pos"); preds["censored"], te["mu_censored"] = m_c.predict(te)
        m_u = DamageModel(clim, censored=False).fit(tr, "d_obs", "pos"); preds["uncensored"], _ = m_u.predict(te)
        m_h = DamageModel(clim, censored=True).fit(tr, "d_obs_h", "pos_h"); preds["censored_hurricane_only"], _ = m_h.predict(te)
        for name, p in preds.items(): te[f"lc_{name}"] = p
        pred_rows.append(te)
        metrics += evaluate(te, preds, yr, "all")
        sm = te.storm_month.values
        if sm.sum() > 0: metrics += evaluate(te[sm], {k: v[sm] for k, v in preds.items()}, yr, "storm_months")
        # hurricane-only outcome evaluation for the hurricane-only model and the union model
        print(f"year {yr}: n={len(te)} pos={int(te.pos.sum())} obs=${te.I_weather.sum()/1e6:.1f}M  censored=${(preds['censored']*te.liability).sum()/1e6:.1f}M  tweedie=${(preds['tweedie']*te.liability).sum()/1e6:.1f}M  uncens=${(preds['uncensored']*te.liability).sum()/1e6:.1f}M  [{time.time()-t0:.0f}s]", flush=True)
    P = pd.concat(pred_rows); P.to_csv(HERE / "predictions.csv.gz", index=False, compression="gzip")
    M = pd.DataFrame(metrics); M.to_csv(HERE / "fold_metrics.csv", index=False)
    # pooled calibration deciles (liability weighted) for censored & tweedie & uncensored
    cal = []
    for name in ["censored", "uncensored", "tweedie"]:
        lc = P[f"lc_{name}"].values; L = P.liability.values; obs = P.LC.values
        q = pd.qcut(pd.Series(lc).rank(method="first"), 10, labels=False)
        for b in range(10):
            m = q.values == b
            cal.append({"model": name, "decile": b + 1, "n": int(m.sum()), "pred_lc_w": float((lc[m] * L[m]).sum() / L[m].sum()), "obs_lc_w": float((obs[m] * L[m]).sum() / L[m].sum()),
                        "pred_usd": float((lc[m] * L[m]).sum()), "obs_usd": float((obs[m] * L[m]).sum())})
    CAL = pd.DataFrame(cal); CAL.to_csv(HERE / "calibration.csv", index=False)
    # calibration slope (weighted regression of obs on pred through origin) per model
    slope = {}
    for name in ["censored", "uncensored", "tweedie"]:
        lc = P[f"lc_{name}"].values; L = P.liability.values; obs = P.LC.values
        slope[name] = float((L * lc * obs).sum() / (L * lc * lc).sum()) if (L * lc * lc).sum() > 0 else float("nan")
    # full-data fit for reporting parameters
    full = DamageModel(clim, censored=True).fit(uni, "d_obs", "pos")
    json.dump(full.params_json(), open(HERE / "params_full.json", "w"), indent=2)
    A = M[M.subset == "all"]
    def pooled(name):
        s = A[A.model == name]; return {"pooled_ratio_pred_obs": float(s.pred_usd.sum() / s.obs_usd.sum()), "mean_wMAE_lc": float(s.wMAE_lc.mean()),
                                          "median_spearman": float(s.spearman_county_month.median()), "mean_AP": float(s.AP.mean())}
    zero = A[A.model == "zero"].set_index("year").wMAE_lc; cen = A[A.model == "censored"].set_index("year").wMAE_lc; tw = A[A.model == "tweedie"].set_index("year").wMAE_lc
    years_beat_zero = int((cen < zero).sum()); years_beat_tweedie = int((cen < tw).sum())
    ratio = pooled("censored")["pooled_ratio_pred_obs"]
    passed = {"beats_zero_wMAE_in_2of3_years": years_beat_zero >= math.ceil(2 * len(years) / 3), "pooled_ratio_in_0.5_2": 0.5 <= ratio <= 2.0,
              "calibration_slope_closer_to_1_than_uncensored": abs(slope["censored"] - 1) < abs(slope["uncensored"] - 1)}
    summary = {"policy": POLICY["status"], "data": info, "climatology": clim, "n_years": len(years),
               "pooled": {m: pooled(m) for m in ["zero", "tweedie", "censored", "uncensored", "censored_hurricane_only"]},
               "years_censored_beats_zero_wMAE": years_beat_zero, "years_censored_beats_tweedie_wMAE": years_beat_tweedie,
               "calibration_slope_obs_on_pred": slope, "pass_checks": passed, "passed_all": all(passed.values()),
               "full_fit_params": full.params_json(), "runtime_s": round(time.time() - t0, 1)}
    json.dump(summary, open(HERE / "summary.json", "w"), indent=2, default=float)
    print(json.dumps({k: summary[k] for k in ["pooled", "years_censored_beats_zero_wMAE", "years_censored_beats_tweedie_wMAE", "calibration_slope_obs_on_pred", "pass_checks", "passed_all", "runtime_s"]}, indent=1, default=float))

if __name__ == "__main__":
    main()
