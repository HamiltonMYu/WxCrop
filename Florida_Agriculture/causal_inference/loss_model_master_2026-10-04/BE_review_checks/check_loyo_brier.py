"""Review checks 2026-11-23 (policy.json): uncertainty of the leave-one-year-out scores of the adopted hurricane model, and the payout-probability Brier score with every upstream parameter held out."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AM = M / "AM_hazard_H"; AH = M / "AH_new_S"
src = open(AM / "fit_H.py").read()
src = src.replace('w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10]))', 'w0 = cfg["w0"] if cfg["w0"] is not None else cfg.get("w0lo", 10) + (25 - cfg.get("w0lo", 10)) / (1 + np.exp(-x[10]))')
head = src.split("# daily inputs for crop-free external checks")[0]
ns = {"__name__": "x", "__file__": str(AM / "fit_H.py")}; exec(compile(head, str(AM / "fit_H.py"), "exec"), ns)
p, fit, S_of = ns["p"].copy(), ns["fit"], ns["S_of"]; GROUPS = ns["GROUPS"]
cfg = dict(rain="mult", rho=2.0, w0=None, w0lo=0.0)
years = sorted(p.year.unique()); pred = np.full(len(p), np.nan); eta_fold = {}
xf = fit(p, cfg); S_full = S_of(xf, cfg, p)
for yr in years:
    tr = (p.year != yr).values; x = fit(p[tr], cfg); S_all = np.clip(S_of(x, cfg, p), 0, 1 - 1e-12)
    pred[~tr] = S_all[~tr]; eta_fold[yr] = -np.log(1 - S_all)
p["pred_loyo"] = pred
st = (p.w >= 18).values; L = p.liability.values; o = p.d_w.values; yv = p.year.values
def ratio(m): return float((pred[m] * L[m]).sum() / (o[m] * L[m]).sum())
res = {"n_storm_rows": int(st.sum()), "pooled_ratio": round(ratio(st), 3), "storm_spearman": round(float(spearmanr(pred[st], o[st])[0]), 3)}
rng = np.random.default_rng(20261123); idx_by = {y: np.where(st & (yv == y))[0] for y in years}; br, bs = [], []
for _ in range(2000):
    ii = np.concatenate([idx_by[y] for y in rng.choice(years, len(years))])
    br.append((pred[ii] * L[ii]).sum() / (o[ii] * L[ii]).sum()); bs.append(spearmanr(pred[ii], o[ii])[0])
res["pooled_ratio_ci95_year_bootstrap"] = [round(float(np.percentile(br, q)), 2) for q in (2.5, 97.5)]
res["storm_spearman_ci95_year_bootstrap"] = [round(float(np.percentile(bs, q)), 2) for q in (2.5, 97.5)]
per = []
for y in years:
    m = st & (yv == y)
    if m.sum(): per.append({"year": int(y), "n": int(m.sum()), "recorded_d_times_liability_musd": round(float((o[m] * L[m]).sum() / 1e6), 1), "predicted_d_times_liability_musd": round(float((pred[m] * L[m]).sum() / 1e6), 1)})
for r in per: r["ratio"] = round(r["predicted_d_times_liability_musd"] / r["recorded_d_times_liability_musd"], 2) if r["recorded_d_times_liability_musd"] > 0 else None
res["per_left_out_year"] = per
tot = sum(r["recorded_d_times_liability_musd"] for r in per); big = [r for r in per if r["recorded_d_times_liability_musd"] >= 0.02 * tot]
res["years_with_at_least_2pct_of_recorded_total"] = {"n": len(big), "share_of_recorded": round(sum(r["recorded_d_times_liability_musd"] for r in big) / tot, 3), "ratios": {r["year"]: r["ratio"] for r in big}}
# ---- payout probability, fully held out
zh = np.load(AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zh["dates"]); cs = list(zh["counties"])
Hm = pd.DataFrame(zh["H"].astype(float), index=dn, columns=cs).resample("MS").max(); Hm.index = Hm.index.strftime("%Y-%m")
hm = Hm.stack().rename("Hrel").reset_index(); hm.columns = ["loss_ym", "county_code", "Hrel"]
q = p.reset_index(drop=True).merge(hm, on=["county_code", "loss_ym"], how="left"); assert len(q) == len(p)
y = (q.d_w.values > 0).astype(float); g = q.g.values.astype(int); sc = (q.Hrel.values >= 1)
def nll(x, eta, m):
    k = np.exp(x[g[m]]); b = 1 / (1 + np.exp(-x[8 + g[m]])); P = np.clip(1 - (1 - b) * np.exp(-k * eta[m]), 1e-6, 1 - 1e-6)
    return -float(np.sum(y[m] * np.log(P) + (1 - y[m]) * np.log(1 - P)))
X0 = np.r_[np.zeros(8), np.full(8, -1.6)]
def kfit(eta, m): return minimize(nll, X0, args=(eta, m), method="L-BFGS-B").x
def Pof(x, eta, m): k = np.exp(x[g[m]]); b = 1 / (1 + np.exp(-x[8 + g[m]])); return 1 - (1 - b) * np.exp(-k * eta[m])
eta_full = -np.log(1 - np.clip(S_full, 0, 1 - 1e-12)); P_pub = np.full(len(q), np.nan); P_ho = np.full(len(q), np.nan); clim_ho = np.full(len(q), np.nan)
for yr in years:
    tr = (yv != yr); te = ~tr
    P_pub[te] = Pof(kfit(eta_full, tr), eta_full, te)
    e = eta_fold[yr]; P_ho[te] = Pof(kfit(e, tr), e, te); clim_ho[te] = y[tr & sc].mean()
def brier(P): return round(float(np.mean((P[sc] - y[sc]) ** 2)), 4)
res["payout_probability"] = {"n_rows_scored": int(sc.sum()), "share_with_payout": round(float(y[sc].mean()), 3),
    "brier_upstream_full_sample": brier(P_pub), "brier_fully_held_out": brier(P_ho),
    "brier_frequency_of_scored_rows": round(float(np.mean((y[sc].mean() - y[sc]) ** 2)), 4), "brier_frequency_from_other_years": brier(clim_ho)}
json.dump(res, open(HERE / "check_loyo_brier.json", "w"), indent=1)
q.assign(P_held_out=P_ho)[["county_code", "group", "loss_ym", "year", "w", "liability", "d_w", "pred_loyo", "Hrel", "P_held_out"]].to_csv(HERE / "loyo_rows.csv.gz", index=False)
print(json.dumps({k: v for k, v in res.items() if k != "per_left_out_year"}, indent=1)); print("DONE")
