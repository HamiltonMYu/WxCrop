#!/usr/bin/env python3
"""v2 censored damage-fraction model: HURDAT2 wind dose + convex response (policy_v2.json). Reuses v1 universe builder."""
from __future__ import annotations
import json, math, sys, time
from pathlib import Path
import numpy as np, pandas as pd, torch
from scipy.stats import spearmanr
from sklearn.linear_model import TweedieRegressor
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pilot"))
import fit_censored_damage_model as v1
torch.set_default_dtype(torch.float64)
HERE = Path(__file__).resolve().parent
GLIST, LCOLS = v1.GLIST, v1.LCOLS
GH_X, GH_W = v1.GH_X, v1.GH_W
HAZ_V1 = ["w_max", "r_max", "h_max", "d_hours"]
HAZ_V2 = ["w_h_p90", "w_era_nontc", "r_max", "h_max", "d_hours"]

class Model2:
    def __init__(self, haz, clim, convex: bool):
        self.haz, self.convex = haz, convex
        self.p50 = torch.tensor([clim[h]["p50"] for h in haz]); self.p95 = torch.tensor([clim[h]["p95"] for h in haz])
        self.scale = torch.tensor([max(clim[h]["p99"] - clim[h]["p50"], 1e-6) for h in haz])
    def init(self):
        k = len(self.haz)
        P = {"a": torch.zeros(k, requires_grad=True), "log_theta": torch.full((k,), math.log(0.3), requires_grad=True),
             "delta": torch.zeros((len(GLIST), k), requires_grad=True), "log_sigma": torch.tensor(math.log(0.15), requires_grad=True)}
        if self.convex: P["c"] = torch.zeros(k, requires_grad=True)
        return P
    def gamma(self, P): return 1 + 3 * torch.sigmoid(P["c"]) if self.convex else torch.ones(len(self.haz))
    def mu(self, P, X, G):
        tau = self.p50 + (self.p95 - self.p50) * torch.sigmoid(P["a"])
        s = torch.relu(X - tau) / self.scale
        s = torch.pow(s + 1e-12, self.gamma(P)[None, :]) * (s > 0)
        theta = torch.exp(P["log_theta"])[None, :] * torch.exp(P["delta"])[G]
        return 1 - torch.exp(-(theta * s).sum(dim=1))
    def nll(self, P, X, G, d, pos, cs):
        mu = self.mu(P, X, G); sigma = torch.exp(P["log_sigma"])
        ll_pos = -0.5 * ((d - mu) / sigma) ** 2 - torch.log(sigma) - 0.5 * math.log(2 * math.pi)
        ll_zero = torch.special.log_ndtr((cs - mu) / sigma)
        return -torch.where(pos, ll_pos, ll_zero).sum() + v1.LAMBDA * (P["delta"] ** 2).sum()
    def fit(self, df):
        X = torch.tensor(df[self.haz].values); G = torch.tensor(df.gidx.values); d = torch.tensor(df.d_obs.values)
        pos = torch.tensor(df.pos.values.astype(bool)); cs = torch.tensor(df.censor_c.values)
        P = self.init(); opt = torch.optim.LBFGS(list(P.values()), lr=1, max_iter=500, tolerance_grad=1e-7, tolerance_change=1e-10, history_size=50, line_search_fn="strong_wolfe")
        def closure():
            opt.zero_grad(); loss = self.nll(P, X, G, d, pos, cs); loss.backward(); return loss
        opt.step(closure); self.P = {k: v.detach().clone() for k, v in P.items()}; return self
    def predict(self, df):
        with torch.no_grad():
            mu = self.mu(self.P, torch.tensor(df[self.haz].values), torch.tensor(df.gidx.values)).numpy(); sigma = math.exp(self.P["log_sigma"].item())
        W = df[LCOLS].values / df.liability.values[:, None]
        dstar = np.clip(mu[:, None] + sigma * math.sqrt(2) * GH_X[None, :], 0, 1)
        return (v1.lc_of_d(dstar, W) * (GH_W / math.sqrt(math.pi))[None, :]).sum(axis=1)
    def params(self):
        with torch.no_grad():
            tau = (self.p50 + (self.p95 - self.p50) * torch.sigmoid(self.P["a"])).numpy(); th = (torch.exp(self.P["log_theta"])[None, :] * torch.exp(self.P["delta"])).numpy()
            return {"tau": dict(zip(self.haz, tau.round(3).tolist())), "gamma": dict(zip(self.haz, self.gamma(self.P).numpy().round(3).tolist())),
                    "theta_global": dict(zip(self.haz, torch.exp(self.P["log_theta"]).numpy().round(4).tolist())),
                    "theta_by_group": {g: dict(zip(self.haz, th[i].round(4).tolist())) for i, g in enumerate(GLIST)}, "sigma": round(math.exp(self.P["log_sigma"].item()), 4)}

def tweedie(tr, te, haz):
    def F(d): return np.hstack([np.log1p(d[haz + ["r_sum"]].values), np.eye(len(GLIST))[d.gidx.values], np.log(d.liability.values)[:, None]])
    m = TweedieRegressor(power=1.5, link="log", alpha=0.01, max_iter=2000).fit(F(tr), tr.I_weather.values)
    return m.predict(F(te)) / te.liability.values

def wrmse(o, p, L): return float(np.sqrt((L * (o - p) ** 2).sum() / L.sum()))

def main():
    t0 = time.time()
    uni, info = v1.build_universe()
    uni["gidx"] = uni.group.map({g: i for i, g in enumerate(GLIST)}); uni["pos"] = uni.I_weather > 0
    dose = pd.read_csv(HERE / "county_month_wind_dose.csv", dtype={"county_code": str})
    uni = uni.merge(dose[["county_code", "loss_ym", "w_h_p90", "w_h_mean", "w_h_agw", "frac_cells_ge_33ms"]], on=["county_code", "loss_ym"], how="left")
    tc = uni.w_h_p90.notna(); uni["w_h_p90"] = uni.w_h_p90.fillna(0.0); uni["w_era_nontc"] = np.where(tc, 0.0, uni.w_max)
    wx = pd.read_csv(v1.R / "monthly_weather.csv")
    clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in HAZ_V1}
    clim["w_era_nontc"] = clim["w_max"]
    dz = dose.w_h_p90.values; clim["w_h_p90"] = {"p50": float(np.quantile(dz, .5)), "p95": float(np.quantile(dz, .95)), "p99": float(np.quantile(dz, .99))}
    info.update({"tc_cell_months": int(tc.sum()), "dose_clim": clim["w_h_p90"]})
    print(json.dumps(info, indent=1), flush=True)
    uni.to_csv(HERE / "universe_v2.csv.gz", index=False, compression="gzip")
    years = sorted(uni.year.unique()); rows = []; preds_all = []
    for yr in years:
        tr, te = uni[uni.year != yr], uni[uni.year == yr].copy()
        preds = {"zero": np.zeros(len(te)), "tweedie_v2": tweedie(tr, te, HAZ_V2),
                 "v2_full": Model2(HAZ_V2, clim, True).fit(tr).predict(te),
                 "v2_dose_only": Model2(HAZ_V2, clim, False).fit(tr).predict(te),
                 "v2_convex_only": Model2(HAZ_V1, clim, True).fit(tr).predict(te)}
        L = te.liability.values; obs = te.LC.values
        for name, p in preds.items():
            te[f"lc_{name}"] = p
            for subset, m in [("all", np.ones(len(te), bool)), ("storm_months", te.storm_month.values.astype(bool))]:
                if m.sum() == 0: continue
                g = te[m].assign(pred=p[m] * L[m]).groupby(["county_code", "loss_ym"]).agg(o=("I_weather", "sum"), pr=("pred", "sum"))
                rows.append({"year": yr, "subset": subset, "model": name, "obs_usd": float(te.I_weather.values[m].sum()), "pred_usd": float((p[m] * L[m]).sum()),
                             "wRMSE_lc": wrmse(obs[m], p[m], L[m]), "spearman_cm": float(spearmanr(g.o, g.pr).correlation) if g.o.nunique() > 2 and g.pr.nunique() > 2 else float("nan")})
        preds_all.append(te)
        print(f"year {yr}: obs ${te.I_weather.sum()/1e6:.1f}M | v2_full ${(preds['v2_full']*L).sum()/1e6:.1f}M | dose_only ${(preds['v2_dose_only']*L).sum()/1e6:.1f}M | convex_only ${(preds['v2_convex_only']*L).sum()/1e6:.1f}M | tweedie ${(preds['tweedie_v2']*L).sum()/1e6:.1f}M  [{time.time()-t0:.0f}s]", flush=True)
    M = pd.DataFrame(rows); M.to_csv(HERE / "fold_metrics_v2.csv", index=False)
    P = pd.concat(preds_all); P.to_csv(HERE / "predictions_v2.csv.gz", index=False, compression="gzip")
    A = M[M.subset == "all"]
    def ratio(model, sub="all", yrs=None):
        s = M[(M.model == model) & (M.subset == sub)]; s = s if yrs is None else s[s.year.isin(yrs)]
        return float(s.pred_usd.sum() / s.obs_usd.sum())
    def decile_top(model):
        lc = P[f"lc_{model}"].values; L = P.liability.values; obs = P.LC.values
        q = pd.qcut(pd.Series(lc).rank(method="first"), 10, labels=False).values
        out = []
        for b in range(10):
            m = q == b; out.append({"model": model, "decile": b + 1, "pred_usd": float((lc[m] * L[m]).sum()), "obs_usd": float((obs[m] * L[m]).sum())})
        return out
    cal = pd.DataFrame(sum([decile_top(m) for m in ["v2_full", "v2_dose_only", "v2_convex_only", "tweedie_v2"]], [])); cal.to_csv(HERE / "calibration_v2.csv", index=False)
    z = A[A.model == "zero"].set_index("year").wRMSE_lc; tw = A[A.model == "tweedie_v2"].set_index("year").wRMSE_lc
    summ = {"data": info, "models": {}}
    for mname in ["v2_full", "v2_dose_only", "v2_convex_only", "tweedie_v2"]:
        r = A[A.model == mname].set_index("year").wRMSE_lc
        top = cal[(cal.model == mname) & (cal.decile == 10)].iloc[0]
        summ["models"][mname] = {"pooled_ratio": ratio(mname), "storm_month_ratio": ratio(mname, "storm_months"),
                                 "ratio_2017": ratio(mname, yrs=[2017]), "ratio_2022": ratio(mname, yrs=[2022]), "ratio_2024": ratio(mname, yrs=[2024]),
                                 "years_beat_zero_wRMSE": int((r < z).sum()), "years_beat_tweedie_wRMSE": int((r < tw).sum()), "n_years": len(years),
                                 "top_decile_pred_over_obs": float(top.pred_usd / top.obs_usd), "median_storm_month_spearman": float(M[(M.model == mname) & (M.subset == "storm_months")].spearman_cm.median())}
    f = summ["models"]["v2_full"]
    checks = {"pooled_ratio_in_0.67_1.5": 0.67 <= f["pooled_ratio"] <= 1.5, "ratio_2022_and_2024_ge_0.67": f["ratio_2022"] >= 0.67 and f["ratio_2024"] >= 0.67,
              "wRMSE_beats_zero_ge_14_and_tweedie_ge_11": f["years_beat_zero_wRMSE"] >= 14 and f["years_beat_tweedie_wRMSE"] >= 11, "top_decile_in_0.7_1.4": 0.7 <= f["top_decile_pred_over_obs"] <= 1.4}
    summ["pass_checks"] = checks; summ["passed_all"] = all(checks.values())
    full = Model2(HAZ_V2, clim, True).fit(uni); summ["full_fit_params_v2_full"] = full.params(); summ["runtime_s"] = round(time.time() - t0, 1)
    json.dump(summ, open(HERE / "summary_v2.json", "w"), indent=2, default=float)
    print(json.dumps({k: summ[k] for k in ["models", "pass_checks", "passed_all", "full_fit_params_v2_full"]}, indent=1, default=float))

if __name__ == "__main__":
    main()
