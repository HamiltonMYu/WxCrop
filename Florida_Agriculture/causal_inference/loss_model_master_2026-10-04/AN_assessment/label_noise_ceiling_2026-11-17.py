"""Noise ceiling of the hurricane label d (2026-11-17). The county x crop group x month label d_w is the
liability-weighted mean of the d_obs of its insurance units (county x commodity x plan, U_zero_inflated/predictions_U1_final.csv.gz). On the 1,837 storm rows
(w >= 18) with at least two units, the units are split at random into two halves, d is averaged within each
half, and the Spearman rank correlation between the halves is the split-half reliability of the label.
Spearman-Brown gives the reliability of the whole label, and its square root is the largest rank correlation a
model that predicted the true field damage perfectly could reach against this label. The model's own
leave-one-year-out Spearman (ps_vs_s_loyo.py, storm_w18.S) is recomputed on the same rows for comparison.
Writes label_noise_ceiling_2026-11-17.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AW = M / "AW_did_H"
# --- county x group x month panel and the LOYO predictions of the manuscript (same code as ps_vs_s_loyo.py)
src = open(AW / "run_did_H.py").read().split("exec(open(AB")[0]
o = {"__name__": "x", "__file__": str(AW / "run_did_H.py")}; exec(compile(src, str(AW / "run_did_H.py"), "exec"), o)
p, cfg, Hcore, fit, xf = o["p"], o["cfg"], o["Hcore"], o["fit"], o["xf"]
def Sstar(x, df): th, gamma = np.exp(x[:8]), np.exp(x[8]); return th[df.g.values] * df.phi.values ** gamma * Hcore(x, cfg, df.w.values, df.r_t.values, df.r.values, df.storm.values)
S = np.full(len(p), np.nan)
for yr in sorted(p.year.unique()):
    tr, te = (p.year != yr).values, (p.year == yr).values
    x_ = fit(p[tr], cfg, x0=xf); S[te] = 1 - np.exp(-Sstar(x_, p[te])); print("loyo", yr, flush=True)
p["S_loyo"] = S
# --- unit-level d (same construction as AB_did_causal/run_did.py), Florida only
# --- unit-level d: the Florida panel label d_w is the liability-weighted mean of d_obs over the units
# (county x commodity x plan) of U_zero_inflated/predictions_U1_final.csv.gz (AB_did_causal/run_interaction_perms.py)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "commodity_code", "plan_code", "group", "loss_ym", "liability", "d_obs"])
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u = u[u.liability > 0].rename(columns={"d_obs": "d_w"})
# check that the unit means reproduce the panel label
chk = u.groupby(["county_code", "group", "loss_ym"]).apply(lambda g: np.average(g.d_w, weights=g.liability)).rename("d_chk").reset_index()
q = p[p.w.values >= 18].merge(chk, on=["county_code", "group", "loss_ym"], how="left")
n_unmatched = int(q.d_chk.isna().sum()); unmatched_d_w = q.d_w[q.d_chk.isna()].tolist()   # storm rows absent from the unit table (9, all d_w = 0)
q = q[q.d_chk.notna()].reset_index(drop=True); max_dev = float(np.abs(q.d_chk - q.d_w).max()); assert max_dev < 1e-6, max_dev
units = {k: g for k, g in u.groupby(["county_code", "group", "loss_ym"])}
rows = [units[(r.county_code, r.group, r.loss_ym)] for r in q.itertuples()]
n_units = np.array([len(g) for g in rows]); split = n_units >= 2
print("storm rows", len(q), "with >=2 units", int(split.sum()), "units per row", pd.Series(n_units).describe().round(2).to_dict(), flush=True)
rng = np.random.default_rng(0); NS = 200
rA = []; rB = []; rhh = []; rAB_model = []
idx = np.where(split)[0]; sub = [rows[i] for i in idx]; S_sub = q.S_loyo.values[idx]
for s in range(NS):
    dA = np.empty(len(sub)); dB = np.empty(len(sub))
    for j, g in enumerate(sub):
        perm = rng.permutation(len(g)); h = len(g) // 2; a, b = perm[:h], perm[h:]
        dA[j] = np.average(g.d_w.values[a], weights=g.liability.values[a]); dB[j] = np.average(g.d_w.values[b], weights=g.liability.values[b])
    rhh.append(spearmanr(dA, dB)[0]); rA.append(spearmanr(S_sub, dA)[0]); rB.append(spearmanr(S_sub, dB)[0])
rhh = np.array(rhh); r_half = float(np.nanmean(rhh)); r_full = 2 * r_half / (1 + r_half)
out = {"note": __doc__, "n_storm_rows_matched": int(len(q)), "n_storm_rows_unmatched": n_unmatched, "unmatched_d_w": unmatched_d_w, "max_dev_unit_mean_vs_panel_label": max_dev, "n_rows_two_or_more_units": int(split.sum()), "units_per_row": {"mean": round(float(n_units.mean()), 2), "median": float(np.median(n_units)), "max": int(n_units.max())},
       "share_recorded_loss_in_splittable_rows": round(float(np.sum((q.liability * q.d_w).values[idx]) / np.sum(q.liability * q.d_w)), 3),
       "splits": NS, "split_half_spearman": {"mean": round(r_half, 3), "sd": round(float(np.nanstd(rhh)), 3), "p05": round(float(np.nanpercentile(rhh, 5)), 3), "p95": round(float(np.nanpercentile(rhh, 95)), 3)},
       "spearman_brown_reliability_full_label": round(r_full, 3), "ceiling_sqrt_reliability": round(float(np.sqrt(r_full)), 3),
       "model_loyo_spearman_all_storm_rows": round(float(spearmanr(q.S_loyo, q.d_w)[0]), 3),
       "model_loyo_spearman_splittable_rows": round(float(spearmanr(S_sub, q.d_w.values[idx])[0]), 3),
       "model_loyo_spearman_vs_half_label_mean": round(float(np.nanmean(rA + rB)), 3),
       "model_share_of_ceiling_splittable_rows": round(float(spearmanr(S_sub, q.d_w.values[idx])[0] / np.sqrt(r_full)), 2)}
json.dump(out, open(HERE / "label_noise_ceiling_2026-11-17.json", "w"), indent=1); print(json.dumps({k: v for k, v in out.items() if k != "note"}, indent=1))
