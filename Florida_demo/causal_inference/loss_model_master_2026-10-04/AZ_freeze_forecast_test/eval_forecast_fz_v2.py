#!/usr/bin/env python3
"""v2 of the freeze forecast test (policy_v2.json): every Nov-Mar night 2020-11..2026-03 at six leads, rules none / adopted (BB_nbm_tmin_debias/calibration.json) / deployed 3.0-3.6,
baseline persistence; three levels: index ranking, index tiers, loss model (night level, monthly end-to-end, product view). Reads BB_nbm_tmin_debias/tmin_pairs.npz and cloud_mult.npz.
Run: /path/to/WxCrop/.venv/bin/python eval_forecast_fz_v2.py   ->  eval_freeze_forecast_v2.json, tables_v2.md"""
import sys, json, time, warnings
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr
warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent; BB = HERE.parent / "BB_nbm_tmin_debias"; sys.path.insert(0, str(BB))
import common as M
t0 = time.time(); rng = np.random.default_rng(0); NB = 1000
CAL = json.load(open(BB / "calibration.json")); ADOPTED = (float(CAL["adopted"]["<=132h"]), float(CAL["adopted"][">132h"]))
RULES = {"none": (0.0, 0.0), "adopted": ADOPTED, "deployed": M.DEPLOYED}; LAG = {12: 1, 24: 1, 48: 2, 72: 3, 120: 5, 168: 7}
assert all((M.ZD[i + 1] - M.ZD[i]).days == 1 for i in range(M.zi.min() - 40, M.zi.max()))        # the analysis table is daily, so an index offset is a calendar offset
A = M.FZ_AN; LOSS_AN = M.loss_per_night(A); FREEZE = np.nanmax(A, axis=1) >= M.ELEVATED
FZ = {(j, r): M.fz_forecast(j, k[M.band_of(L)]) for j, L in enumerate(M.LEADS) for r, k in RULES.items()}
for j, L in enumerate(M.LEADS): FZ[(j, "persistence")] = M.FZ_TABLE[M.zi - LAG[L]]

def ranking(Aa, B):
    rho = np.array([spearmanr(Aa[i], B[i])[0] if (Aa[i].std() > 0 and B[i].std() > 0) else np.nan for i in range(len(Aa))]); r0 = np.where(np.isnan(rho), 0.0, rho); d = rho[~np.isnan(rho)]
    return {"n_nights": int(len(rho)), "n_constant_nights": int(np.isnan(rho).sum()), "median_constant_as_0": round(float(np.median(r0)), 3), "IQR_constant_as_0": [round(float(np.percentile(r0, 25)), 3), round(float(np.percentile(r0, 75)), 3)],
            "median_defined_only": round(float(np.median(d)), 3) if len(d) else None, "IQR_defined_only": [round(float(np.percentile(d, 25)), 3), round(float(np.percentile(d, 75)), 3)] if len(d) else None}

def boot_ratio(num, den):
    idx = rng.integers(0, len(num), (NB, len(num))); b = num[idx].sum(1) / den[idx].sum(1); return [round(float(np.percentile(b, 2.5)), 2), round(float(np.percentile(b, 97.5)), 2)]

def monthly(B, valid, lo):
    """County-month max of Fz_C over the valid nights -> S on the panel rows -> rank correlation with the recorded damage fraction, forecast beside analysis."""
    pan = M.PAN[M.PAN.loss_ym >= lo]; res = {}
    def mmax(X):
        df = pd.DataFrame(np.where(valid[:, None], X, np.nan), columns=M.CODES); df["ym"] = M.YM; return df.groupby("ym").max()
    Mb, Ma = mmax(B), mmax(A); get = lambda Mx: np.array([Mx.at[y, c] if (y in Mx.index and c in Mx.columns) else np.nan for c, y in zip(pan.county_code, pan.loss_ym)])
    fb, fa = get(Mb), get(Ma); keep = np.isfinite(fb) & np.isfinite(fa); ex = keep & (pan.F.values > 0); a = pan.a.values; w = pan.liability.values; d = pan.d_f.values
    Sb, Sa = 1 - np.exp(-a * np.nan_to_num(fb) ** 2), 1 - np.exp(-a * np.nan_to_num(fa) ** 2)
    return {"n_rows": int(keep.sum()), "n_exposed": int(ex.sum()), "n_exposed_with_loss": int((ex & (d > 0)).sum()), "spearman_S_forecast_vs_d": round(float(spearmanr(Sb[ex], d[ex])[0]), 3), "spearman_S_analysis_vs_d": round(float(spearmanr(Sa[ex], d[ex])[0]), 3),
            "spearman_S_forecast_vs_S_analysis": round(float(spearmanr(Sb[ex], Sa[ex])[0]), 3), "S_total_forecast_over_analysis": round(float((Sb[keep] * w[keep]).sum() / (Sa[keep] * w[keep]).sum()), 3),
            "S_total_over_d_total_forecast": round(float((Sb[ex] * w[ex]).sum() / (d[ex] * w[ex]).sum()), 3), "S_total_over_d_total_analysis": round(float((Sa[ex] * w[ex]).sum() / (d[ex] * w[ex]).sum()), 3)}

out = {"policy": "policy_v2.json", "n_nights": int(M.N), "n_freeze_nights": int(FREEZE.sum()), "leads": M.LEADS, "rules": {r: {"<=132h": k[0], ">132h": k[1]} for r, k in RULES.items()}, "persistence_lag_nights": LAG,
       "missing_tmin_night_leads": int((~M.VALID).sum()), "night_leads_without_cloud": int((M.VALID & ~M.CLOUD_OK).sum()), "by_lead": {}, "product_view": {}}
for j, L in enumerate(M.LEADS):
    v = M.VALID[:, j]; fz = v & FREEZE; ln = v & M.LOSS_NIGHT; out["by_lead"][L] = {"n_valid_nights": int(v.sum()), "n_freeze_nights": int(fz.sum()), "n_loss_nights": int(ln.sum())}
    for r in list(RULES) + ["persistence"]:
        B = FZ[(j, r)]; d = {"ranking": ranking(A[fz], B[fz]), "tiers": M.detection(A[v], B[v])}; lb = M.loss_per_night(B)
        d["loss_night"] = {"ratio": round(float(lb[ln].sum() / LOSS_AN[ln].sum()), 3), "ci95": boot_ratio(lb[ln], LOSS_AN[ln])}
        d["tiers"]["freq_ratio_elevated_ci95"] = boot_ratio((B[v] >= M.ELEVATED).sum(1).astype(float), (A[v] >= M.ELEVATED).sum(1).astype(float))
        ta, tb = M.tier(A[fz]), M.tier(B[fz]); ex = M.F_AN[fz] > 0
        d["v1_style_freeze_nights"] = {"tier_agree_all_counties": round(float((ta == tb).mean()), 3), "under": round(float((tb < ta).mean()), 3), "over": round(float((tb > ta).mean()), 3),
                                       "state_top_tier_reached": round(float((M.tier(B[fz].max(1)) >= M.tier(A[fz].max(1))).mean()), 3)}
        if r != "persistence": d["monthly_2020-11_2024-12"] = monthly(B, v, "2020-11"); d["monthly_2021-01_2024-12_v1_period"] = monthly(B, v, "2021-01")
        out["by_lead"][L][r] = d
    print(L, {r: (out["by_lead"][L][r]["ranking"]["median_constant_as_0"], out["by_lead"][L][r]["tiers"]["freq_ratio_elevated"], out["by_lead"][L][r]["loss_night"]["ratio"]) for r in list(RULES) + ["persistence"]}, flush=True)

# product view: the 30-night window whose last Lw nights come from one NBM run
T = M.zi; OBSW = np.stack([M.FZ_TABLE[t - 29:t + 1].max(0) for t in T]); LOSS_OBSW = M.loss_per_night(OBSW)
for Lw in (1, 2, 3):
    STOP = np.stack([M.FZ_TABLE[t - 29:t - Lw + 1].max(0) for t in T]); ok = np.ones(M.N, bool); parts = {r: [] for r in RULES}
    for i in range(1, Lw + 1):
        src = np.arange(M.N) - Lw + i; j = M.li[24 * i]; good = (src >= 0); srcc = np.clip(src, 0, None)
        good &= np.array([(M.NIGHTS[t] - M.NIGHTS[s]).days == Lw - i for t, s in zip(range(M.N), srcc)]) & M.VALID[srcc, j]; ok &= good
        for r in RULES: parts[r].append(FZ[(j, r)][srcc])
    res = {"n_target_nights": int(ok.sum()), "n_loss_nights": int((ok & M.LOSS_NIGHT).sum()), "leads_h": [24 * i for i in range(1, Lw + 1)]}
    ta, ts = M.tier(OBSW[ok]), M.tier(STOP[ok]); ev = ta > ts
    def view(W):
        d = M.detection(OBSW[ok], W[ok]); lw = M.loss_per_night(W); m = ok & M.LOSS_NIGHT; d["loss_ratio"] = round(float(lw[m].sum() / LOSS_OBSW[m].sum()), 3); tf = M.tier(W[ok])
        d["upgrade_events"] = {"events": int(ev.sum()), "hits": int((ev & (tf >= ta)).sum()), "misses": int((ev & (tf < ta)).sum()), "false_upgrades": int((tf > ta).sum()), "county_nights": int(ta.size)}; return d
    for r in RULES: res[r] = view(np.maximum(STOP, np.max(np.stack(parts[r]), axis=0)))
    res["stopped_at_last_observation"] = view(STOP); out["product_view"][Lw] = res
    print("window", Lw, {r: (res[r]["union"]["same_tier"], res[r]["loss_ratio"], res[r]["upgrade_events"]) for r in list(RULES) + ["stopped_at_last_observation"]}, flush=True)

# recheck of the v1 conclusions under the adopted rule
b = out["by_lead"]; out["v1_recheck"] = {
    "ranking_defined_only_adopted": {L: b[L]["adopted"]["ranking"]["median_defined_only"] for L in M.LEADS}, "ranking_defined_only_deployed": {L: b[L]["deployed"]["ranking"]["median_defined_only"] for L in M.LEADS},
    "ranking_constant_as_0_adopted": {L: b[L]["adopted"]["ranking"]["median_constant_as_0"] for L in M.LEADS}, "ranking_constant_as_0_deployed": {L: b[L]["deployed"]["ranking"]["median_constant_as_0"] for L in M.LEADS},
    "v1_values": {"ranking_12_to_72h": "0.73-0.76", "ranking_120h": 0.71, "ranking_168h": 0.52, "end_to_end_48h_forecast_vs_analysis": [0.385, 0.386]},
    "end_to_end_48h_v1_period": {r: [b[48][r]["monthly_2021-01_2024-12_v1_period"]["spearman_S_forecast_vs_d"], b[48][r]["monthly_2021-01_2024-12_v1_period"]["spearman_S_analysis_vs_d"]] for r in RULES}}
out["wall_s"] = round(time.time() - t0); json.dump(out, open(HERE / "eval_freeze_forecast_v2.json", "w"), indent=1)

# tables_v2.md
R4 = list(RULES) + ["persistence"]; st = lambda d, nm: f"{d['state_'+nm]['hits']}/{d['state_'+nm]['misses']}/{d['state_'+nm]['false_alarms']}"
T_ = ["# AZ v2 tables (eval_forecast_fz_v2.py)\n", f"rules: none k=0; adopted {ADOPTED[0]} / {ADOPTED[1]} degC (<=132 h / >132 h); deployed 3.0 / 3.6; persistence lag {LAG}\n",
      "## by lead, all nights\n", "| lead h | rule | rank rho (const=0) | rank rho (defined) | freq ratio ele [95%] | lik | sev | county POD | FAR | CSI | state ele hit/miss/FA | likely | severe | same tier (union) | within one | night loss ratio [95%] |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for L in M.LEADS:
    for r in R4:
        d = b[L][r]; t = d["tiers"]; T_.append(f"| {L} | {r} | {d['ranking']['median_constant_as_0']} | {d['ranking']['median_defined_only']} | {t['freq_ratio_elevated']} {t['freq_ratio_elevated_ci95']} | {t['freq_ratio_likely']} | {t['freq_ratio_severe']} | {t['county_elevated']['POD']} | {t['county_elevated']['FAR']} | {t['county_elevated']['CSI']} | {st(t,'elevated')} | {st(t,'likely')} | {st(t,'severe')} | {t['union']['same_tier']} | {t['union']['within_one_tier']} | {d['loss_night']['ratio']} {d['loss_night']['ci95']} |")
T_ += ["\n## monthly end-to-end (county-month max -> S -> recorded d), 2020-11..2024-12\n", "| lead h | rule | rho S_fc vs d | rho S_an vs d | rho S_fc vs S_an | S total fc/an | n exposed (with loss) |", "|---|---|---|---|---|---|---|"]
for L in M.LEADS:
    for r in RULES:
        m = b[L][r]["monthly_2020-11_2024-12"]; T_.append(f"| {L} | {r} | {m['spearman_S_forecast_vs_d']} | {m['spearman_S_analysis_vs_d']} | {m['spearman_S_forecast_vs_S_analysis']} | {m['S_total_forecast_over_analysis']} | {m['n_exposed']} ({m['n_exposed_with_loss']}) |")
T_ += ["\n## product view: 30-night window, last Lw nights from one NBM run\n", "| forecast nights | rule | freq ratio ele | lik | sev | same tier (union) | state ele hit/miss/FA | severe | loss ratio | upgrade events / hits / misses | false upgrades |", "|---|---|---|---|---|---|---|---|---|---|---|"]
for Lw in (1, 2, 3):
    for r in list(RULES) + ["stopped_at_last_observation"]:
        d = out["product_view"][Lw][r]; u = d["upgrade_events"]; T_.append(f"| {Lw} | {r} | {d['freq_ratio_elevated']} | {d['freq_ratio_likely']} | {d['freq_ratio_severe']} | {d['union']['same_tier']} | {st(d,'elevated')} | {st(d,'severe')} | {d['loss_ratio']} | {u['events']} / {u['hits']} / {u['misses']} | {u['false_upgrades']} |")
T_ += ["\n## v1-style freeze-night statistics (67 nights selected by the analysis)\n", "| lead h | rule | tier agree all counties | under | over | state top tier reached |", "|---|---|---|---|---|---|"]
for L in M.LEADS:
    for r in R4:
        d = b[L][r]["v1_style_freeze_nights"]; T_.append(f"| {L} | {r} | {d['tier_agree_all_counties']} | {d['under']} | {d['over']} | {d['state_top_tier_reached']} |")
open(HERE / "tables_v2.md", "w").write("\n".join(T_) + "\n"); print("DONE", f"{time.time()-t0:.0f}s")
