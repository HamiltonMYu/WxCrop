#!/usr/bin/env python3
"""Forecast rain in the hurricane index (policy_rain.json). Sources on the 2021-2024 storms and the windows of eval_daily_v2.py:
(a) best-track wind + observed rain (reference), (b) NHC forecast wind + observed rain (= nbm_2021_2024.lead_L.ofcl of eval_daily_v2.json, checked first),
(c) NHC forecast wind + NBM forecast rain, (d) best-track wind + NBM forecast rain. collect/evaluate are the functions of eval_daily_v2.py, copied unchanged except that the
bootstrap generator is created inside evaluate (seed 0). Inputs: daily_wind.csv, advisory_index.csv, daily_rain_nbm.csv (build_nbm_rain.py). Output eval_rain_forecast.json."""
import json, time, warnings
import numpy as np, pandas as pd
from scipy.stats import spearmanr
import v2_common as V
warnings.filterwarnings("ignore"); t0 = time.time(); NB = 1000; LEADS = [0, 24, 48, 72, 96]
C = V.load("deployed"); W = V.sources(C); D = C["D"]; dates, cs, didx, cidx = C["dates"], C["cs"], C["didx"], C["cidx"]; GROUPS, TIERS = V.GROUPS, V.H_TIERS
mu, sd = C["P"]["r_standardization"]["mean_log1p_rmax"], C["P"]["r_standardization"]["sd_log1p_rmax"]; a_rain = C["a"]
A = pd.read_csv(V.HERE / "advisory_index.csv"); A["advisory"] = pd.to_datetime(A.advisory); TRUE = {src: set(g.storm_id[g.true_lead]) for src, g in A.groupby("source")}; ADV = {(s, src): t for s, src, t in zip(A.storm_id, A.source, A.advisory)}
Sdose = pd.read_csv(V.M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); YM = Sdose.groupby("storm_id").loss_ym.first().to_dict(); NAME = Sdose.groupby("storm_id").storm_name.first().to_dict()
panel = pd.read_csv(V.M / "AB_did_causal/panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); panel["county_code"] = panel.county_code.str.zfill(3); pan = panel.groupby(["county_code", "group", "loss_ym"]).liability.mean()
def liab(sid):
    out = np.full((len(cs), len(GROUPS)), np.nan)
    for ci, c in enumerate(cs):
        for gi, g in enumerate(GROUPS):
            v = pan.get((c, g, YM[sid])); out[ci, gi] = v if v is not None and v > 0 else np.nan
    return out
NBM_STORMS = sorted(pd.read_csv(V.HERE / "daily_wind_nbm.csv", usecols=["storm_id"]).storm_id.unique()); LIAB = {s: liab(s) for s in NBM_STORMS}
DAYS = {k: sorted(set(g.day)) for k, g in D.groupby(["source", "storm_id"])}; DAYS_TRUE = {k: sorted(set(g.day)) for k, g in D[D.true_lead == True].groupby(["source", "storm_id"])}

def HS(w, r_t):   # V.H_daily / V.S_daily with a selectable rain array
    H = (np.maximum(w - C["w0"], 0) / 15) ** C["rho"] * np.exp(a_rain * r_t)
    return H, np.stack([1 - np.exp(-C["th"][i] * C["ph"][g].values[C["doy"] - 1][:, None].clip(0.02, 1) ** C["gamma"] * H) for i, g in enumerate(GROUPS)], axis=-1)
ARR = {}
def arr3(wname, r_t, tag):
    if (wname, tag) not in ARR: ARR[(wname, tag)] = (W[wname],) + HS(W[wname], r_t)
    return ARR[(wname, tag)]
REF = arr3("hurdat_daily", C["r_t"], "obs"); assert np.array_equal(REF[1], V.H_daily(C, W["hurdat_daily"])) and np.array_equal(REF[2], V.S_daily(C, W["hurdat_daily"]))

# ---- functions of eval_daily_v2.py (unchanged apart from the array lookup and the generator)
def window(sid, extra):
    ds = set(DAYS[("hurdat", sid)]) | set(extra); return np.array(sorted(didx[d] for d in ds if d in didx), int)
def collect(arr, storms, days_of):
    out = {k: [] for k in ("w", "H", "S", "w0", "H0", "S0", "L")}
    for sid in storms:
        idx = window(sid, days_of(sid))
        if len(idx) == 0: continue
        vals = [x[idx].max(0) for x in arr] + [x[idx].max(0) for x in REF] + [LIAB[sid]]
        for k, v in zip(("w", "H", "S", "w0", "H0", "S0", "L"), vals): out[k].append(v)
    return {k: np.stack(v) for k, v in out.items()}
def det(a, b):
    h, m, fa = int((a & b).sum()), int((a & ~b).sum()), int((~a & b).sum())
    return {"ref_yes": int(a.sum()), "src_yes": int(b.sum()), "hits": h, "misses": m, "false_alarms": fa, "freq_ratio": round(b.sum() / a.sum(), 3) if a.sum() else None, "POD": round(h / (h + m), 3) if h + m else None, "FAR": round(fa / (h + fa), 3) if h + fa else None, "CSI": round(h / (h + m + fa), 3) if h + m + fa else None}
def rank_by_storm(X):
    r = np.full(len(X["H"]), np.nan)
    for i in range(len(r)):
        if X["H"][i].std() > 0 and X["H0"][i].std() > 0: r[i] = spearmanr(X["H"][i], X["H0"][i])[0]
    return r
def loss_ratio(X, sel=None):
    S, S0, Lb = X["S"], X["S0"], X["L"]
    if sel is not None: S, S0, Lb = S[sel], S0[sel], Lb[sel]
    return float(np.nansum(S * Lb) / np.nansum(S0 * Lb))
def q(x, p): return round(float(np.nanpercentile(x, p)), 3)
def evaluate(X):
    rng = np.random.default_rng(0); n = len(X["H"]); r = {"n_storms": int(n), "n_county_storms": int(n * len(cs))}
    rk = rank_by_storm(X); tiered = (X["H"].max(1) >= 1) | (X["H0"].max(1) >= 1); either15 = (X["w"] >= 15) | (X["w0"] >= 15); dw = X["w"] - X["w0"]
    r["ranking"] = {"per_storm_spearman_H_all": {"median": q(rk, 50), "q25": q(rk, 25), "q75": q(rk, 75), "n_storms_defined": int(np.isfinite(rk).sum())},
                    "per_storm_spearman_H_tiered": ({"median": q(rk[tiered], 50), "q25": q(rk[tiered], 25), "q75": q(rk[tiered], 75), "n_storms": int((tiered & np.isfinite(rk)).sum())} if tiered.any() else None),
                    "pooled_spearman_H": round(float(spearmanr(X["H"].ravel(), X["H0"].ravel())[0]), 3), "pooled_spearman_wind_either15": round(float(spearmanr(X["w"][either15], X["w0"][either15])[0]), 3) if either15.sum() > 5 and X["w"][either15].std() > 0 else None}
    r["wind"] = {"MAE_all": round(float(np.abs(dw).mean()), 2), "bias_all": round(float(dw.mean()), 2), "n_either15": int(either15.sum()), "MAE_either15": round(float(np.abs(dw[either15]).mean()), 2) if either15.any() else None, "bias_either15": round(float(dw[either15].mean()), 2) if either15.any() else None,
                 "n_ref15": int((X["w0"] >= 15).sum()), "MAE_ref15_v1def": round(float(np.abs(dw[X["w0"] >= 15]).mean()), 2) if (X["w0"] >= 15).any() else None}
    tf, tr = np.digitize(X["H"], TIERS), np.digitize(X["H0"], TIERS); u = (tf > 0) | (tr > 0)
    r["tiers"] = {"county_storm": {f"H>={int(t)}": det(X["H0"] >= t, X["H"] >= t) for t in TIERS}, "storm_level": {f"H>={int(t)}": det(X["H0"].max(1) >= t, X["H"].max(1) >= t) for t in TIERS},
                  "union": {"n": int(u.sum()), "same_tier": round(float((tf[u] == tr[u]).mean()), 3), "within_one_tier": round(float((np.abs(tf[u] - tr[u]) <= 1).mean()), 3), "under": round(float((tf[u] < tr[u]).mean()), 3), "over": round(float((tf[u] > tr[u]).mean()), 3)} if u.any() else None,
                  "top_tier_reached": round(float((tf.max(1) >= tr.max(1))[tr.max(1) > 0].mean()), 3) if (tr.max(1) > 0).any() else None, "n_storms_ref_tiered": int((tr.max(1) > 0).sum())}
    ok = np.isfinite(X["L"]); r["loss"] = {"n_rows_with_liability": int(ok.sum()), "loss_ratio": round(loss_ratio(X), 3), "sum_S_ref_x_liability_musd": round(float(np.nansum(X["S0"] * X["L"]) / 1e6), 1), "sum_S_src_x_liability_musd": round(float(np.nansum(X["S"] * X["L"]) / 1e6), 1),
                                           "spearman_S_rows": round(float(spearmanr(X["S"][ok], X["S0"][ok])[0]), 3), "mean_S_ref_rows": round(float(X["S0"][ok].mean()), 4), "mean_S_src_rows": round(float(X["S"][ok].mean()), 4)}
    b = {"rank_median_tiered": [], "freq_ratio_H>=1": [], "freq_ratio_H>=2": [], "loss_ratio": []}
    for _ in range(NB):
        i = rng.integers(0, n, n); ti = tiered[i]; b["rank_median_tiered"].append(np.nanmedian(rk[i][ti]) if ti.any() else np.nan)
        for t in (1, 2):
            a0 = (X["H0"][i] >= t).sum(); b[f"freq_ratio_H>={t}"].append((X["H"][i] >= t).sum() / a0 if a0 else np.nan)
        b["loss_ratio"].append(loss_ratio(X, i))
    r["ci95_storm_bootstrap"] = {k: [q(v, 2.5), q(v, 97.5)] for k, v in b.items()}
    return r

def flat(d, pre=""):
    out = {}
    for k, v in d.items():
        if isinstance(v, dict): out.update(flat(v, pre + k + "."))
        else: out[pre + k] = v
    return out

stored = json.load(open(V.HERE / "eval_daily_v2.json"))["nbm_2021_2024"]
out = {"meta": {"policy": "policy_rain.json", "parameters": C["P"], "phenology": C["ph_path"], "H_tiers": {"elevated": 1.0, "likely": 2.0, "severe": 4.0}, "rain_standardization": {"mu": mu, "sd": sd}, "n_counties": len(cs),
                "monroe": "county 087 has no observed rain in the research table; it keeps the harness value (0 mm) in the main results and takes NBM rain in monroe_nbm_sensitivity"}, "reproduction_check_b": {}, "leads": {}}

# ---- step 1: (b) must reproduce the stored numbers before anything else is computed
B, STORMS, DO = {}, {}, {}
for Lh in LEADS:
    storms = sorted(set(NBM_STORMS) & TRUE[f"lead_{Lh}"]); STORMS[Lh] = storms; DO[Lh] = (lambda s, Lh=Lh: DAYS_TRUE.get((f"lead_{Lh}", s), []))
    B[Lh] = evaluate(collect(arr3(f"strict_lead_{Lh}", C["r_t"], "obs"), storms, DO[Lh])); st = stored[f"lead_{Lh}"]
    assert [f"{NAME.get(s, s)} {s[-4:]}" for s in storms] == st["storms"], (Lh, "storm list differs")
    fa, fb = flat({k: v for k, v in B[Lh].items() if k != "ci95_storm_bootstrap"}), flat({k: v for k, v in st["ofcl"].items() if k != "ci95_storm_bootstrap"})
    assert fa.keys() == fb.keys(); diffs = {k: [fa[k], fb[k]] for k in fa if fa[k] != fb[k]}
    out["reproduction_check_b"][f"lead_{Lh}"] = {"n_storms": len(storms), "n_point_estimates_compared": len(fa), "n_different": len(diffs), "different": diffs, "ci95_here": B[Lh]["ci95_storm_bootstrap"], "ci95_stored": st["ofcl"]["ci95_storm_bootstrap"]}
    print("check (b) lead", Lh, len(storms), "storms;", len(fa), "numbers compared,", len(diffs), "different", flush=True)
assert all(v["n_different"] == 0 for v in out["reproduction_check_b"].values()), "source (b) does not reproduce eval_daily_v2.json"

# ---- step 2: forecast rain
R = pd.read_csv(V.HERE / "daily_rain_nbm.csv", dtype={"county_code": str}); R["county_code"] = R.county_code.str.zfill(3); R["day"] = pd.to_datetime(R.day)
z = np.load(V.IP / "daily_factors.npz", allow_pickle=True); zd = pd.to_datetime(z["dates"]); keep = (zd >= "2004-01-01") & (zd <= "2024-12-31"); OBS = z["values"][keep][..., 1]   # mm, NaN where the table has no rain
assert [str(c) for c in z["counties"]] == cs; HAS_OBS = np.isfinite(OBS).mean(0) > 0.5; print("counties without observed rain:", [c for c, h in zip(cs, HAS_OBS) if not h], flush=True)

def stats(f, o):
    return {"n": int(len(o)), "mean_obs_mm": round(float(o.mean()), 2), "mean_nbm_mm": round(float(f.mean()), 2), "ratio_of_means": round(float(f.mean() / o.mean()), 3) if o.mean() > 0 else None, "bias_mm": round(float((f - o).mean()), 2), "MAE_mm": round(float(np.abs(f - o).mean()), 2),
            "spearman": round(float(spearmanr(f, o)[0]), 3) if len(o) > 5 and f.std() > 0 and o.std() > 0 else None}

for Lh in LEADS:
    storms = STORMS[Lh]; res = {"storms": [f"{NAME.get(s, s)} {s[-4:]}" for s in storms], "advisory_time": {f"{NAME.get(s, s)} {s[-4:]}": str(ADV[(s, f"lead_{Lh}")]) for s in storms}}
    rain_fc = {False: np.nan_to_num(OBS).copy(), True: np.nan_to_num(OBS).copy()}; replaced = np.zeros(len(dates), bool); owner = {}; days_fc = {}; clash = []
    for sid in storms:
        T = ADV[(sid, f"lead_{Lh}")]; idx = window(sid, DO[Lh](sid)); days_fc[sid] = []
        for t in idx:
            d = dates[t]
            if d < T.normalize(): continue          # day ends at or before the advisory: observed rain
            rr = R[(R.lead == Lh) & (R.storm_id == sid) & (R.day == d)]
            assert len(rr) == len(cs), (Lh, sid, d, len(rr))
            v = rr.set_index("county_code").rain_mm.reindex(cs).values
            if t in owner: clash.append([str(d.date()), owner[t], sid]); continue
            owner[t] = sid; replaced[t] = True; days_fc[sid].append(t)
            rain_fc[True][t] = np.where(np.isfinite(v), v, np.expm1(mu))                       # sensitivity: every county takes NBM rain
            rain_fc[False][t] = np.where(HAS_OBS, np.where(np.isfinite(v), v, np.expm1(mu)), 0.0)   # main: Monroe keeps the harness value
    r_fc = {k: (np.log1p(v) - mu) / sd for k, v in rain_fc.items()}; assert np.array_equal(r_fc[False][~replaced], C["r_t"][~replaced])
    res["days"] = {"window_days": int(sum(len(window(s, DO[Lh](s))) for s in storms)), "forecast_rain_days": int(replaced.sum()), "observed_rain_days": int(sum(len(window(s, DO[Lh](s))) for s in storms) - replaced.sum()), "days_claimed_by_two_storms": clash,
                   "max_lead_h_read": int(R[R.lead == Lh].max_lead_h.max()), "fallback_days": int((R[R.lead == Lh].groupby(["storm_id", "day"]).fallback_steps.first() > 0).sum())}
    srcs = {"b_nhc_wind_obs_rain": B[Lh], "c_nhc_wind_nbm_rain": evaluate(collect(arr3(f"strict_lead_{Lh}", r_fc[False], f"fc{Lh}"), storms, DO[Lh])), "d_besttrack_wind_nbm_rain": evaluate(collect(arr3("hurdat_daily", r_fc[False], f"fc{Lh}"), storms, DO[Lh]))}
    res["sources"] = srcs
    res["monroe_nbm_sensitivity"] = {"c_nhc_wind_nbm_rain": evaluate(collect(arr3(f"strict_lead_{Lh}", r_fc[True], f"fcM{Lh}"), storms, DO[Lh])), "d_besttrack_wind_nbm_rain": evaluate(collect(arr3("hurdat_daily", r_fc[True], f"fcM{Lh}"), storms, DO[Lh]))}
    # rain against rain (counties with an observed rain)
    tt = np.nonzero(replaced)[0]; f = rain_fc[False][tt][:, HAS_OBS].ravel(); o = np.nan_to_num(OBS)[tt][:, HAS_OBS].ravel(); rs = {"county_day_all_forecast_days": stats(f, o)}
    rs["by_observed_class"] = {name: {"n": int(m.sum()), "mean_obs_mm": round(float(o[m].mean()), 2), "mean_nbm_mm": round(float(f[m].mean()), 2)} for name, m in (("obs_lt_10mm", o < 10), ("obs_10_50mm", (o >= 10) & (o < 50)), ("obs_ge_50mm", o >= 50)) if m.any()}
    rs["by_forecast_class"] = {name: {"n": int(m.sum()), "mean_obs_mm": round(float(o[m].mean()), 2), "mean_nbm_mm": round(float(f[m].mean()), 2)} for name, m in (("nbm_lt_10mm", f < 10), ("nbm_10_50mm", (f >= 10) & (f < 50)), ("nbm_ge_50mm", f >= 50)) if m.any()}
    wmax_f, wmax_o, tot_f, tot_o, mr_peak, mr_peak_fc, H0pk = [], [], [], [], [], [], []
    for sid in storms:
        idx = window(sid, DO[Lh](sid)); fo = rain_fc[False][idx][:, HAS_OBS]; ob = np.nan_to_num(OBS)[idx][:, HAS_OBS]; wmax_f.append(fo.max(0)); wmax_o.append(ob.max(0))
        ii = np.array(days_fc[sid], int); tot_f.append(rain_fc[False][ii][:, HAS_OBS].sum(0)); tot_o.append(np.nan_to_num(OBS)[ii][:, HAS_OBS].sum(0))
        H0w = REF[1][idx][:, HAS_OBS]; pk = H0w.argmax(0); tp = idx[pk]; cc = np.nonzero(HAS_OBS)[0]
        mr_peak.append(np.exp(a_rain * (r_fc[False][tp, cc] - C["r_t"][tp, cc]))); mr_peak_fc.append(replaced[tp]); H0pk.append(H0w.max(0))
    wmax_f, wmax_o, tot_f, tot_o, mr_peak, mr_peak_fc, H0pk = map(np.concatenate, (wmax_f, wmax_o, tot_f, tot_o, mr_peak, mr_peak_fc, H0pk))
    rs["county_storm_window_max_daily_rain"] = stats(wmax_f, wmax_o); rs["county_storm_total_over_forecast_days"] = stats(tot_f, tot_o); res["rain"] = rs
    mrd = np.exp(a_rain * (r_fc[False][tt][:, HAS_OBS] - C["r_t"][tt][:, HAS_OBS])).ravel(); m_o = np.exp(a_rain * C["r_t"][tt][:, HAS_OBS]).ravel(); m_f = np.exp(a_rain * r_fc[False][tt][:, HAS_OBS]).ravel()
    def ms(x): return {"n": int(len(x)), "mean": round(float(x.mean()), 3), "median": round(float(np.median(x)), 3), "q10": round(float(np.percentile(x, 10)), 3), "q90": round(float(np.percentile(x, 90)), 3)} if len(x) else None
    res["multiplier"] = {"definition": "m = exp(a r~); ratio = m with forecast rain / m with observed rain", "county_day_forecast_days": {"ratio": ms(mrd), "mean_m_observed": round(float(m_o.mean()), 3), "mean_m_forecast": round(float(m_f.mean()), 3)},
                         "county_storm_on_reference_peak_day": {"all": ms(mr_peak), "share_of_peak_days_with_forecast_rain": round(float(mr_peak_fc.mean()), 3), "reference_H_ge_1": ms(mr_peak[H0pk >= 1]), "reference_H_ge_1_forecast_days_only": ms(mr_peak[(H0pk >= 1) & mr_peak_fc]),
                                                                "reference_H_ge_4": ms(mr_peak[H0pk >= 4])}}
    # per storm: county counts at H>=1 and the liability-weighted loss
    ps = []
    Xs = {"b": collect(arr3(f"strict_lead_{Lh}", C["r_t"], "obs"), storms, DO[Lh]), "c": collect(arr3(f"strict_lead_{Lh}", r_fc[False], f"fc{Lh}"), storms, DO[Lh]), "d": collect(arr3("hurdat_daily", r_fc[False], f"fc{Lh}"), storms, DO[Lh])}
    for i, sid in enumerate(storms):
        row = {"storm": f"{NAME.get(sid, sid)} {sid[-4:]}", "advisory": str(ADV[(sid, f"lead_{Lh}")]), "forecast_days": len(days_fc[sid]), "window_days": int(len(window(sid, DO[Lh](sid)))), "n_H>=1_ref": int((Xs["b"]["H0"][i] >= 1).sum()), "maxH_ref": round(float(Xs["b"]["H0"][i].max()), 2),
               "loss_ref_musd": round(float(np.nansum(Xs["b"]["S0"][i] * Xs["b"]["L"][i]) / 1e6), 2)}
        for k, X in Xs.items(): row[f"n_H>=1_{k}"] = int((X["H"][i] >= 1).sum()); row[f"maxH_{k}"] = round(float(X["H"][i].max()), 2); row[f"loss_{k}_musd"] = round(float(np.nansum(X["S"][i] * X["L"][i]) / 1e6), 2)
        ps.append(row)
    res["per_storm"] = ps; out["leads"][f"lead_{Lh}"] = res
    print(f"lead {Lh}: fc days {int(replaced.sum())};", " | ".join(f"{k[0]}: rank {v['ranking']['per_storm_spearman_H_tiered']['median']} freq1 {v['tiers']['county_storm']['H>=1']['freq_ratio']} CSI {v['tiers']['county_storm']['H>=1']['CSI']} sev {v['tiers']['storm_level']['H>=4']['hits']}/{v['tiers']['storm_level']['H>=4']['ref_yes']}+{v['tiers']['storm_level']['H>=4']['false_alarms']}FA loss {v['loss']['loss_ratio']}" for k, v in srcs.items()), flush=True)
out["meta"]["wall_s"] = round(time.time() - t0); json.dump(out, open(V.HERE / "eval_rain_forecast.json", "w"), indent=1, default=float); print("DONE", f"{time.time()-t0:.0f}s")
