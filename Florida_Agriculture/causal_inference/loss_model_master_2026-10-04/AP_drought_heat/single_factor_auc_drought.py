"""Question 1 for the dry-heat line: single-quantity AUC of each candidate quantity against USDM
county-weeks with at least half the county in D2 or worse (2004-2026), same label as select_D.py.
Quantities are oriented so that larger = drier/hotter. Post hoc (2026-11-04), run so that the paper's
first question is answered for dry heat by the same score as for hurricanes, with the deployed
120-day window alongside the 30/90-day ones of select_D. Output: single_factor_auc_drought.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata, spearmanr
HERE = Path(__file__).resolve().parent
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}); d["date"] = pd.to_datetime(d.date)
CANDS = {  # name: column, orientation sign (+1 larger = drier/hotter)
    "spei120_deficit": ("spei120", 1), "spei90_deficit": ("spei90", 1), "spei30_deficit": ("spei30", 1),
    "spi90_precip_only": ("spi90", 1), "spi30_precip_only": ("spi30", 1),
    "zdef90_raw_pet_minus_p": ("zdef90", 1), "zdef30_raw_pet_minus_p": ("zdef30", 1),
    "heat_dd32_z120": ("zheat120", 1), "heat_dd32_z90": ("zheat90", 1), "heat_dd32_z30": ("zheat30", 1),
    "vpd_z120": ("zvpd120", 1), "vpd_z90": ("zvpd90", 1), "vpd_z30": ("zvpd30", 1),
}
for k, (col, s) in CANDS.items(): d[k] = s * d[col]
u = pd.read_csv(HERE / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u["dsci"] = u.D0 + u.D1 + u.D2 + u.D3 + u.D4; u["d2"] = u.D2 >= 50
m = u[(u.date >= "2004-01-01") & (u.date <= "2026-03-31")].merge(d[["county_code", "date"] + list(CANDS)], on=["county_code", "date"], how="inner")
def auc(s, y): ok = np.isfinite(s); s, y = s[ok], y[ok]; rk = rankdata(s); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(s) - n1)))
out = {"n_county_weeks": int(len(m)), "d2_positives": int(m.d2.sum()), "label": "USDM county-week, >=50% area in D2 or worse", "auc": {}}
for k in CANDS:
    out["auc"][k] = {"usdm_D2_auc": round(auc(m[k].values, m.d2.values), 3), "spearman_dsci": round(float(spearmanr(m[k], m.dsci, nan_policy="omit")[0]), 3)}
    print(f"{k:28s} AUC {out['auc'][k]['usdm_D2_auc']:.3f}  DSCI rho {out['auc'][k]['spearman_dsci']:.3f}", flush=True)
json.dump(out, open(HERE / "single_factor_auc_drought.json", "w"), indent=1); print("DONE")
