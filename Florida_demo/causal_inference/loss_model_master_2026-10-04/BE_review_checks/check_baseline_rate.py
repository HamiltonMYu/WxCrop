"""Check 2026-12-13: the share of county-months with insured weather losses in the baseline tier (H < 1) of Fig. 3e, against the share in county-months with no storm wind.
Same county-month table as AM_hazard_H/build_v21_products.py (Y_tail_fix predictions, 2004-2024, county-months with insurance records); the loss indicator is obs = LC x liability > 0.
No storm = the county's storm wind w_h_p90 of the month is 0. Writes check_baseline_rate.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"
z = np.load(AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True); H = z["H"].astype(float); dn = pd.to_datetime(z["dates"]); cs = list(z["counties"])
Hm = pd.DataFrame(H, index=dn, columns=cs).resample("MS").max(); Hm.index = Hm.index.strftime("%Y-%m")
hm = Hm.stack().rename("H").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
u = pd.read_csv(M / "Y_tail_fix/predictions.csv.gz", dtype={"county_code": str}); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u["obs"] = u.LC * u.liability
cm = u.groupby(["county_code", "loss_ym"]).agg(obs=("obs", "sum"), w=("w_h_p90", "first")).reset_index().merge(hm, on=["county_code", "loss_ym"])
def share(m): return {"county_months": int(m.sum()), "share_with_insured_weather_loss": round(float((cm.obs[m] > 0).mean()), 4)}
out = {"all_county_months": int(len(cm)), "baseline_tier_H_below_1": share(cm.H < 1), "no_storm_wind_w_h_p90_equals_0": share(cm.w == 0), "lowest_bin_H_below_0.1": share(cm.H < 0.1)}
json.dump(out, open(HERE / "check_baseline_rate.json", "w"), indent=1); print(json.dumps(out, indent=1))
