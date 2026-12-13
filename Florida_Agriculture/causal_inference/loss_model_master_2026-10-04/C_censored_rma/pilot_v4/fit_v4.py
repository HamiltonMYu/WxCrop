#!/usr/bin/env python3
"""v4: phenology (value-in-field) weights on top of v3 ABC."""
import json, math, sys, time, numpy as np, pandas as pd, torch
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / "pilot_v3")); sys.path.insert(0, str(HERE.parent / "pilot"))
import fit_v3 as f3; v1 = f3.v1
torch.set_default_dtype(torch.float64)
GLIST, LCOLS, GH_X, GH_W, CIT_IDX = f3.GLIST, f3.LCOLS, f3.GH_X, f3.GH_W, f3.CIT_IDX
HAZ = f3.RUNS["ABC"]["haz"]

class Model4(f3.Model3):
    def __init__(self, haz, clim, lam, useR, pheno: str):
        super().__init__(haz, clim, lam, useR); self.pheno = pheno  # "none" | "fixed" | "learned"
    def init(self):
        P = super().init()
        if self.pheno == "learned": P["eta_raw"] = torch.zeros(1, requires_grad=True)
        return P
    def eta(self, P): return 2 * torch.sigmoid(P["eta_raw"]) if self.pheno == "learned" else torch.tensor(1.0)
    def mu(self, P, X, G, logR, pw=None):
        base = super().mu(P, X, G, logR)
        if self.pheno == "none" or pw is None: return base
        return torch.pow(pw, self.eta(P)) * base
    def T(self, df): return (torch.tensor(df[self.haz].values), torch.tensor(df.gidx.values), torch.tensor(df.log_R.values), torch.tensor(df.pheno_w.values))
    def nll(self, P, X, G, logR, pw, d, pos, cs):
        mu = self.mu(P, X, G, logR, pw); sigma = torch.exp(P["log_sigma"])
        ll_pos = -0.5 * ((d - mu) / sigma) ** 2 - torch.log(sigma) - 0.5 * math.log(2 * math.pi); ll_zero = torch.special.log_ndtr((cs - mu) / sigma)
        return -torch.where(pos, ll_pos, ll_zero).sum() + self.lam * (P["delta"] ** 2).sum()
    def fit(self, df):
        X, G, R, PW = self.T(df); d = torch.tensor(df.d_obs.values); pos = torch.tensor(df.pos.values.astype(bool)); cs = torch.tensor(df.censor_c.values)
        P = self.init(); opt = torch.optim.LBFGS(list(P.values()), lr=1, max_iter=500, tolerance_grad=1e-7, tolerance_change=1e-10, history_size=50, line_search_fn="strong_wolfe")
        def closure():
            opt.zero_grad(); loss = self.nll(P, X, G, R, PW, d, pos, cs); loss.backward(); return loss
        opt.step(closure); self.P = {k: v.detach().clone() for k, v in P.items()}; return self
    def predict(self, df):
        X, G, R, PW = self.T(df)
        with torch.no_grad(): mu = self.mu(self.P, X, G, R, PW).numpy(); sigma = math.exp(self.P["log_sigma"].item())
        W = df[LCOLS].values / df.liability.values[:, None]; dstar = np.clip(mu[:, None] + sigma * math.sqrt(2) * GH_X[None, :], 0, 1)
        return (v1.lc_of_d(dstar, W) * (GH_W / math.sqrt(math.pi))[None, :]).sum(1)
    def params(self):
        p = super().params(); p["eta"] = float(self.eta(self.P).item()) if self.pheno != "none" else None; return p

RUNS = {"ABC": "none", "E": "fixed", "E2": "learned"}
def main():
    t0 = time.time()
    uni = pd.read_csv(HERE.parent / "pilot_v3/universe_v3.csv.gz", low_memory=False, dtype={"county_code": str})
    pw = pd.read_csv(HERE / "phenology_weights.csv"); uni = uni.merge(pw.rename(columns={"p": "pheno_w"}), on=["group", "month"], how="left"); assert uni.pheno_w.notna().all()
    wx = pd.read_csv(v1.R / "monthly_weather.csv"); dose = pd.read_csv(HERE.parent / "pilot_v2/county_month_wind_dose.csv")
    clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in ["w_max", "r_max", "h_max", "d_hours", "r_sum", "r_sum_lag1"]}; clim["w_era_nontc"] = clim["w_max"]
    z = dose.w_h_p90.dropna().values; clim["w_h_p90"] = {"p50": float(np.quantile(z, .5)), "p95": float(np.quantile(z, .95)), "p99": float(np.quantile(z, .99))}
    years = sorted(uni.year.unique()); rows = []; preds_all = []
    for yr in years:
        tr, te = uni[uni.year != yr], uni[uni.year == yr].copy(); L = te.liability.values; obs = te.LC.values
        preds = {"zero": np.zeros(len(te))}
        for name, ph in RUNS.items(): preds[name] = Model4(HAZ, clim, 0.1, True, ph).fit(tr).predict(te)
        for name, p in preds.items():
            te[f"lc_{name}"] = p
            for subset, m in [("all", np.ones(len(te), bool)), ("storm_months", te.storm_month.values.astype(bool))]:
                if m.sum() == 0: continue
                g = te[m].assign(pred=p[m] * L[m]).groupby(["county_code", "loss_ym"]).agg(o=("I_weather", "sum"), pr=("pred", "sum"))
                rows.append({"year": yr, "subset": subset, "model": name, "obs_usd": float(te.I_weather.values[m].sum()), "pred_usd": float((p[m] * L[m]).sum()), "wRMSE_lc": f3.wrmse(obs[m], p[m], L[m]),
                             "spearman_cm": float(spearmanr(g.o, g.pr).correlation) if g.o.nunique() > 2 and g.pr.nunique() > 2 else float("nan")})
        preds_all.append(te)
        print(f"year {yr}: obs ${te.I_weather.sum()/1e6:.1f}M | " + " | ".join(f"{n} ${(preds[n]*L).sum()/1e6:.1f}M" for n in RUNS) + f"  [{time.time()-t0:.0f}s]", flush=True)
    M = pd.DataFrame(rows); M.to_csv(HERE / "fold_metrics_v4.csv", index=False); P = pd.concat(preds_all); P.to_csv(HERE / "predictions_v4.csv.gz", index=False, compression="gzip")
    tw = pd.read_csv(HERE.parent / "pilot_v3/fold_metrics_v3.csv"); tw = tw[(tw.subset == "all") & (tw.model == "tweedie_v3")].set_index("year").wRMSE_lc
    A = M[M.subset == "all"]; z0 = A[A.model == "zero"].set_index("year").wRMSE_lc
    def ratio(model, sub="all", yrs=None):
        s = M[(M.model == model) & (M.subset == sub)]; s = s if yrs is None else s[s.year.isin(yrs)]; return float(s.pred_usd.sum() / s.obs_usd.sum())
    summ = {"models": {}, "motivating_misses": {}}
    for mname in RUNS:
        lc = P[f"lc_{mname}"].values; L = P.liability.values; obs = P.LC.values; q = pd.qcut(pd.Series(lc).rank(method="first"), 10, labels=False).values; top = q == 9
        r = A[A.model == mname].set_index("year").wRMSE_lc
        summ["models"][mname] = {"pooled_ratio": ratio(mname), "storm_month_ratio": ratio(mname, "storm_months"), "ratio_2017": ratio(mname, yrs=[2017]), "ratio_2022": ratio(mname, yrs=[2022]), "ratio_2024": ratio(mname, yrs=[2024]),
                                 "years_beat_zero_wRMSE": int((r < z0).sum()), "years_beat_tweedie_wRMSE": int((r < tw).sum()), "top_decile_pred_over_obs": float((lc[top] * L[top]).sum() / (obs[top] * L[top]).sum()),
                                 "median_storm_month_spearman": float(M[(M.model == mname) & (M.subset == "storm_months")].spearman_cm.median())}
        for ym in ["2017-09", "2024-10", "2022-09"]:
            d = P[(P.loss_ym == ym) & (P.group == "vegetable")]; summ["motivating_misses"][f"{mname}_{ym}_vegetable"] = {"obs_usd": float(d.I_weather.sum()), "pred_usd": float((d[f"lc_{mname}"] * d.liability).sum())}
    for key in RUNS:
        f = summ["models"][key]
        summ[f"pass_checks_{key}"] = {"pooled_ratio_in_0.67_1.5": 0.67 <= f["pooled_ratio"] <= 1.5, "ratio_2022_and_2024_ge_0.67": f["ratio_2022"] >= 0.67 and f["ratio_2024"] >= 0.67,
            "wRMSE_beats_zero_ge_14_and_tweedie_ge_11": f["years_beat_zero_wRMSE"] >= 14 and f["years_beat_tweedie_wRMSE"] >= 11, "top_decile_in_0.7_1.4": 0.7 <= f["top_decile_pred_over_obs"] <= 1.4}
        summ[f"passed_all_{key}"] = all(summ[f"pass_checks_{key}"].values())
    summ["full_fit_params"] = {n: Model4(HAZ, clim, 0.1, True, ph).fit(uni).params() for n, ph in RUNS.items() if n != "ABC"}
    summ["runtime_s"] = round(time.time() - t0, 1)
    json.dump(summ, open(HERE / "summary_v4.json", "w"), indent=2, default=float)
    print(json.dumps({k: summ[k] for k in summ if k != "full_fit_params"}, indent=1, default=float)); print(json.dumps(summ["full_fit_params"], indent=1, default=float))

if __name__ == "__main__":
    main()
