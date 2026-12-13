"""2026-11-11: rebuild the interface dollar column after the assistant change (expected insurance-equivalent dollars = LC(S) x liability, no P factor).
Same 1,188 county-months as assessment_vs_rma_all_storm_county_months_v2.csv (obs, u1, L copied); exp_ins recomputed by calling assess_storm_risk
on the last day of the month with a window equal to the month length, so H is the monthly maximum and phenology is read on the peak day. Writes _v3.csv."""
import sys, calendar, pandas as pd
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[4]; sys.path.insert(0, str(_ROOT)); sys.path.insert(0, str(_ROOT / "Agents"))
from Agents.Geospatial_Loss_Reporting_Agent import assess_storm_risk
d = pd.read_csv("assessment_vs_rma_all_storm_county_months_v2.csv", dtype={"county_code": str}); d["county_code"] = d.county_code.str.zfill(3)
rows = []
for i, r in d.iterrows():
    y, m = int(r.loss_ym[:4]), int(r.loss_ym[5:7]); nd = calendar.monthrange(y, m)[1]
    try:
        a = assess_storm_risk(r.county_code, f"{y:04d}-{m:02d}-{nd:02d}", nd); e = float(a["totals"]["expected_insurance_equivalent_usd"]); H = a["hazard"]["H_window_max"]
    except Exception as ex:
        e, H = float("nan"), float("nan"); print("ERR", r.county_code, r.loss_ym, ex, flush=True)
    rows.append({"county_code": r.county_code, "loss_ym": r.loss_ym, "H_v2": r.H, "H": H, "tier": r.tier, "exp_ins": e, "exp_ins_v2": r.exp_ins, "obs": r.obs, "u1": r.u1, "L": r.L})
    if i % 100 == 0: print(i, flush=True)
pd.DataFrame(rows).to_csv("assessment_vs_rma_all_storm_county_months_v3.csv", index=False); print("DONE", flush=True)
