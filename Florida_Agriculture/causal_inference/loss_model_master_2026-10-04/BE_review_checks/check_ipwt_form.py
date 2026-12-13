"""Review check 2026-12-02: the equal-weight comparison index of the manuscript (Table 4, 0.351) uses four factors; the same score for the two-factor IPWT form (wind and rain). Rank correlation with the recorded damage fraction on the 1,837 storm county-months, as AH_new_S/fit_new_S.py scores old_equal_weight_S. Factors are the daily county values of _inputs/daily_factors.npz divided by their 95th percentiles (_inputs/candidate.json); the index of a county-month is the largest daily value. This is the algebra of IPWT with this project's normalisation, not the index of Chen et al. (2019) as published."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"
src = open(AH / "fit_new_S.py").read(); ns = {"__name__": "x", "__file__": str(AH / "fit_new_S.py")}
exec(compile(src.split("# ---------- model")[0], str(AH / "fit_new_S.py"), "exec"), ns); p = ns["p"]
z = np.load(M / "_inputs/daily_factors.npz", allow_pickle=True); cand = json.load(open(M / "_inputs/candidate.json"))["q95"]
V = z["values"]; d = pd.to_datetime(z["dates"]); cs = list(z["counties"])
def score(Sd):
    Sm = pd.DataFrame(Sd, index=d, columns=cs).resample("MS").max(); Sm.index = Sm.index.strftime("%Y-%m")
    o = Sm.stack().rename("s").reset_index(); o.columns = ["loss_ym", "county_code", "s"]
    q = p.merge(o, on=["county_code", "loss_ym"], how="left"); st = q.w >= 18
    return {"n": int(st.sum()), "storm_spearman": round(float(spearmanr(q.s[st], q.d_w[st], nan_policy="omit")[0]), 3)}
a, b, h, w = (V[..., 0] / cand["w"], V[..., 1] / cand["r"], V[..., 2] / cand["h"], V[..., 3] / cand["d"])
out = {"four_factors_equal_weights_as_in_manuscript": score(((1 + a) * (1 + b) * (1 + h) * (1 + w) - 1) / 15),
       "wind_and_rain_ipwt_form": score((a + b + a * b) / 2), "wind_factor_alone": score(a),
       "adopted_model_left_out_years": json.load(open(M / "AM_hazard_H/final_loyo_metrics.json"))["storm_spearman"]}
json.dump(out, open(HERE / "check_ipwt_form.json", "w"), indent=1); print(json.dumps(out, indent=1))
