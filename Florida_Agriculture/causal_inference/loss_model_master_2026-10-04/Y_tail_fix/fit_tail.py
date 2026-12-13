#!/usr/bin/env python3
import json, math, sys, time, numpy as np, pandas as pd, torch
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "U_zero_inflated")); import fit_zero_inflated as Z
f4, f3, v1 = Z.f4, Z.f3, Z.v1; torch.set_default_dtype(torch.float64)
uni = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", low_memory=False, dtype={"county_code": str}); uni = uni[[c for c in uni.columns if not c.startswith("lc_")]]
dose = pd.read_csv(M / "C_censored_rma/pilot_v2/county_month_wind_dose.csv", dtype={"county_code": str})[["county_code", "loss_ym", "frac_cells_ge_33ms", "w_h_max"]]
uni = uni.drop(columns=[c for c in ["frac_cells_ge_33ms", "w_h_max"] if c in uni.columns]).merge(dose, on=["county_code", "loss_ym"], how="left"); uni[["frac_cells_ge_33ms", "w_h_max"]] = uni[["frac_cells_ge_33ms", "w_h_max"]].fillna(0.0)
clim = dict(Z.clim); clim["frac_cells_ge_33ms"] = {"p50": 0.0, "p95": 0.2, "p99": 1.0}; z = dose.w_h_max.dropna().values; clim["w_h_max"] = {"p50": float(np.quantile(z, .5)), "p95": float(np.quantile(z, .95)), "p99": float(np.quantile(z, .99))}
BASE = ["w_h_p90", "w_era_nontc", "r_max", "r_sum", "r_sum_lag1"]
class TailModel(Z.ZIModel):
    def __init__(self, haz, clim, convex=False, hetero=False):
        super().__init__(haz, clim, "group"); self.convex_w = convex; self.hetero = hetero
    def init(self):
        P = super().init()
        if self.convex_w: P["c_w"] = torch.zeros(1, requires_grad=True)
        if self.hetero: P["s1"] = torch.zeros(1, requires_grad=True)
        return P
    def eta_mu(self, P, X, G, logR, pw):
        tau = self.p50 + (self.p95 - self.p50) * torch.sigmoid(P["a"]); s = torch.relu(X - tau) / self.scale
        if self.convex_w:
            g = 1 + 3 * torch.sigmoid(P["c_w"]); wi = self.haz.index("w_h_p90"); s = s.clone(); s[:, wi] = torch.pow(s[:, wi] + 1e-12, g) * (s[:, wi] > 0)
        theta = torch.exp(P["log_theta"])[None, :] * torch.exp(P["delta"])[G]; lin = (theta * s).sum(1)
        if self.useR: lin = lin * torch.exp(P["beta"] * logR * (G == Z.f3.CIT_IDX))
        eta = torch.pow(pw, self.eta(P)) * lin; return eta, 1 - torch.exp(-eta)
    def sigma(self, P, eta): return torch.exp(P["log_sigma"]) * (1 + torch.exp(P["s1"]) * eta) if self.hetero else torch.exp(P["log_sigma"]) * torch.ones_like(eta)
    def nll(self, P, X, G, logR, pw, d, pos, cs):
        eta, mu = self.eta_mu(P, X, G, logR, pw); pi = self.pi(P, eta, G).clamp(1e-12, 1 - 1e-12); sg = self.sigma(P, eta)
        lp = torch.log(pi) - 0.5 * ((d - mu) / sg) ** 2 - torch.log(sg) - 0.5 * math.log(2 * math.pi); lz = torch.log((1 - pi) + pi * torch.exp(torch.special.log_ndtr((cs - mu) / sg)))
        return -torch.where(pos, lp, lz).sum() + self.lam * (P["delta"] ** 2).sum()
    def predict(self, df, return_parts=False):
        X, G, R, PW = self.T(df)
        with torch.no_grad(): eta, mu = self.eta_mu(self.P, X, G, R, PW); pi = self.pi(self.P, eta, G); sg = self.sigma(self.P, eta); eta, mu, pi, sg = eta.numpy(), mu.numpy(), pi.numpy(), sg.numpy()
        W = df[f4.LCOLS].values / df.liability.values[:, None]; dstar = np.clip(mu[:, None] + sg[:, None] * math.sqrt(2) * f4.GH_X[None, :], 0, 1)
        elc = pi * (v1.lc_of_d(dstar, W) * (f4.GH_W / math.sqrt(math.pi))[None, :]).sum(1); return (elc, eta, pi) if return_parts else elc
VARIANTS = {"U1_final": (BASE, False, False), "H1_core_extent": (BASE + ["frac_cells_ge_33ms", "w_h_max"], False, False), "H2_convex_wind": (BASE, True, False), "H3_hetero_sigma": (BASE, False, True), "H4_core+hetero": (BASE + ["frac_cells_ge_33ms", "w_h_max"], False, True)}
years = sorted(uni.year.unique()); L = uni.liability.values; obs = uni.LC.values; sm = uni.storm_month.values.astype(bool); tc = (uni.w_h_p90 > 0).values; t0 = time.time(); P = uni.copy(); res = {}
tw = pd.read_csv(M / "C_censored_rma/pilot_v3/fold_metrics_v3.csv"); tw = tw[(tw.subset == "all") & (tw.model == "tweedie_v3")].set_index("year").wRMSE_lc
for name, (haz, cv, he) in VARIANTS.items():
    col = np.zeros(len(uni))
    for yr in years:
        tr, te = uni.year != yr, uni.year == yr; col[te.values] = Z.fit_safe(TailModel(haz, clim, cv, he), uni[tr]).predict(uni[te])
    P[f"lc_{name}"] = col; pred = col * L
    Y = pd.DataFrame([{"year": y, "ratio": pred[(uni.year == y).values].sum() / uni.I_weather.values[(uni.year == y).values].sum(), "w": f3.wrmse(obs[(uni.year == y).values], col[(uni.year == y).values], L[(uni.year == y).values]), "w0": f3.wrmse(obs[(uni.year == y).values], np.zeros(((uni.year == y).values).sum()), L[(uni.year == y).values]), "wt": float(tw.get(y, np.nan))} for y in years])
    q = pd.qcut(pd.Series(col).rank(method="first"), 10, labels=False).values; top = q == 9
    cm = uni[sm].assign(pr=pred[sm]).groupby(["county_code", "loss_ym"]).agg(o=("I_weather", "sum"), pr=("pr", "sum")); big = cm[cm.o >= 1e6]; r = big.pr / big.o
    top20 = cm.sort_values("o", ascending=False).head(20)
    evr = {ev: float(pred[(uni.loss_ym == ym).values].sum() / uni.I_weather.values[(uni.loss_ym == ym).values].sum()) for ev, ym in [("Charley", "2004-08"), ("Irma", "2017-09"), ("Michael", "2018-10"), ("Ian", "2022-09"), ("Milton", "2024-10")]}
    res[name] = {"pooled_ratio": float(pred.sum() / uni.I_weather.sum()), "ratio_2017": float(Y[Y.year == 2017].ratio.iloc[0]), "ratio_2022": float(Y[Y.year == 2022].ratio.iloc[0]), "ratio_2024": float(Y[Y.year == 2024].ratio.iloc[0]), "years_beat_zero": int((Y.w < Y.w0).sum()), "years_beat_tweedie": int((Y.w < Y.wt).sum()), "top_decile": float(pred[top].sum() / (obs[top] * L[top]).sum()),
                 "nonTC_beats_zero": bool(f3.wrmse(obs[~tc], col[~tc], L[~tc]) < f3.wrmse(obs[~tc], np.zeros((~tc).sum()), L[~tc])), "storm_spearman": float(spearmanr(cm.o, cm.pr).correlation),
                 "big_within_2x": float(((r >= 0.5) & (r <= 2)).mean()), "big_within_3x": float(((r >= 1/3) & (r <= 3)).mean()), "big_under_3x": int((r < 1/3).sum()), "big_over_3x": int((r > 3).sum()), "n_big": int(len(big)), "top20_pred_over_obs": float(top20.pr.sum() / top20.o.sum()), **{f"ev_{k}": v for k, v in evr.items()}}
    r_ = res[name]; r_["pass_all"] = bool(0.67 <= r_["pooled_ratio"] <= 1.5 and r_["ratio_2022"] >= 0.67 and r_["ratio_2024"] >= 0.67 and r_["years_beat_zero"] >= 14 and r_["years_beat_tweedie"] >= 11 and 0.7 <= r_["top_decile"] <= 1.4 and r_["nonTC_beats_zero"])
    print(name, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r_.items()}, f"[{time.time()-t0:.0f}s]", flush=True)
P.to_csv(HERE / "predictions.csv.gz", index=False, compression="gzip")
for name, (haz, cv, he) in VARIANTS.items():
    if name in ("H2_convex_wind", "H3_hetero_sigma", "H4_core+hetero"):
        m = Z.fit_safe(TailModel(haz, clim, cv, he), uni); res[name]["full_fit"] = {k: (float(v.item()) if v.numel() == 1 else None) for k, v in m.P.items() if k in ("c_w", "s1", "log_sigma")}
json.dump(res, open(HERE / "summary.json", "w"), indent=2, default=float); print("DONE")
