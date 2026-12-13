#!/usr/bin/env python3
"""Regional wind-only censored damage model (policy.json). Outcome = hurricane-cause indemnity (92/47/46)."""
import json, math, sys, time
from pathlib import Path
import numpy as np, pandas as pd, torch
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / "C_censored_rma/pilot")); import fit_censored_damage_model as v1
torch.set_default_dtype(torch.float64)
GLIST = ["citrus", "sugarcane", "peanut", "cotton", "grain_oilseed", "tobacco", "vegetable", "other_fruit"]; GIDX = {g: i for i, g in enumerate(GLIST)}
HURR = {"92", "47", "46"}; LAMBDA = 0.1
cells = pd.read_csv(HERE / "regional_cells.csv.gz", dtype={"geoid": str, "commodity_code": str, "plan_code": str})
ind = pd.read_csv(HERE / "regional_indemnity_by_cause_month.csv.gz", dtype={"geoid": str, "commodity_code": str, "plan_code": str, "cause_code": str, "loss_ym": str}).dropna(subset=["loss_ym"])
ind = ind[ind.loss_ym.str.len() == 7]
LCOLS = sorted(c for c in cells.columns if c.startswith("L_cov_")); LEVELS = np.array([float(c.split("_")[-1]) for c in LCOLS])
cells[LCOLS] = cells[LCOLS].fillna(0.0)
def lc_of_d(d, W):
    ded = 1 - LEVELS
    return (W[:, None, :] * np.maximum(0.0, d[:, :, None] - ded) / LEVELS).sum(2) if d.ndim == 2 else (W * np.maximum(0.0, d[:, None] - ded) / LEVELS).sum(1)
def invert(W, lc):
    lo, hi = np.zeros(len(lc)), np.ones(len(lc))
    for _ in range(60):
        mid = (lo + hi) / 2; f = lc_of_d(mid, W); hi = np.where(f >= lc, mid, hi); lo = np.where(f < lc, mid, lo)
    d = (lo + hi) / 2; d[lc <= 0] = 0; return d
# cutoff months per group from regional hurricane rows
h = ind[ind.cause_code.isin(HURR)].copy(); h["off"] = h.loss_ym.str[:4].astype(int) - h.commodity_year; h["m"] = h.loss_ym.str[5:].astype(int)
cut = {}
for g, d in h.groupby("group"):
    cut[g] = int(max(range(1, 14), key=lambda c: (d.indemnity_usd * (((d.m >= c) & (d.off == -1)) | ((d.m < c) & (d.off == 0)))).sum()))
KEY = ["geoid", "commodity_code", "plan_code"]
keys = cells[KEY + ["group", "state"]].drop_duplicates()
months = [str(p) for p in pd.period_range("2004-01", "2024-12", freq="M")]
uni = keys.merge(pd.DataFrame({"loss_ym": months}), how="cross"); uni["year"] = uni.loss_ym.str[:4].astype(int); uni["month"] = uni.loss_ym.str[5:].astype(int)
uni["commodity_year"] = uni.year + (uni.month >= uni.group.map(cut)).astype(int)
uni = uni.merge(cells[KEY + ["commodity_year", "liability"] + LCOLS], on=KEY + ["commodity_year"], how="inner")
agg = h.groupby(KEY + ["loss_ym"]).indemnity_usd.sum().rename("I_h").reset_index()
uni = uni.merge(agg, on=KEY + ["loss_ym"], how="left"); uni["I_h"] = uni.I_h.fillna(0.0); uni["LC"] = (uni.I_h / uni.liability).clip(0, 1)
W = uni[LCOLS].values / uni.liability.values[:, None]
uni["censor_c"] = 1 - np.array([LEVELS[r >= 0.05].max() if (r >= 0.05).any() else LEVELS[r.argmax()] for r in W]); uni["d_obs"] = invert(W, uni.LC.values); uni["pos"] = uni.I_h > 0
dose = pd.read_csv(HERE / "regional_county_month_wind_dose.csv.gz", dtype={"geoid": str})
uni = uni.merge(dose[["geoid", "loss_ym", "w_h_p90"]], on=["geoid", "loss_ym"], how="left"); uni["w_h_p90"] = uni.w_h_p90.fillna(0.0); uni["gidx"] = uni.group.map(GIDX)
dz = dose.w_h_p90.values; clim = {"p50": float(np.quantile(dz, .5)), "p95": float(np.quantile(dz, .95)), "p99": float(np.quantile(dz, .99))}
uni.to_csv(HERE / "regional_universe.csv.gz", index=False, compression="gzip")
pm = uni.groupby("loss_ym").I_h.sum(); info = {"rows": int(len(uni)), "positive_rows": int(uni.pos.sum()), "hurricane_usd_M": round(uni.I_h.sum() / 1e6, 1), "cutoffs": cut,
        "storm_months_gt_1M": int((pm > 1e6).sum()), "gt_10M": int((pm > 1e7).sum()), "gt_40M": int((pm > 4e7).sum()), "top6_share": float(pm.sort_values(ascending=False).head(6).sum() / pm.sum()),
        "by_state_usd_M": (uni.groupby("state").I_h.sum() / 1e6).round(1).to_dict(), "dose_clim": clim}
print(json.dumps(info, indent=1), flush=True)

class WindModel:
    def __init__(s): s.p50, s.p95, s.scale = clim["p50"], clim["p95"], max(clim["p99"] - clim["p50"], 1e-6)
    def mu(s, P, x, G):
        tau = s.p50 + (s.p95 - s.p50) * torch.sigmoid(P["a"]); sv = torch.relu(x - tau) / s.scale
        return 1 - torch.exp(-torch.exp(P["log_theta"]) * torch.exp(P["delta"])[G] * sv)
    def fit(s, df):
        x = torch.tensor(df.w_h_p90.values); G = torch.tensor(df.gidx.values); d = torch.tensor(df.d_obs.values); pos = torch.tensor(df.pos.values.astype(bool)); cs = torch.tensor(df.censor_c.values)
        P = {"a": torch.zeros(1, requires_grad=True), "log_theta": torch.tensor(math.log(0.3), requires_grad=True), "delta": torch.zeros(len(GLIST), requires_grad=True), "log_sigma": torch.tensor(math.log(0.15), requires_grad=True)}
        opt = torch.optim.LBFGS(list(P.values()), lr=1, max_iter=400, line_search_fn="strong_wolfe")
        def nll():
            mu = s.mu(P, x, G); sg = torch.exp(P["log_sigma"]); lp = -0.5 * ((d - mu) / sg) ** 2 - torch.log(sg) - 0.5 * math.log(2 * math.pi); lz = torch.special.log_ndtr((cs - mu) / sg)
            return -torch.where(pos, lp, lz).sum() + LAMBDA * (P["delta"] ** 2).sum()
        def closure():
            opt.zero_grad(); l = nll(); l.backward(); return l
        opt.step(closure); s.P = {k: v.detach() for k, v in P.items()}; return s
    def predict(s, df):
        with torch.no_grad(): mu = s.mu(s.P, torch.tensor(df.w_h_p90.values), torch.tensor(df.gidx.values)).numpy(); sg = math.exp(s.P["log_sigma"].item())
        Wd = df[LCOLS].values / df.liability.values[:, None]; dstar = np.clip(mu[:, None] + sg * math.sqrt(2) * v1.GH_X[None, :], 0, 1)
        return (lc_of_d(dstar, Wd) * (v1.GH_W / math.sqrt(math.pi))[None, :]).sum(1)
    def params(s):
        with torch.no_grad(): return {"tau": float((s.p50 + (s.p95 - s.p50) * torch.sigmoid(s.P["a"])).item()), "theta_by_group": {g: float((torch.exp(s.P["log_theta"]) * torch.exp(s.P["delta"][i])).item()) for i, g in enumerate(GLIST)}, "sigma": float(torch.exp(s.P["log_sigma"]).item())}
def wrmse(o, p, L): return float(np.sqrt((L * (o - p) ** 2).sum() / L.sum()))
def evaluate(df, pred, tag):
    L = df.liability.values; return {"tag": tag, "n": int(len(df)), "obs_usd": float(df.I_h.sum()), "pred_usd": float((pred * L).sum()), "wRMSE": wrmse(df.LC.values, pred, L), "wRMSE_zero": wrmse(df.LC.values, np.zeros(len(df)), L)}
t0 = time.time(); rows = []; P_all = []
years = sorted(uni.year.unique())
for yr in years:   # (1) LOYO regional; also Florida-only model on FL subset for comparison
    tr, te = uni[uni.year != yr], uni[uni.year == yr].copy()
    pr = WindModel().fit(tr).predict(te); te["lc_regional"] = pr; rows.append({**evaluate(te, pr, "regional_LOYO"), "year": yr})
    fl_te = te[te.state == "FL"]; rows.append({**evaluate(fl_te, pr[te.state.values == "FL"], "regional_fit_on_FL"), "year": yr})
    fl_tr = tr[tr.state == "FL"]; pf = WindModel().fit(fl_tr).predict(fl_te); rows.append({**evaluate(fl_te, pf, "FL_only_fit_on_FL"), "year": yr})
    te.loc[te.state == "FL", "lc_fl_only"] = pf; P_all.append(te)
    print(f"year {yr}: regional obs ${te.I_h.sum()/1e6:.1f}M pred ${(pr*te.liability).sum()/1e6:.1f}M | FL obs ${fl_te.I_h.sum()/1e6:.1f}M regional-fit ${(pr[te.state.values=='FL']*fl_te.liability).sum()/1e6:.1f}M FL-fit ${(pf*fl_te.liability).sum()/1e6:.1f}M [{time.time()-t0:.0f}s]", flush=True)
for stt in sorted(uni.state.unique()):   # (3) leave-one-state-out
    tr, te = uni[uni.state != stt], uni[uni.state == stt]; pr = WindModel().fit(tr).predict(te); rows.append({**evaluate(te, pr, "LOSO"), "state": stt})
    print(f"LOSO {stt}: obs ${te.I_h.sum()/1e6:.1f}M pred ${(pr*te.liability).sum()/1e6:.1f}M", flush=True)
R = pd.DataFrame(rows); R.to_csv(HERE / "regional_fold_metrics.csv", index=False); pd.concat(P_all).to_csv(HERE / "regional_predictions.csv.gz", index=False, compression="gzip")
def pooled(tag, yrs=None):
    s = R[R.tag == tag]; s = s if yrs is None else s[s.year.isin(yrs)]; return {"ratio": float(s.pred_usd.sum() / s.obs_usd.sum()), "years_beat_zero": int((s.wRMSE < s.wRMSE_zero).sum()) if "year" in s and s.year.notna().any() else None}
summ = {"data": info, "regional_LOYO": pooled("regional_LOYO"), "regional_fit_on_FL": {**pooled("regional_fit_on_FL"), "2017": pooled("regional_fit_on_FL", [2017])["ratio"], "2022": pooled("regional_fit_on_FL", [2022])["ratio"], "2024": pooled("regional_fit_on_FL", [2024])["ratio"]},
        "FL_only_fit_on_FL": {**pooled("FL_only_fit_on_FL"), "2017": pooled("FL_only_fit_on_FL", [2017])["ratio"], "2022": pooled("FL_only_fit_on_FL", [2022])["ratio"], "2024": pooled("FL_only_fit_on_FL", [2024])["ratio"]},
        "LOSO": {r.state: {"obs_M": round(r.obs_usd / 1e6, 1), "pred_M": round(r.pred_usd / 1e6, 1), "ratio": round(r.pred_usd / r.obs_usd, 2) if r.obs_usd > 0 else None} for r in R[R.tag == "LOSO"].itertuples()},
        "full_fit_params": WindModel().fit(uni).params(), "fl_only_full_fit_params": WindModel().fit(uni[uni.state == "FL"]).params(), "runtime_s": round(time.time() - t0, 1)}
json.dump(summ, open(HERE / "regional_summary.json", "w"), indent=2, default=float); print(json.dumps(summ, indent=1, default=float))
