"""The values a user sees for one date under the three daily tables (2026-12-09): deployed (storm-total wind on the closest day and its neighbours), per-day wind with the rain
of the day, per-day wind with passage rain. Counts of county-days by tier, the share of them with a recorded tropical cyclone (NCEI Storm Events), the AUC, the county-month
maxima against the deployed table, and one example (Lee County, Irma, 2017-09-09..12). Deployed parameters. Writes daily_values_three_tables.json. Reads only."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); L = V.load_labels(C); dates, cs = C["dates"], C["cs"]
T = {"deployed": np.load(M / "AH_new_S/daily_S_storm_2004_2024.npz", allow_pickle=True), "perday_own_rain": np.load(HERE / "perday_table_2004_2024.npz", allow_pickle=True), "perday_passage_rain": np.load(HERE / "perday_passrain_table_2004_2024.npz", allow_pickle=True), "perday_day_before_rain": np.load(HERE / "perday_prevrain_table_2004_2024.npz", allow_pickle=True)}
Hd = {"deployed": np.load(M / "AH_new_S/daily_H_hazard_2004_2024.npz", allow_pickle=True)["H"].astype(float), "perday_own_rain": T["perday_own_rain"]["H"].astype(float), "perday_passage_rain": T["perday_passage_rain"]["H"].astype(float), "perday_day_before_rain": T["perday_day_before_rain"]["H"].astype(float)}
yTC = L["yTC"].reshape(Hd["deployed"].shape).astype(bool); tier = lambda h: np.digitize(h, V.H_TIERS); names = ["baseline", "elevated", "likely", "severe"]
month = dates.strftime("%Y-%m"); Hm = lambda h: pd.DataFrame(h, index=month, columns=cs).groupby(level=0).max().values
sd = T["perday_own_rain"]["storm_day"].astype(bool); near = sd.any(axis=1); M0 = Hm(Hd["deployed"]); T0 = tier(Hd["deployed"]); out = {}
lee = cs.index("071"); days = [list(dates.strftime("%Y-%m-%d")).index(d) for d in ("2017-09-09", "2017-09-10", "2017-09-11", "2017-09-12")]
for k, H in Hd.items():
    t = tier(H); Mx = Hm(H); pos = (M0 >= 1) | (Mx >= 1)
    out[k] = {"auc_all_county_days": round(V.auc(H.ravel(), yTC.ravel()), 4), "auc_days_with_a_storm_field_in_florida": round(V.auc(H[near].ravel(), yTC[near].ravel()), 4),
              "county_days_by_tier": {n: int((t == i).sum()) for i, n in enumerate(names)}, "county_days_elevated_or_above": int((t >= 1).sum()),
              "share_with_recorded_cyclone_by_tier": {n: round(float(yTC[t == i].mean()), 3) for i, n in enumerate(names)},
              "recorded_cyclone_county_days_at_elevated_or_above": int((yTC & (t >= 1)).sum()), "recorded_cyclone_county_days": int(yTC.sum()),
              "county_days_with_another_tier_than_deployed": int((t != T0).sum()), "county_months_H_ge_1_2_4": [int((Mx >= 1).sum()), int((Mx >= 2).sum()), int((Mx >= 4).sum())],
              "county_month_max_same_tier_as_deployed_where_either_ge_1": round(float((tier(M0)[pos] == tier(Mx)[pos]).mean()), 4),
              "lee_irma_2017-09-09..12": {"wind_ms": [round(float(T[k]["w_day"][d, lee]), 1) for d in days], "rain_z": [round(float(T[k]["r_t"][d, lee]), 2) for d in days], "H": [round(float(H[d, lee]), 2) for d in days]}}
    print(k, json.dumps(out[k]))
json.dump(out, open(HERE / "daily_values_three_tables.json", "w"), indent=1)
