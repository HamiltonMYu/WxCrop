#!/usr/bin/env python3
"""Evaluate the forecast county Fz_C (county_night_forecast.csv) against the analysis table, per policy.json. Writes eval_freeze_forecast.json."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr
ROOT = Path(__file__).resolve().parents[4]; sys.path.insert(0, str(ROOT))
from Agents.Fz_Tiers import ELEVATED, LIKELY, SEVERE
HERE = Path(__file__).resolve().parent; AO = HERE.parent / "AO_freeze"
TIERS = np.array([ELEVATED, LIKELY, SEVERE]); LEADS = [12, 24, 48, 72, 120, 168]
P = json.loads((AO / "fit_freeze_layer.json").read_text())["params"]
z = np.load(AO / "daily_freeze_2004_2026.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"].astype(str)); codes = [str(c) for c in z["counties"]]
A = pd.DataFrame({"night": np.repeat(dates.strftime("%Y-%m-%d"), len(codes)), "county_code": np.tile(codes, len(dates)), "F_an": z["F"].ravel(), "tmin_an": z["tmin_cold"].ravel(), "mult_an": z["tcc_mult"].ravel()})
A["Fz_an"] = A.F_an * np.sqrt(A.mult_an)
R = pd.read_csv(HERE / "county_night_forecast.csv", dtype={"county_code": str}); R["county_code"] = R.county_code.str.zfill(3)
R = R.merge(A, on=["night", "county_code"], how="left"); assert R.Fz_an.notna().all()
tier = lambda x: np.digitize(np.asarray(x, float), TIERS)
rng = np.random.default_rng(0)
def agree_boot(df, col):
    nights = df.night.unique(); per = df.groupby("night").apply(lambda g: float((tier(g[col]) == tier(g.Fz_an)).mean())).reindex(nights).values
    bs = [np.mean(rng.choice(per, len(per))) for _ in range(1000)]; return [round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)]
out = {"n_freeze_nights": int(R[R.set == "a"].night.nunique()), "n_all_nights_lead48": int(R[R.lead_h == 48].night.nunique()), "leads": {}}
a = R[R.set == "a"]
for L in LEADS:
    d = a[a.lead_h == L]; res = {"n_nights": int(d.night.nunique()), "n_county_nights": int(len(d)), "lead_actual_mean_h": round(float(d.lead_actual_h.mean()), 1), "cloud_missing_share": round(float(d.issue_cloud.isna().mean()), 3)}
    for var in ("deb", "raw"):
        Fz, tm, F = d[f"Fz_{var}"], d[f"tmin_{var}"], d[f"F_{var}"]; pos = d.Fz_an > 0
        e = (tm - d.tmin_an); eF = (F - d.F_an)
        sp = d.groupby("night").apply(lambda g: spearmanr(g[f"Fz_{var}"], g.Fz_an)[0] if g.Fz_an.std() > 0 and g[f"Fz_{var}"].std() > 0 else np.nan).dropna()
        ta, tf = tier(d.Fz_an), tier(Fz)
        top_an = d.groupby("night").Fz_an.max(); top_fc = d.groupby("night")[f"Fz_{var}"].max()
        res[var] = {"tmin_MAE_all": round(float(e.abs().mean()), 2), "tmin_bias_all": round(float(e.mean()), 2), "tmin_MAE_pos": round(float(e[pos].abs().mean()), 2), "tmin_bias_pos": round(float(e[pos].mean()), 2),
                    "F_bias_all": round(float(eF.mean()), 2), "F_bias_pos": round(float(eF[pos].mean()), 2), "F_MAE_pos": round(float(eF[pos].abs().mean()), 2),
                    "spearman_median": round(float(sp.median()), 3), "spearman_IQR": [round(float(sp.quantile(0.25)), 3), round(float(sp.quantile(0.75)), 3)], "spearman_n_nights": int(len(sp)),
                    "tier_agree": round(float((ta == tf).mean()), 3), "tier_agree_ci95": agree_boot(d, f"Fz_{var}"), "tier_under": round(float((tf < ta).mean()), 3), "tier_over": round(float((tf > ta).mean()), 3),
                    "tier_agree_pos": round(float((ta == tf)[pos.values].mean()), 3), "tier_under_pos": round(float((tf < ta)[pos.values].mean()), 3),
                    "state_top_tier_exact": round(float((tier(top_an) == tier(top_fc)).mean()), 3), "state_top_tier_reached": round(float((tier(top_fc) >= tier(top_an)).mean()), 3),
                    "state_elevated_hit": round(float((top_fc >= ELEVATED).mean()), 3)}
    out["leads"][L] = res; print(L, json.dumps(res), flush=True)
# set (b): detection at lead 48 over all Nov-Mar nights
b = R[R.lead_h == 48]; det = {}
for name, thr in (("elevated", ELEVATED), ("likely", LIKELY), ("severe", SEVERE)):
    for var in ("deb", "raw"):
        an = b.groupby("night").Fz_an.max() >= thr; fc = b.groupby("night")[f"Fz_{var}"].max() >= thr
        det[f"{name}_{var}"] = {"n_nights": int(len(an)), "hits": int((an & fc).sum()), "misses": int((an & ~fc).sum()), "false_alarms": int((~an & fc).sum()), "correct_negatives": int((~an & ~fc).sum()),
                                "POD": round(float((an & fc).sum() / max(an.sum(), 1)), 3), "FAR": round(float((~an & fc).sum() / max(fc.sum(), 1)), 3)}
out["detection_lead48_all_nights"] = det; print(json.dumps(det, indent=0))
# end-to-end at lead 48 on the winter panel 2021-01..2024-12
pan = pd.read_csv(AO / "panel_prism_winter.csv.gz", dtype={"county_code": str}); pan["county_code"] = pan.county_code.str.zfill(3)
pan = pan[(pan.loss_ym >= "2021-01") & (pan.loss_ym <= "2024-12") & pan.month.isin([11, 12, 1, 2, 3])].copy()
b2 = b.copy(); b2["loss_ym"] = b2.night.str[:7]; mon = b2.groupby(["county_code", "loss_ym"]).agg(Fz_fc=("Fz_deb", "max"), Fz_fc_raw=("Fz_raw", "max"), Fz_an=("Fz_an", "max"), n_nights=("night", "nunique")).reset_index()
pan = pan.merge(mon, on=["county_code", "loss_ym"], how="left"); cov = pan.n_nights.notna()
pan = pan[cov].copy(); ex = (pan.F > 0).values
def S_of(fz):
    th = pan.group.map(P["theta"]).values; return 1 - np.exp(-th * pan.phi.values ** P["gamma"] * np.asarray(fz, float) ** 2)
e2e = {"n_rows": int(len(pan)), "n_exposed": int(ex.sum()), "n_exposed_with_loss": int((ex & (pan.d_f > 0).values).sum()), "months_covered_full": sorted(pan.loss_ym.unique().tolist())[:3] + ["..."],
       "note": "Fz_month = max over Nov-Mar nights of county Fz_C; S = 1-exp(-theta phi^gamma Fz_month^2), deployed params, no refit; exposed = analysis panel F > 0; the panel's own Fz uses z_TCC at the peak night, so analysis_table S differs slightly from the fitted panel S"}
for name, fz in (("analysis_table", pan.Fz_an), ("forecast_48h_debiased", pan.Fz_fc), ("forecast_48h_raw", pan.Fz_fc_raw)):
    S = S_of(fz.fillna(0)); w = pan.liability.values; d = pan.d_f.values
    e2e[name] = {"spearman_exposed": round(float(spearmanr(S[ex], d[ex])[0]), 3), "ratio_exposed": round(float((S[ex] * w[ex]).sum() / (d[ex] * w[ex]).sum()), 3),
                 "spearman_vs_analysis_S_exposed": round(float(spearmanr(S[ex], S_of(pan.Fz_an)[ex])[0]), 3)}
    for g in ("citrus", "vegetable", "other_fruit"):
        m = ex & (pan.group == g).values; e2e[name][g] = {"n": int(m.sum()), "spearman": round(float(spearmanr(S[m], d[m])[0]), 3), "ratio": round(float((S[m] * w[m]).sum() / max((d[m] * w[m]).sum(), 1e-9)), 2)}
out["end_to_end_lead48"] = e2e; print(json.dumps(e2e, indent=0))
json.dump(out, open(HERE / "eval_freeze_forecast.json", "w"), indent=1, default=float); print("DONE")
