#!/usr/bin/env python3
"""BA. Metrics of policy.json from county_date_dz.csv and filled_days.csv.gz -> eval_dryheat_forecast.json.
Run from anywhere: /path/to/WxCrop/.venv/bin/python <this file>"""
import json
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; rng = np.random.default_rng(20261117)
R = pd.read_csv(HERE / "county_date_dz.csv", dtype={"county_code": str}); F = pd.read_csv(HERE / "filled_days.csv.gz", dtype={"county_code": str}); info = json.load(open(HERE / "build_info.json"))

def agree(df, col):
    same = (df[col] == df.tier_ref); return {"n": int(len(df)), "same_tier": round(float(same.mean()), 3), "under": round(float((df[col] < df.tier_ref).mean()), 3), "over": round(float((df[col] > df.tier_ref).mean()), 3)}
def boot(df, col, n=1000):
    dates = df.date.unique(); g = {d: x for d, x in df.groupby("date")}; vals = []
    for _ in range(n):
        s = rng.choice(dates, len(dates), replace=True); sub = pd.concat([g[d] for d in s]); vals.append(float((sub[col] == sub.tier_ref).mean()))
    return [round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)]
def block(df, var):
    dz = df[f"dz_{var}"]; tier = f"tier_{var}"; e = dz - df.dz_ref
    rho = []; const = 0
    for d, g in df.groupby("date"):
        if g.dz_ref.nunique() < 2 or g[f"dz_{var}"].nunique() < 2: const += 1; continue
        rho.append(spearmanr(g.dz_ref, g[f"dz_{var}"])[0])
    rho = np.array(rho); hi = df[df.tier_ref >= 2]
    return {"dz_MAE": round(float(e.abs().mean()), 4), "dz_bias": round(float(e.mean()), 4), "dz_MAE_ref_tier_ge2": round(float((hi[f"dz_{var}"] - hi.dz_ref).abs().mean()), 4) if len(hi) else None,
            "spearman_by_date": {"median": round(float(np.median(rho)), 3), "q25": round(float(np.percentile(rho, 25)), 3), "q75": round(float(np.percentile(rho, 75)), 3), "n_dates": int(len(rho)), "dates_skipped_constant": int(const)},
            "tier_all": agree(df, tier) | {"ci95_same_tier": boot(df, tier)},
            "tier_ref_ge2": (agree(hi, tier) | {"ci95_same_tier": boot(hi, tier)}) if len(hi) else {"n": 0},
            "share_ref_tier_ge2": round(float((df.tier_ref >= 2).mean()), 3)}
out = {"policy": "policy.json", "build": {k: info[k] for k in ("stride_days", "jobs", "table_check_max_abs_diff", "wall_s")}, "n_dates": int(R.date.nunique()), "errors": info["errors"], "missing_fields": len(info["missing_fields"]),
       "fill_sources": R.groupby("lead").sources.value_counts().unstack(fill_value=0).to_dict(orient="index"), "by_lead": {}}
for L, df in R.groupby("lead"):
    out["by_lead"][int(L)] = {"nbm_fill": block(df, "nbm"), "persistence": block(df, "persist")}
# filled-day skill by horizon
F["P_err"] = F.P_nbm - F.P_obs; F["dd32_err"] = F.dd32_nbm - F.dd32_obs; F["PET_err"] = F.PET_clim - F.PET_obs
hz = {}
for h, g in F.drop_duplicates(["day", "county_code", "horizon"]).groupby("horizon"):
    hz[int(h)] = {"n_county_days": int(len(g)), "P_MAE_mm": round(float(g.P_err.abs().mean()), 2), "P_bias_mm": round(float(g.P_err.mean()), 2), "P_obs_mean_mm": round(float(g.P_obs.mean()), 2),
                  "P_spearman": round(float(spearmanr(g.P_obs, g.P_nbm)[0]), 3), "dd32_MAE": round(float(g.dd32_err.abs().mean()), 3), "dd32_bias": round(float(g.dd32_err.mean()), 3), "dd32_obs_mean": round(float(g.dd32_obs.mean()), 3),
                  "PET_clim_MAE_mm": round(float(g.PET_err.abs().mean()), 2), "PET_clim_bias_mm": round(float(g.PET_err.mean()), 2)}
out["filled_day_skill_by_horizon"] = hz
# sums over the L filled days (what enters the 120/30-day balances)
sm = {}
for L, g in F.groupby("lead"):
    s = g.groupby(["date", "county_code"])[["P_obs", "P_nbm", "dd32_obs", "dd32_nbm", "PET_obs", "PET_clim"]].sum()
    sm[int(L)] = {"P_sum_MAE_mm": round(float((s.P_nbm - s.P_obs).abs().mean()), 2), "P_sum_bias_mm": round(float((s.P_nbm - s.P_obs).mean()), 2), "P_sum_obs_mean_mm": round(float(s.P_obs.mean()), 2), "P_sum_spearman": round(float(spearmanr(s.P_obs, s.P_nbm)[0]), 3),
                  "dd32_sum_MAE": round(float((s.dd32_nbm - s.dd32_obs).abs().mean()), 3), "dd32_sum_bias": round(float((s.dd32_nbm - s.dd32_obs).mean()), 3), "PET_sum_bias_mm": round(float((s.PET_clim - s.PET_obs).mean()), 2)}
out["filled_window_sums_by_lead"] = sm
json.dump(out, open(HERE / "eval_dryheat_forecast.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k in ("build", "n_dates", "errors", "missing_fields")}, indent=1))
for L, v in out["by_lead"].items():
    for var in ("nbm_fill", "persistence"):
        b = v[var]; print(f"L={L} {var:11s} MAE {b['dz_MAE']:.3f} bias {b['dz_bias']:+.3f} rho {b['spearman_by_date']['median']:.3f} tier {b['tier_all']['same_tier']:.3f} {b['tier_all']['ci95_same_tier']} under {b['tier_all']['under']:.3f} over {b['tier_all']['over']:.3f} | ref>=2 n={b['tier_ref_ge2'].get('n')} same {b['tier_ref_ge2'].get('same_tier')} under {b['tier_ref_ge2'].get('under')}")
print(json.dumps(hz, indent=0)); print(json.dumps(sm, indent=0))
