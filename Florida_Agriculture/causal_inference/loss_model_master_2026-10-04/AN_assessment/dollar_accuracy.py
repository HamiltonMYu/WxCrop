"""Dollar accuracy of the two dollar outputs against recorded RMA weather-cause indemnities, 2004-2024 storm county-months (monthly max H >= 1), reproducibly.
u1 = retrospective insurance model (U1 v6), exp_ins = the interface's expected insurance-equivalent dollars on the peak day (assessment_vs_rma_all_storm_county_months_v2.csv,
after the 2026-10-10 deductible fix). Shares are two-sided: pred/obs within [1/k, k]. Writes dollar_accuracy.json. 2026-10-21: the 99% / 95% quoted on 2026-10-11 as 'within one order of magnitude' was (chat transcript 0becb4f9, 2026-10-11 23:10 UTC)
the share of county-months whose power-of-ten class, floor(log10 of the dollars), equals or neighbours that of the payout. That criterion admits gaps of up to a hundredfold
(predicted $100k against a recorded $9.9M counts as adjacent classes), so it is reported here as 'adjacent_decade_class' and must not be described as a factor of ten;
the two-sided factor-of-ten share is 'within_10x'."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
import sys
SRC = sys.argv[1] if len(sys.argv) > 1 else "assessment_vs_rma_all_storm_county_months_v2.csv"; OUTN = sys.argv[2] if len(sys.argv) > 2 else "dollar_accuracy.json"
d = pd.read_csv(HERE / SRC, dtype={"county_code": str}); s = d[d.obs > 1e5]; out = {"n_county_months_obs_gt_100k": int(len(s))}
for name, col in (("retrospective_u1", "u1"), ("daily_interface", "exp_ins")):
    r = s[col] / s.obs; mod = s[(s.H >= 1) & (s.H < 4)]; rm = mod[col] / mod.obs
    dec = lambda v: np.floor(np.log10(np.maximum(v, 1)))
    out[name] = {"same_decade_class": round(float((dec(s[col]) == dec(s.obs)).mean()), 3), "adjacent_decade_class": round(float((np.abs(dec(s[col]) - dec(s.obs)) <= 1).mean()), 3), "within_2x": round(float(((r >= 0.5) & (r <= 2)).mean()), 3), "within_5x": round(float(((r >= 0.2) & (r <= 5)).mean()), 3), "within_10x": round(float(((r >= 0.1) & (r <= 10)).mean()), 3),
                 "median_ratio": round(float(r.median()), 3), "moderate_H1_4": {"n": int(len(mod)), "median_ratio": round(float(rm.median()), 3), "share_below_half": round(float((rm < 0.5).mean()), 3)}}
    print(name, out[name])
out["source"] = SRC; json.dump(out, open(HERE / OUTN, "w"), indent=1)
