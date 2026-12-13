"""Adoption (2026-12-09, user decision): the deployed county daily hurricane table becomes the per-day one. County wind of a date is the best-track field of that UTC day
(county p90) where the field is above zero and ERA5 daily maximum gust / 1.3 elsewhere, the rain is that of the day, H and S use the deployed parameters (nothing is refitted here).
The former table (storm-total wind on the day of closest approach and one day either side) is kept beside it as *_3day_superseded.npz. Run once, then
AN_assessment/fit_kappa_claim.py (payout layer on the new monthly maxima) and BF_perday_wind_table_check/rerun_in_place.sh."""
import json, shutil, numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent; AH = HERE.parent / "AH_new_S"
z = np.load(HERE / "perday_table_2004_2024.npz", allow_pickle=True); zo = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); zh = np.load(AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True)
assert "storm_day" not in zo.files, "the deployed table is already the per-day one"
assert list(z["dates"]) == list(zo["dates"]) and list(z["counties"]) == list(zo["counties"]) and list(z["groups"]) == list(zo["groups"]) and np.array_equal(z["r_t"], zo["r_t"])
for f in ("daily_S_storm_2004_2024.npz", "daily_H_hazard_2004_2024.npz"):
    b = AH / f.replace(".npz", "_3day_superseded.npz"); assert not b.exists(); shutil.copy2(AH / f, b)
H_old = zh["H"].astype(float); h_dates, h_counties, h_formula = zh["dates"], zh["counties"], str(zh["formula"])   # read before the file is replaced
RULE = "HURDAT2 best-track field by UTC day, county p90 sustained wind of that day, where the field is above zero; otherwise ERA5 daily max gust / 1.3 (gust-to-sustained factor)"
np.savez_compressed(AH / "daily_S_storm_2004_2024.npz", dates=zo["dates"], counties=zo["counties"], groups=zo["groups"], S=z["S"].astype("float32"), w_day=z["w_day"].astype("float32"), r_t=zo["r_t"],
                    storm_day=z["storm_day"].astype("float32"), wind_rule=RULE, version="v2.1 pressure-law core, per-day wind table (2026-12-09)")
np.savez_compressed(AH / "daily_H_hazard_2004_2024.npz", dates=h_dates, counties=h_counties, H=z["H"].astype("float32"), formula=h_formula + "; per-day wind table (2026-12-09)")
fr = json.load(open(AH / "final_results.json")); assert "claim_layer_v21_3day_table" not in fr; fr["claim_layer_v21_3day_table"] = fr["claim_layer_v21"]; json.dump(fr, open(AH / "final_results.json", "w"), indent=1, default=float)
print("adopted; county-days with another H than before:", int((np.abs(z["H"].astype(float) - H_old) > 1e-3).sum()))
