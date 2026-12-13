#!/usr/bin/env python3
"""Pre-registered batch (policy.json): P1 per-group thresholds, P2 wind duration, P3 within-county rain extremes; LOYO 2004-2024; permutation nulls for P2/P3."""
import json, sys, time, numpy as np, pandas as pd, torch
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "U_zero_inflated")); import fit_zero_inflated as Z
src = (M / "Y_tail_fix/fit_tail.py").read_text().split("VARIANTS = ")[0]; ns = {"__name__": "x", "__file__": str(M / "Y_tail_fix/fit_tail.py")}; exec(src, ns)
uni, clim, BASE, TailModel, f3 = ns["uni"], ns["clim"], ns["BASE"], ns["TailModel"], ns["f3"]
dur = pd.read_csv(HERE / "county_month_wind_duration.csv", dtype={"county_code": str}); rs = pd.read_csv(HERE / "county_month_rain_spatial.csv", dtype={"county_code": str})
uni = uni.merge(dur[["county_code", "loss_ym", "h18_p90"]], on=["county_code", "loss_ym"], how="left").merge(rs, on=["county_code", "loss_ym"], how="left")
uni["h18_p90"] = uni.h18_p90.fillna(0.0); print("rain coverage", uni.r50_max.notna().mean()); uni[["r50_max", "r_bmax"]] = uni[["r50_max", "r_bmax"]].fillna(0.0)
NEW = ["h18_p90", "r50_max", "r_bmax"]
for h in NEW:
    v = uni[h].values; clim[h] = {"p50": float(np.quantile(v, .5)), "p95": float(np.quantile(v, .95)), "p99": float(np.quantile(v, .99))}
    if clim[h]["p99"] - clim[h]["p50"] < 1e-6: clim[h]["p99"] = clim[h]["p50"] + 0.5 * (float(v.max()) - clim[h]["p50"] + 1e-3)
print("clim", {h: clim[h] for h in NEW}, flush=True)
class TauModel(TailModel):
    def init(self):
        P = super().init(); P["b"] = torch.zeros((len(Z.GLIST), len(self.haz)), requires_grad=True); return P
    def eta_mu(self, P, X, G, logR, pw):
        tau = self.p50 + (self.p95 - self.p50) * torch.sigmoid(P["a"][None, :] + P["b"][G]); s = torch.relu(X - tau) / self.scale
        theta = torch.exp(P["log_theta"])[None, :] * torch.exp(P["delta"])[G]; lin = (theta * s).sum(1)
        if self.useR: lin = lin * torch.exp(P["beta"] * logR * (G == f3.CIT_IDX))
        eta = torch.pow(pw, self.eta(P)) * lin; return eta, 1 - torch.exp(-eta)
    def nll(self, P, X, G, logR, pw, d, pos, cs): return super().nll(P, X, G, logR, pw, d, pos, cs) + self.lam * (P["b"] ** 2).sum()
H1 = BASE + ["frac_cells_ge_33ms", "w_h_max"]
VAR = {"H1": (TailModel, H1), "P1_group_tau": (TauModel, H1), "P2_duration": (TailModel, H1 + ["h18_p90"]), "P3_rain_spatial": (TailModel, H1 + ["r50_max", "r_bmax"])}
years = sorted(uni.year.unique()); L = uni.liability.values; obs = uni.LC.values; sm = uni.storm_month.values.astype(bool); t0 = time.time()
def loyo(df, cls, haz):
    col = np.zeros(len(df))
    for yr in years:
        tr, te = df.year != yr, df.year == yr; col[te.values] = Z.fit_safe(cls(haz, clim, False, False), df[tr]).predict(df[te])
    return col
def metrics(df, p):
    pred = p * L; cm = df[sm].assign(pr=pred[sm]).groupby(["county_code", "loss_ym"]).agg(o=("I_weather", "sum"), pr=("pr", "sum")); big = cm[cm.o >= 1e6]; r = big.pr / big.o
    d = df.assign(pred=pred); band = d[(d.w_h_p90 > 20) & (d.w_h_p90 <= 25)]
    yb = sum(f3.wrmse(obs[(df.year == y).values], p[(df.year == y).values], L[(df.year == y).values]) < f3.wrmse(obs[(df.year == y).values], np.zeros(((df.year == y).values).sum()), L[(df.year == y).values]) for y in years)
    ev = {k: float(pred[(df.loss_ym == ym).values].sum() / df.I_weather.values[(df.loss_ym == ym).values].sum()) for k, ym in [("Charley", "2004-08"), ("Irma", "2017-09"), ("Michael", "2018-10"), ("Ian", "2022-09"), ("Milton", "2024-10")]}
    return {"pooled_ratio": float(pred.sum() / df.I_weather.sum()), "nonstorm_ratio": float(pred[~sm].sum() / df.I_weather.values[~sm].sum()), "wRMSE": f3.wrmse(obs, p, L), "years_beat_zero": int(yb), "storm_spearman": float(spearmanr(cm.o, cm.pr).correlation), "big_within_2x": float(((r >= 0.5) & (r <= 2)).mean()), "big_under_3x": int((r < 1/3).sum()), "band20_25_ratio": float(band.pred.sum() / band.I_weather.sum()), **{f"ev_{k}": v for k, v in ev.items()}}
def show(name, m): print(name, {k: round(v, 3) if isinstance(v, float) else v for k, v in m.items()}, f"[{time.time()-t0:.0f}s]", flush=True)
res = {}; P = uni[["county_code", "commodity_code", "plan_code", "group", "loss_ym", "liability", "I_weather", "LC", "w_h_p90"] + NEW].copy()
for name, (cls, haz) in VAR.items():
    col = loyo(uni, cls, haz); P[f"lc_{name}"] = col; res[name] = metrics(uni, col); show(name, res[name])
for name, feats in [("P2_duration", ["h18_p90"]), ("P3_rain_spatial", ["r50_max", "r_bmax"])]:
    for seed in (1, 2):
        rng = np.random.default_rng(seed); d2 = uni.copy()
        for cc, idx in d2.groupby("county_code").indices.items(): d2.loc[d2.index[idx], feats] = d2.loc[d2.index[idx], feats].values[rng.permutation(len(idx))]
        res[f"{name}_perm{seed}"] = metrics(d2, loyo(d2, TailModel, VAR[name][1])); show(f"{name}_perm{seed}", res[f"{name}_perm{seed}"])
full = {}
for name, (cls, haz) in VAR.items():
    m = Z.fit_safe(cls(haz, clim, False, False), uni); pr = m.params(); full[name] = {"theta_by_group": pr.get("theta_by_group"), "tau": pr.get("tau")}
    if name == "P1_group_tau": full[name]["tau_by_group"] = {g: {h: float(v) for h, v in zip(haz, (m.p50 + (m.p95 - m.p50) * torch.sigmoid(m.P["a"][None, :] + m.P["b"][i])).detach().numpy()[0])} for i, g in enumerate(Z.GLIST)}
res["full_fit"] = full
P.to_csv(HERE / "predictions.csv.gz", index=False, compression="gzip"); json.dump(res, open(HERE / "summary.json", "w"), indent=2, default=float); print("DONE")
