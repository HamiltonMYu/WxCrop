#!/usr/bin/env python3
"""v3 variants on top of v2_dose_only (policy_v3.json)."""
from __future__ import annotations
import json, math, sys, time
from pathlib import Path
import numpy as np, pandas as pd, torch
from scipy.stats import spearmanr
from sklearn.linear_model import TweedieRegressor
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pilot")); import fit_censored_damage_model as v1
torch.set_default_dtype(torch.float64)
GLIST, LCOLS, GH_X, GH_W = v1.GLIST, v1.LCOLS, v1.GH_X, v1.GH_W
CIT_IDX = GLIST.index("citrus")
BASE_HAZ = ["w_h_p90", "w_era_nontc", "r_max", "h_max", "d_hours"]
RUNS = {"base": dict(haz=BASE_HAZ, lam=1.0, useR=False), "A": dict(haz=BASE_HAZ, lam=1.0, useR=True), "B": dict(haz=BASE_HAZ, lam=0.1, useR=False),
        "C": dict(haz=BASE_HAZ + ["r_sum", "r_sum_lag1"], lam=1.0, useR=False), "D": dict(haz=["w_h_agw", "w_era_nontc", "r_max", "h_max", "d_hours"], lam=1.0, useR=False),
        "ABC": dict(haz=BASE_HAZ + ["r_sum", "r_sum_lag1"], lam=0.1, useR=True)}

class Model3:
    def __init__(self, haz, clim, lam, useR):
        self.haz, self.lam, self.useR = haz, lam, useR
        self.p50 = torch.tensor([clim[h]["p50"] for h in haz]); self.p95 = torch.tensor([clim[h]["p95"] for h in haz])
        self.scale = torch.tensor([max(clim[h]["p99"] - clim[h]["p50"], 1e-6) for h in haz])
    def init(self):
        k = len(self.haz)
        P = {"a": torch.zeros(k, requires_grad=True), "log_theta": torch.full((k,), math.log(0.3), requires_grad=True), "delta": torch.zeros((len(GLIST), k), requires_grad=True), "log_sigma": torch.tensor(math.log(0.15), requires_grad=True)}
        if self.useR: P["beta"] = torch.zeros(1, requires_grad=True)
        return P
    def mu(self, P, X, G, logR):
        tau = self.p50 + (self.p95 - self.p50) * torch.sigmoid(P["a"]); s = torch.relu(X - tau) / self.scale
        theta = torch.exp(P["log_theta"])[None, :] * torch.exp(P["delta"])[G]
        lin = (theta * s).sum(1)
        if self.useR: lin = lin * torch.exp(P["beta"] * logR * (G == CIT_IDX))
        return 1 - torch.exp(-lin)
    def nll(self, P, X, G, logR, d, pos, cs):
        mu = self.mu(P, X, G, logR); sigma = torch.exp(P["log_sigma"])
        ll_pos = -0.5 * ((d - mu) / sigma) ** 2 - torch.log(sigma) - 0.5 * math.log(2 * math.pi); ll_zero = torch.special.log_ndtr((cs - mu) / sigma)
        return -torch.where(pos, ll_pos, ll_zero).sum() + self.lam * (P["delta"] ** 2).sum()
    def T(self, df): return (torch.tensor(df[self.haz].values), torch.tensor(df.gidx.values), torch.tensor(df.log_R.values))
    def fit(self, df):
        X, G, R = self.T(df); d = torch.tensor(df.d_obs.values); pos = torch.tensor(df.pos.values.astype(bool)); cs = torch.tensor(df.censor_c.values)
        P = self.init(); opt = torch.optim.LBFGS(list(P.values()), lr=1, max_iter=500, tolerance_grad=1e-7, tolerance_change=1e-10, history_size=50, line_search_fn="strong_wolfe")
        def closure():
            opt.zero_grad(); loss = self.nll(P, X, G, R, d, pos, cs); loss.backward(); return loss
        opt.step(closure); self.P = {k: v.detach().clone() for k, v in P.items()}; return self
    def predict(self, df):
        X, G, R = self.T(df)
        with torch.no_grad(): mu = self.mu(self.P, X, G, R).numpy(); sigma = math.exp(self.P["log_sigma"].item())
        W = df[LCOLS].values / df.liability.values[:, None]; dstar = np.clip(mu[:, None] + sigma * math.sqrt(2) * GH_X[None, :], 0, 1)
        return (v1.lc_of_d(dstar, W) * (GH_W / math.sqrt(math.pi))[None, :]).sum(1)
    def params(self):
        with torch.no_grad():
            th = (torch.exp(self.P["log_theta"])[None, :] * torch.exp(self.P["delta"])).numpy(); tau = (self.p50 + (self.p95 - self.p50) * torch.sigmoid(self.P["a"])).numpy()
            return {"tau": dict(zip(self.haz, tau.round(3).tolist())), "theta_global": dict(zip(self.haz, torch.exp(self.P["log_theta"]).numpy().round(4).tolist())),
                    "theta_by_group": {g: dict(zip(self.haz, th[i].round(4).tolist())) for i, g in enumerate(GLIST)}, "sigma": round(math.exp(self.P["log_sigma"].item()), 4),
                    "beta_logR_citrus": float(self.P["beta"].item()) if self.useR else None}

def tweedie(tr, te, haz):
    def F(d): return np.hstack([np.log1p(d[haz].values), np.eye(len(GLIST))[d.gidx.values], np.log(d.liability.values)[:, None], (d.log_R.values * (d.gidx.values == CIT_IDX))[:, None]])
    return TweedieRegressor(power=1.5, link="log", alpha=0.01, max_iter=2000).fit(F(tr), tr.I_weather.values).predict(F(te)) / te.liability.values
def wrmse(o, p, L): return float(np.sqrt((L * (o - p) ** 2).sum() / L.sum()))

def main():
    t0 = time.time()
    uni, info = v1.build_universe(); uni["gidx"] = uni.group.map({g: i for i, g in enumerate(GLIST)}); uni["pos"] = uni.I_weather > 0
    dose = pd.read_csv(HERE.parent / "pilot_v2/county_month_wind_dose.csv", dtype={"county_code": str})
    uni = uni.merge(dose[["county_code", "loss_ym", "w_h_p90", "w_h_agw"]], on=["county_code", "loss_ym"], how="left")
    tc = uni.w_h_p90.notna(); uni[["w_h_p90", "w_h_agw"]] = uni[["w_h_p90", "w_h_agw"]].fillna(0.0); uni["w_era_nontc"] = np.where(tc, 0.0, uni.w_max)
    wx = pd.read_csv(v1.R / "monthly_weather.csv", dtype={"county_code": str}).rename(columns={"loss_month": "loss_ym"})
    uni = uni.merge(wx[["county_code", "loss_ym", "r_sum_lag1"]], on=["county_code", "loss_ym"], how="left"); uni["r_sum_lag1"] = uni.r_sum_lag1.fillna(uni.r_sum.median())
    Rt = pd.read_csv(HERE / "citrus_reference_ratio.csv", dtype={"county_code": str})[["county_code", "commodity_year", "log_R"]]
    uni = uni.merge(Rt, on=["county_code", "commodity_year"], how="left"); uni["log_R"] = np.where(uni.gidx == CIT_IDX, uni.log_R, 0.0); uni["log_R"] = uni.log_R.fillna(0.0)
    clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in ["w_max", "r_max", "h_max", "d_hours", "r_sum", "r_sum_lag1"]}
    clim["w_era_nontc"] = clim["w_max"]
    for col in ["w_h_p90", "w_h_agw"]: z = dose[col].values; clim[col] = {"p50": float(np.quantile(z, .5)), "p95": float(np.quantile(z, .95)), "p99": float(np.quantile(z, .99))}
    uni.to_csv(HERE / "universe_v3.csv.gz", index=False, compression="gzip")
    years = sorted(uni.year.unique()); rows = []; preds_all = []
    for yr in years:
        tr, te = uni[uni.year != yr], uni[uni.year == yr].copy(); L = te.liability.values; obs = te.LC.values
        preds = {"zero": np.zeros(len(te)), "tweedie_v3": tweedie(tr, te, BASE_HAZ + ["r_sum", "r_sum_lag1"])}
        for name, cfg in RUNS.items(): preds[name] = Model3(cfg["haz"], clim, cfg["lam"], cfg["useR"]).fit(tr).predict(te)
        for name, p in preds.items():
            te[f"lc_{name}"] = p
            for subset, m in [("all", np.ones(len(te), bool)), ("storm_months", te.storm_month.values.astype(bool))]:
                if m.sum() == 0: continue
                g = te[m].assign(pred=p[m] * L[m]).groupby(["county_code", "loss_ym"]).agg(o=("I_weather", "sum"), pr=("pred", "sum"))
                rows.append({"year": yr, "subset": subset, "model": name, "obs_usd": float(te.I_weather.values[m].sum()), "pred_usd": float((p[m] * L[m]).sum()), "wRMSE_lc": wrmse(obs[m], p[m], L[m]),
                             "spearman_cm": float(spearmanr(g.o, g.pr).correlation) if g.o.nunique() > 2 and g.pr.nunique() > 2 else float("nan")})
        preds_all.append(te)
        print(f"year {yr}: obs ${te.I_weather.sum()/1e6:.1f}M | " + " | ".join(f"{n} ${(preds[n]*L).sum()/1e6:.1f}M" for n in RUNS) + f" | tweedie ${(preds['tweedie_v3']*L).sum()/1e6:.1f}M  [{time.time()-t0:.0f}s]", flush=True)
    M = pd.DataFrame(rows); M.to_csv(HERE / "fold_metrics_v3.csv", index=False); P = pd.concat(preds_all); P.to_csv(HERE / "predictions_v3.csv.gz", index=False, compression="gzip")
    A = M[M.subset == "all"]; z = A[A.model == "zero"].set_index("year").wRMSE_lc; tw = A[A.model == "tweedie_v3"].set_index("year").wRMSE_lc
    def ratio(model, sub="all", yrs=None):
        s = M[(M.model == model) & (M.subset == sub)]; s = s if yrs is None else s[s.year.isin(yrs)]; return float(s.pred_usd.sum() / s.obs_usd.sum())
    cal = []
    for mname in list(RUNS) + ["tweedie_v3"]:
        lc = P[f"lc_{mname}"].values; L = P.liability.values; obs = P.LC.values; q = pd.qcut(pd.Series(lc).rank(method="first"), 10, labels=False).values
        for b in range(10):
            m = q == b; cal.append({"model": mname, "decile": b + 1, "pred_usd": float((lc[m] * L[m]).sum()), "obs_usd": float((obs[m] * L[m]).sum())})
    cal = pd.DataFrame(cal); cal.to_csv(HERE / "calibration_v3.csv", index=False)
    summ = {"data": info, "models": {}}
    for mname in list(RUNS) + ["tweedie_v3"]:
        r = A[A.model == mname].set_index("year").wRMSE_lc; top = cal[(cal.model == mname) & (cal.decile == 10)].iloc[0]
        summ["models"][mname] = {"pooled_ratio": ratio(mname), "storm_month_ratio": ratio(mname, "storm_months"), "ratio_2017": ratio(mname, yrs=[2017]), "ratio_2022": ratio(mname, yrs=[2022]), "ratio_2024": ratio(mname, yrs=[2024]),
                                 "years_beat_zero_wRMSE": int((r < z).sum()), "years_beat_tweedie_wRMSE": int((r < tw).sum()), "top_decile_pred_over_obs": float(top.pred_usd / top.obs_usd),
                                 "median_storm_month_spearman": float(M[(M.model == mname) & (M.subset == "storm_months")].spearman_cm.median())}
    f = summ["models"]["ABC"]
    checks = {"pooled_ratio_in_0.67_1.5": 0.67 <= f["pooled_ratio"] <= 1.5, "ratio_2022_and_2024_ge_0.67": f["ratio_2022"] >= 0.67 and f["ratio_2024"] >= 0.67,
              "wRMSE_beats_zero_ge_14_and_tweedie_ge_11": f["years_beat_zero_wRMSE"] >= 14 and f["years_beat_tweedie_wRMSE"] >= 11, "top_decile_in_0.7_1.4": 0.7 <= f["top_decile_pred_over_obs"] <= 1.4}
    summ["pass_checks_ABC"] = checks; summ["passed_all_ABC"] = all(checks.values())
    summ["full_fit_params"] = {n: Model3(c["haz"], clim, c["lam"], c["useR"]).fit(uni).params() for n, c in RUNS.items() if n in ("A", "ABC")}
    summ["runtime_s"] = round(time.time() - t0, 1)
    json.dump(summ, open(HERE / "summary_v3.json", "w"), indent=2, default=float)
    print(json.dumps({k: summ[k] for k in ["models", "pass_checks_ABC", "passed_all_ABC", "full_fit_params"]}, indent=1, default=float))

if __name__ == "__main__":
    main()
