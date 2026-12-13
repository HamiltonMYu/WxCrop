#!/usr/bin/env python3
"""Calibration of the NBM minimum-temperature correction by tier-frequency parity (policy.json). Reads tmin_pairs.npz and cloud_mult.npz, writes calibration.json and tables.md.
Run: /path/to/WxCrop/.venv/bin/python calibrate.py"""
import json, time
import numpy as np
import common as M
t0 = time.time(); rng = np.random.default_rng(0); NB = 1000
GRID = np.round(np.arange(0, 3.61, 0.1), 1); gi = {float(k): i for i, k in enumerate(GRID)}; BANDS = [[L for L in M.LEADS if M.band_of(L) == b] for b in (0, 1)]
# forecast Fz_C for every lead and k of the grid, with the count of counties at or above each tier and the loss of each night
FZ = np.empty((M.K, len(GRID), M.N, M.NC), "float32")
for j in range(M.K):
    for i, k in enumerate(GRID): FZ[j, i] = M.fz_forecast(j, float(k))
CNT = (FZ[..., None] >= M.TIERS[None, None, None, None, :]).sum(3).astype(float)        # [lead, k, night, tier]
CNT_AN = (M.FZ_AN[..., None] >= M.TIERS[None, None, :]).sum(1).astype(float)            # [night, tier]
LOSS = np.stack([np.stack([M.loss_per_night(FZ[j, i].astype(float)) for i in range(len(GRID))]) for j in range(M.K)])   # [lead, k, night]
LOSS_AN = M.loss_per_night(M.FZ_AN)
print("arrays", f"{time.time()-t0:.0f}s", flush=True)

def rr(x, n=3):
    x = float(x); return round(x, n) if np.isfinite(x) else None
def freq_ratio(js, i, mask, t=0):
    num = sum(CNT[j, i, mask & M.VALID[:, j], t].sum() for j in js); den = sum(CNT_AN[mask & M.VALID[:, j], t].sum() for j in js); return float(num / den) if den else float("nan")
def loss_ratio(js, i, mask):
    num = sum(LOSS[j, i, mask & M.VALID[:, j] & M.LOSS_NIGHT].sum() for j in js); den = sum(LOSS_AN[mask & M.VALID[:, j] & M.LOSS_NIGHT].sum() for j in js); return float(num / den) if den else float("nan")
def parity_k(fun):
    r = np.array([fun(i) for i in range(len(GRID))])
    if not np.isfinite(r).any(): return None, r
    return float(GRID[int(np.nanargmin(np.abs(r - 1)))]), r                              # ties: the smaller k (first minimum on the ascending grid)

def fit(mask):
    out = {"n_nights": int(mask.sum()), "n_loss_nights": int((mask & M.LOSS_NIGHT).sum()), "per_lead": {}, "band": {}}
    for j, L in enumerate(M.LEADS):
        kf, rf = parity_k(lambda i: freq_ratio([j], i, mask)); kl, rl = parity_k(lambda i: loss_ratio([j], i, mask))
        out["per_lead"][L] = {"k_frequency_parity": kf, "k_loss_parity": kl, "freq_ratio_at": {"k0": rr(rf[gi[0.0]]), "k_star": rr(rf[gi[kf]]), "deployed": rr(rf[gi[M.DEPLOYED[M.band_of(L)]]])},
                              "loss_ratio_at": {"k0": rr(rl[gi[0.0]]), "k_freq": rr(rl[gi[kf]]), "deployed": rr(rl[gi[M.DEPLOYED[M.band_of(L)]]])},
                              "freq_ratio_curve": [rr(x) for x in rf], "loss_ratio_curve": [rr(x) for x in rl]}
    for b, Ls in enumerate(BANDS):
        js = [M.li[L] for L in Ls]; kf, rf = parity_k(lambda i: freq_ratio(js, i, mask)); kl, rl = parity_k(lambda i: loss_ratio(js, i, mask))
        ks = [out["per_lead"][L]["k_frequency_parity"] for L in Ls]
        out["band"][M.BAND_NAME[b]] = {"leads": Ls, "k_frequency_parity": kf, "k_loss_parity": kl, "pooled_freq_ratio_at_k": rr(rf[gi[kf]]), "pooled_loss_ratio_at_k_freq": rr(rl[gi[kf]]),
                                       "per_lead_k_spread": round(max(ks) - min(ks), 1), "spread_over_0.5": bool(max(ks) - min(ks) > 0.5)}
    return out

def test_table(mask, kband):
    """Per lead on the test nights: the calibrated band k, k = 0 and the deployed value."""
    out = {}
    for j, L in enumerate(M.LEADS):
        b = M.band_of(L); m = mask & M.VALID[:, j]; out[L] = {}
        for name, k in (("calibrated", kband[b]), ("none", 0.0), ("deployed", M.DEPLOYED[b])):
            i = gi[float(k)]; d = M.detection(M.FZ_AN[m], FZ[j, i][m].astype(float)); d["k"] = float(k); ml = m & M.LOSS_NIGHT
            d["loss_ratio"] = round(float(LOSS[j, i, ml].sum() / LOSS_AN[ml].sum()), 3) if LOSS_AN[ml].sum() > 0 else None; d["n_loss_nights"] = int(ml.sum()); out[L][name] = d
    return out

def boot(j, i):
    v = np.where(M.VALID[:, j])[0]; idx = rng.integers(0, len(v), (NB, len(v))); fr = CNT[j, i, v, 0][idx].sum(1) / CNT_AN[v, 0][idx].sum(1)
    w = np.where(M.VALID[:, j] & M.LOSS_NIGHT)[0]; idx2 = rng.integers(0, len(w), (NB, len(w))); lr = LOSS[j, i, w][idx2].sum(1) / LOSS_AN[w][idx2].sum(1)
    return {"freq_ratio_elevated": round(float(CNT[j, i, v, 0].sum() / CNT_AN[v, 0].sum()), 3), "freq_ratio_ci95": [round(float(np.percentile(fr, 2.5)), 2), round(float(np.percentile(fr, 97.5)), 2)],
            "loss_ratio": round(float(LOSS[j, i, w].sum() / LOSS_AN[w].sum()), 3), "loss_ratio_ci95": [round(float(np.percentile(lr, 2.5)), 2), round(float(np.percentile(lr, 97.5)), 2)], "n_nights": int(len(v)), "n_loss_nights": int(len(w))}

# for the record: per-cell bias by forecast bin, outcome-selected bias, county level
BINS = [(-99, 0, "<=0"), (0, 3, "0-3"), (3, 6, "3-6"), (6, 10, "6-10"), (10, 15, "10-15"), (15, 99, ">15")]
def boot_mean(vals, mask):
    s = np.where(mask, vals, 0).sum(1); n = mask.sum(1); use = n > 0
    if use.sum() == 0: return None
    s, n = s[use], n[use]; idx = rng.integers(0, len(s), (NB, len(s))); bs = s[idx].sum(1) / n[idx].sum(1)
    return {"mean": round(float(s.sum() / n.sum()), 2), "ci95": [round(float(np.percentile(bs, 2.5)), 2), round(float(np.percentile(bs, 97.5)), 2)], "n_pairs": int(n.sum()), "n_nights": int(use.sum())}
def bias_tables():
    out = {}
    for j, L in enumerate(M.LEADS):
        fc = M.FC[:, j].astype(float); b = fc - M.OBS; ok = np.isfinite(b); F0, tc0 = M.county_F(fc); v = M.VALID[:, j]; expo = M.F_AN > 0
        out[L] = {"all_farmland_cells": boot_mean(b, ok), "by_forecast_bin": {name: boot_mean(b, ok & (fc > lo) & (fc <= hi)) for lo, hi, name in BINS},
                  "outcome_selected_obs_within_1C_of_design": boot_mean(b, ok & (np.abs(M.OBS - M.DESIGN[None, :]) <= 1)),
                  "county": {"coldest_cell_bias_all_nights": round(float(np.nanmean((tc0 - M.TC_AN)[v])), 2), "coldest_cell_bias_exposed": round(float(np.nanmean((tc0 - M.TC_AN)[v][expo[v]])), 2),
                             "F_bias_all_nights": round(float((F0 - M.F_AN)[v].mean()), 3), "F_bias_exposed": round(float((F0 - M.F_AN)[v][expo[v]].mean()), 2), "n_exposed_county_nights": int(expo[v].sum())}}
    return out

ALL = np.ones(M.N, bool); W4, W2 = M.WINTERS[:4], M.WINTERS[4:]; assert W2 == ["2024/2025", "2025/2026"], M.WINTERS
out = {"n_nights": int(M.N), "leads": M.LEADS, "grid": [float(k) for k in GRID], "n_cells": int(M.C), "winters": M.WINTERS, "missing_tmin_night_leads": int((~M.VALID).sum()),
       "tmin_stepped_back_night_leads": int((M.VALID & (M.LA != np.array(M.LEADS)[None, :])).sum()), "night_leads_without_cloud": int((M.VALID & ~M.CLOUD_OK).sum()), "deployed": {"<=132h": 3.0, ">132h": 3.6},
       "analysis_county_nights": {nm: int(CNT_AN[:, t].sum()) for t, nm in enumerate(M.TIER_NAMES)}}
out["six_winters"] = fit(ALL); adopted = [out["six_winters"]["band"][n]["k_frequency_parity"] for n in M.BAND_NAME]
out["adopted"] = {"<=132h": adopted[0], ">132h": adopted[1], "criterion": "tier-frequency parity of the elevated tier, pooled over the leads of the band, six winters"}
out["held_out"] = {}
for name, (cw, tw) in {"A": (W4, W2), "B": (W2, W4)}.items():
    cmask, tmask = np.isin(M.WINTER, cw), np.isin(M.WINTER, tw); f = fit(cmask); kb = [f["band"][n]["k_frequency_parity"] for n in M.BAND_NAME]
    for L in f["per_lead"]: f["per_lead"][L].pop("freq_ratio_curve"); f["per_lead"][L].pop("loss_ratio_curve")
    out["held_out"][name] = {"calibration_winters": cw, "test_winters": tw, "calibration": f, "calibrated_band_k": {"<=132h": kb[0], ">132h": kb[1]}, "test": test_table(tmask, kb)}
    print(name, kb, flush=True)
out["six_winters_at_adopted"] = test_table(ALL, adopted)
out["intervals_at_adopted"] = {L: boot(j, gi[float(adopted[M.band_of(L)])]) for j, L in enumerate(M.LEADS)}
out["bias_tables"] = bias_tables(); out["wall_s"] = round(time.time() - t0)
json.dump(out, open(M.HERE / "calibration.json", "w"), indent=1)

# tables.md
T = ["# BB calibration tables (calibrate.py)\n", f"adopted band values: <=132 h {adopted[0]}, >132 h {adopted[1]} degC (deployed 3.0 / 3.6)\n",
     "## k by lead, six winters\n", "| lead h | k frequency parity | k loss parity | freq ratio k=0 | at k* | deployed | loss ratio k=0 | at k* | deployed |", "|---|---|---|---|---|---|---|---|---|"]
for L in M.LEADS:
    p = out["six_winters"]["per_lead"][L]; T.append(f"| {L} | {p['k_frequency_parity']} | {p['k_loss_parity']} | {p['freq_ratio_at']['k0']} | {p['freq_ratio_at']['k_star']} | {p['freq_ratio_at']['deployed']} | {p['loss_ratio_at']['k0']} | {p['loss_ratio_at']['k_freq']} | {p['loss_ratio_at']['deployed']} |")
for n in M.BAND_NAME:
    b = out["six_winters"]["band"][n]; T.append(f"\nband {n}: k frequency parity {b['k_frequency_parity']} (pooled ratio {b['pooled_freq_ratio_at_k']}), k loss parity {b['k_loss_parity']}, loss ratio at the frequency k {b['pooled_loss_ratio_at_k_freq']}, per-lead spread {b['per_lead_k_spread']}")
T += ["\n## intervals at the adopted values (95% night bootstrap)\n", "| lead h | freq ratio elevated | loss ratio |", "|---|---|---|"]
for L in M.LEADS:
    b = out["intervals_at_adopted"][L]; T.append(f"| {L} | {b['freq_ratio_elevated']} {b['freq_ratio_ci95']} | {b['loss_ratio']} {b['loss_ratio_ci95']} |")
for name in ("A", "B"):
    h = out["held_out"][name]; T += [f"\n## held-out {name}: calibrated on {h['calibration_winters'][0]}-{h['calibration_winters'][-1]} (band k {h['calibrated_band_k']}), tested on {h['test_winters'][0]}-{h['test_winters'][-1]}\n",
          "| lead h | rule | k | freq ratio elevated | state elevated hit/miss/FA | likely | severe | county POD | FAR | CSI | loss ratio (nights) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for L in M.LEADS:
        for r in ("calibrated", "none", "deployed"):
            d = h["test"][L][r]; st = lambda nm: f"{d['state_'+nm]['hits']}/{d['state_'+nm]['misses']}/{d['state_'+nm]['false_alarms']}"
            T.append(f"| {L} | {r} | {d['k']} | {d['freq_ratio_elevated']} | {st('elevated')} | {st('likely')} | {st('severe')} | {d['county_elevated']['POD']} | {d['county_elevated']['FAR']} | {d['county_elevated']['CSI']} | {d['loss_ratio']} ({d['n_loss_nights']}) |")
T += ["\n## per-cell bias NBM - PRISM (degC), six winters, [95% night bootstrap]\n", "| lead h | all farmland cells | outcome-selected | <=0 | 0-3 | 3-6 | 6-10 | 10-15 | >15 |", "|---|---|---|---|---|---|---|---|---|"]
f = lambda r: "-" if r is None else f"{r['mean']:+.2f} [{r['ci95'][0]:+.2f}, {r['ci95'][1]:+.2f}]"
for L in M.LEADS:
    b = out["bias_tables"][L]; T.append(f"| {L} | {f(b['all_farmland_cells'])} | {f(b['outcome_selected_obs_within_1C_of_design'])} | " + " | ".join(f(b["by_forecast_bin"][n]) for _, _, n in BINS) + " |")
open(M.HERE / "tables.md", "w").write("\n".join(T) + "\n"); print("DONE", f"{time.time()-t0:.0f}s", "adopted", adopted)
