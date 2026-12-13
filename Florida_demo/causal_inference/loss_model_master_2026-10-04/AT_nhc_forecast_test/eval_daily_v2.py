#!/usr/bin/env python3
"""v2 evaluation of the NHC official-forecast test (policy_v2.json): forecast-driven index and loss against the best-track-driven index and loss, every county of every storm, with baselines.
Inputs: daily_wind.csv, daily_wind_nbm.csv (2026-10-11 builds, not committed), advisory_index.csv (build_advisory_index.py). Deployed parameters, no refit. Output eval_daily_v2.json."""
import json, time, warnings
import numpy as np, pandas as pd
from scipy.stats import spearmanr
import v2_common as V
warnings.filterwarnings("ignore"); t0 = time.time(); rng = np.random.default_rng(0); NB = 1000
C = V.load("deployed"); L = V.load_labels(C); W = V.sources(C); D = C["D"]; dates, cs, didx, cidx = C["dates"], C["cs"], C["didx"], C["cidx"]; GROUPS, TIERS = V.GROUPS, V.H_TIERS
A = pd.read_csv(V.HERE / "advisory_index.csv"); TRUE = {src: set(g.storm_id[g.true_lead]) for src, g in A.groupby("source")}
STORMS = sorted(D[D.source == "hurdat"].storm_id.unique()); assert len(STORMS) == 98
Sdose = pd.read_csv(V.M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); YM = Sdose.groupby("storm_id").loss_ym.first().to_dict(); NAME = Sdose.groupby("storm_id").storm_name.first().to_dict()
pan = L["panel"].groupby(["county_code", "group", "loss_ym"]).liability.mean()
def liab(sid):
    out = np.full((len(cs), len(GROUPS)), np.nan)
    for ci, c in enumerate(cs):
        for gi, g in enumerate(GROUPS):
            v = pan.get((c, g, YM[sid])); out[ci, gi] = v if v is not None and v > 0 else np.nan
    return out
LIAB = {s: liab(s) for s in STORMS}
DAYS = {k: sorted(set(g.day)) for k, g in D.groupby(["source", "storm_id"])}; DAYS_TRUE = {k: sorted(set(g.day)) for k, g in D[D.true_lead == True].groupby(["source", "storm_id"])}
HD = {k: V.H_daily(C, w) for k, w in W.items()}; SD = {k: V.S_daily(C, w) for k, w in W.items()}; print("arrays", list(W), f"{time.time()-t0:.0f}s", flush=True)

def window(sid, extra):   # union of best-track days and the source's own days for this storm, as indices
    ds = set(DAYS[("hurdat", sid)]) | set(extra); return np.array(sorted(didx[d] for d in ds if d in didx), int)
def storm_values(arr, sid, idx):
    return W[arr][idx].max(0) if isinstance(arr, str) else arr[0][idx].max(0), (HD[arr][idx].max(0) if isinstance(arr, str) else arr[1][idx].max(0)), (SD[arr][idx].max(0) if isinstance(arr, str) else arr[2][idx].max(0))

def collect(arr, storms, days_of):
    """Stack per-storm county values of a source and of the reference over the same windows."""
    out = {k: [] for k in ("w", "H", "S", "w0", "H0", "S0", "L")}
    for sid in storms:
        idx = window(sid, days_of(sid))
        if len(idx) == 0: continue
        w, H, S = storm_values(arr, sid, idx); w0, H0, S0 = storm_values("hurdat_daily", sid, idx)
        for k, v in zip(("w", "H", "S", "w0", "H0", "S0", "L"), (w, H, S, w0, H0, S0, LIAB[sid])): out[k].append(v)
    return {k: np.stack(v) for k, v in out.items()}

def det(a, b):   # a = reference yes, b = source yes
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
    n = len(X["H"]); r = {"n_storms": int(n), "n_county_storms": int(n * len(cs))}
    rk = rank_by_storm(X); tiered = (X["H"].max(1) >= 1) | (X["H0"].max(1) >= 1); either15 = (X["w"] >= 15) | (X["w0"] >= 15); dw = X["w"] - X["w0"]
    r["ranking"] = {"per_storm_spearman_H_all": {"median": q(rk, 50), "q25": q(rk, 25), "q75": q(rk, 75), "n_storms_defined": int(np.isfinite(rk).sum())},
                    "per_storm_spearman_H_tiered": ({"median": q(rk[tiered], 50), "q25": q(rk[tiered], 25), "q75": q(rk[tiered], 75), "n_storms": int((tiered & np.isfinite(rk)).sum())} if tiered.any() else None),
                    "pooled_spearman_H": round(float(spearmanr(X["H"].ravel(), X["H0"].ravel())[0]), 3), "pooled_spearman_wind_either15": round(float(spearmanr(X["w"][either15], X["w0"][either15])[0]), 3) if either15.sum() > 5 else None}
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

out = {"meta": {"policy": "policy_v2.json", "parameters": C["P"], "phenology": C["ph_path"], "H_tiers": {"elevated": 1.0, "likely": 2.0, "severe": 4.0}, "wind_at_tier_edges_ms": [round(C["w0"] + 15 * np.sqrt(t), 2) for t in TIERS], "n_storms": len(STORMS), "n_counties": len(cs),
                "storms_with_advisory": {src: len(s) for src, s in TRUE.items()}, "rain": "observed for every source"}, "sources": {}, "era5_on_same_storms": {}}
# reference against the deployed research table (storm-month maximum H of the 98 storm months)
zh = np.load(V.AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True); Hdep = pd.DataFrame(zh["H"], index=pd.to_datetime(zh["dates"]), columns=[str(c) for c in zh["counties"]]).reindex(index=dates, columns=cs).values; a_, b_ = [], []
for sid in STORMS:
    idx = window(sid, []); a_.append(HD["hurdat_daily"][idx].max(0)); b_.append(Hdep[idx].max(0))
a_, b_ = np.concatenate(a_), np.concatenate(b_); out["reference_vs_deployed_table"] = {"note": "storm-window maximum county H: this harness (best-track field by UTC day) vs AH_new_S/daily_H_hazard_2004_2024.npz (storm maximum on closest approach +-1 day)", "spearman": round(float(spearmanr(a_, b_)[0]), 3),
    "median_abs_diff": round(float(np.median(np.abs(a_ - b_))), 3), "tier_same": round(float((np.digitize(a_, TIERS) == np.digitize(b_, TIERS)).mean()), 3), "n_ge1_harness": int((a_ >= 1).sum()), "n_ge1_table": int((b_ >= 1).sum())}
plan = [("ofcl_analysis", "ofcl_analysis", sorted(TRUE["analysis"]), lambda s: DAYS.get(("analysis", s), []))]
for Lh in V.LEADS:
    plan.append((f"strict_lead_{Lh}", f"strict_lead_{Lh}", sorted(TRUE[f"lead_{Lh}"]), (lambda s, Lh=Lh: DAYS_TRUE.get((f"lead_{Lh}", s), []))))
for Lh in V.LEADS:
    plan.append((f"fallback_lead_{Lh}", f"ofcl_lead_{Lh}", STORMS, (lambda s, Lh=Lh: DAYS.get((f"lead_{Lh}", s), []))))
plan.append(("era5_only", "era5_only", STORMS, lambda s: []))
for name, arr, storms, days_of in plan:
    X = collect(arr, storms, days_of); r = evaluate(X); r["external_labels"] = V.external(C, L, SD[arr]); out["sources"][name] = r
    if name.startswith("strict") or name == "ofcl_analysis":
        out["era5_on_same_storms"][name] = evaluate(collect("era5_only", storms, days_of))   # same storms and same windows, model-analysis wind instead of the forecast
    print(name, r["n_storms"], "rank", r["ranking"]["per_storm_spearman_H_tiered"], "freq1", r["tiers"]["county_storm"]["H>=1"]["freq_ratio"], "loss", r["loss"]["loss_ratio"], f"{time.time()-t0:.0f}s", flush=True)
out["sources"]["hurdat_daily"] = {"external_labels": V.external(C, L, SD["hurdat_daily"])}
# storms with an advisory at a lead whose forecast field never reached 10 m/s in Florida
out["meta"]["true_lead_storms_without_forecast_field_rows"] = {f"lead_{Lh}": sorted(s for s in TRUE[f"lead_{Lh}"] if (f"lead_{Lh}", s) not in DAYS_TRUE) for Lh in V.LEADS}

# NHC forecast against the model forecast (NBM gust/1.3), 2021-2024 storms
N = pd.read_csv(V.HERE / "daily_wind_nbm.csv", dtype={"county_code": str}); N["county_code"] = N.county_code.str.zfill(3); N["day"] = pd.to_datetime(N.day); nb = {}
for Lh in V.LEADS:
    w = V.w_daily(C, N[N.lead == Lh]); arr = (w, V.H_daily(C, w), V.S_daily(C, w)); storms = sorted(set(N.storm_id) & TRUE[f"lead_{Lh}"])
    if len(storms) < 3: nb[f"lead_{Lh}"] = {"storms": storms, "note": "fewer than 3 storms"}; continue
    do = (lambda s, Lh=Lh: DAYS_TRUE.get((f"lead_{Lh}", s), []))
    nb[f"lead_{Lh}"] = {"storms": [f"{NAME.get(s, s)} {s[-4:]}" for s in storms], "ofcl": evaluate(collect(f"strict_lead_{Lh}", storms, do)), "nbm": evaluate(collect(arr, storms, lambda s: [])), "era5": evaluate(collect("era5_only", storms, lambda s: []))}
    print("NBM lead", Lh, len(storms), "MAE15 ofcl/nbm", nb[f"lead_{Lh}"]["ofcl"]["wind"]["MAE_either15"], nb[f"lead_{Lh}"]["nbm"]["wind"]["MAE_either15"], flush=True)
out["nbm_2021_2024"] = nb
# post hoc sensitivity (policy addendum): no model-analysis wind on best-track storm days for which the strict-lead forecast has no storm field
sens = {}; strict_days_all = {Lh: set(D[(D.source == f"lead_{Lh}") & (D.true_lead == True)].day) for Lh in V.LEADS}
for Lh in V.LEADS:
    w = W[f"strict_lead_{Lh}"].copy(); nz = 0
    for sid in sorted(TRUE[f"lead_{Lh}"]):
        fdays = set(DAYS_TRUE.get((f"lead_{Lh}", sid), []))
        for dd in DAYS[("hurdat", sid)]:
            if dd not in fdays and dd not in strict_days_all[Lh] and dd in didx: w[didx[dd], :] = 0.0; nz += 1
    arr = (w, V.H_daily(C, w), V.S_daily(C, w)); r = evaluate(collect(arr, sorted(TRUE[f"lead_{Lh}"]), (lambda s, Lh=Lh: DAYS_TRUE.get((f"lead_{Lh}", s), [])))); r["storm_days_zeroed"] = nz; sens[f"strict_lead_{Lh}"] = r
    print("zero-wind sensitivity", Lh, nz, "freq1", r["tiers"]["county_storm"]["H>=1"]["freq_ratio"], "loss", r["loss"]["loss_ratio"], "MAE15", r["wind"]["MAE_either15"], flush=True)
out["sensitivity_zero_wind_where_no_forecast_field"] = sens; out["meta"]["wall_s"] = round(time.time() - t0)
json.dump(out, open(V.HERE / "eval_daily_v2.json", "w"), indent=1, default=float); print("DONE", f"{time.time()-t0:.0f}s")
