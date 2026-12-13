"""Collects the numbers of the manuscript table "Forecast inputs of each hazard and their check against observed inputs"
(Crop-Agent supplementary.tex, Supplementary Table 4, cited in Methods, Data preparation) from the three forecast tests. Nothing is recomputed here:
every value is read from the result file of its test, and ratios of counts are recomputed from the counts.
Hurricane rows use the lead counted to the target day (AT_nhc_forecast_test/policy_v3_dayahead.json, adopted 2026-11-18), the definition of the freeze and dry-heat rows.
Run: python build_table.py  ->  forecast_table.json, forecast_table.md"""
import json
from pathlib import Path

LM = Path(__file__).resolve().parents[1]
AT = json.loads((LM / "AT_nhc_forecast_test" / "eval_daily_v2.json").read_text())
AT3 = json.loads((LM / "AT_nhc_forecast_test" / "eval_dayahead.json").read_text())
AZ = json.loads((LM / "AZ_freeze_forecast_test" / "eval_freeze_forecast_v2.json").read_text())
BA = json.loads((LM / "BA_dryheat_forecast_test" / "eval_dryheat_forecast_v2.json").read_text())
rows = []


def hurricane(key, label, lead, src=AT3, fname="eval_dayahead.json"):
    x = src["sources"][key]; cs = x["tiers"]["county_storm"]["H>=1"]; sv = x["tiers"]["storm_level"]["H>=4"]; l = x["loss"]
    rows.append({"hazard": "hurricane", "source": label, "lead": lead, "n_storms": x["n_storms"],
                 "county_order": x["ranking"]["per_storm_spearman_H_tiered"]["median"],
                 "elevated_ratio": cs["src_yes"] / cs["ref_yes"], "elevated_counts": [cs["src_yes"], cs["ref_yes"]],
                 "severe_events": sv["ref_yes"], "severe_reached": sv["hits"], "false_alarms": sv["false_alarms"],
                 "loss_ratio": l["sum_S_src_x_liability_musd"] / l["sum_S_ref_x_liability_musd"], "loss_ci95": x["ci95_storm_bootstrap"]["loss_ratio"],
                 "from": f"AT_nhc_forecast_test/{fname} sources.{key}"})


def freeze(lead_h, rule, label, lead):
    x = AZ["by_lead"][str(lead_h)][rule]; t = x["tiers"]; c = t["county_nights_elevated"]; sv = t["state_severe"]
    rows.append({"hazard": "freeze", "source": label, "lead": lead, "n_nights": t["n_nights"],
                 "county_order": x["ranking"]["median_constant_as_0"],
                 "elevated_ratio": c["forecast"] / c["analysis"], "elevated_counts": [c["forecast"], c["analysis"]],
                 "severe_events": sv["events"], "severe_reached": sv["hits"], "false_alarms": sv["false_alarms"],
                 "loss_ratio": x["loss_night"]["ratio"], "loss_ci95": x["loss_night"]["ci95"],
                 "from": f"AZ_freeze_forecast_test/eval_freeze_forecast_v2.json by_lead.{lead_h}.{rule}"})


def dryheat(L, src, label):
    x = BA["by_lead"][str(L)][src]; f = x["tiers"]["frequency"]["elevated"]; sv = x["tiers"]["state_level"]["severe"]
    rows.append({"hazard": "dry heat", "source": label, "lead": f"{L} days", "n_dates": BA["n_dates"],
                 "county_order": x["v1_index"]["spearman_by_date"]["median"],
                 "elevated_ratio": f["n_source"] / f["n_reference"], "elevated_counts": [f["n_source"], f["n_reference"]],
                 "severe_events": sv["hits"] + sv["misses"], "severe_reached": sv["hits"], "false_alarms": sv["false_alarms"],
                 "loss_ratio": x["loss"]["loss_ratio_liability_weighted"], "loss_ci95": x["loss"]["loss_ratio_ci95"],
                 "from": f"BA_dryheat_forecast_test/eval_dryheat_forecast_v2.json by_lead.{L}.{src}"})


for d, lead in ((1, "1 day"), (2, "2 days"), (3, "3 days")): hurricane(f"primary_day_{d}", "NHC forecast wind", lead)
hurricane("era5_only", "reanalysis gusts alone", "none", AT, "eval_daily_v2.json")
for h, lead in ((24, "1 day"), (48, "2 days"), (72, "3 days"), (120, "5 days")): freeze(h, "adopted", "NBM forecast", lead)
for h, lead in ((24, "1 day"), (48, "2 days")): freeze(h, "persistence", "last observed night", lead)
dryheat(7, "nbm_fill", "NBM fill"); dryheat(7, "persistence", "series ended at the last observation")

nb = AT3["nbm_2021_2024"]
text = {"storms_with_official_forecast": {f"day_{d}": AT3["sources"][f"primary_day_{d}"]["n_storms"] for d in (1, 2, 3)},
        "county_wind_MAE_2021_2024_ofcl_vs_nbm": {L: {"n_storms": nb[L]["ofcl"]["n_storms"], "ofcl": nb[L]["ofcl"]["wind"]["MAE_either15"], "nbm": nb[L]["nbm"]["wind"]["MAE_either15"]} for L in ("day_1", "day_2", "day_3")},
        "tmin_shift_degC": AZ["rules"]["adopted"], "freeze_nights": AZ["n_nights"], "dryheat_dates": BA["n_dates"]}
RN = json.loads((LM / "AT_nhc_forecast_test" / "eval_dayahead_rain.json").read_text())["leads"]["day_1"]["sources"]
text["forecast_rain_2021_2024_one_day_ahead"] = {"n_storms": RN["b_nhc_wind_obs_rain"]["n_storms"],
    "loss_ratio_besttrack_wind_forecast_rain": RN["d_besttrack_wind_nbm_rain"]["loss"]["loss_ratio"],
    "loss_ratio_forecast_wind_forecast_rain": RN["c_nhc_wind_nbm_rain"]["loss"]["loss_ratio"], "loss_ci95_forecast_wind_forecast_rain": RN["c_nhc_wind_nbm_rain"]["ci95_storm_bootstrap"]["loss_ratio"],
    "loss_ratio_forecast_wind_observed_rain": RN["b_nhc_wind_obs_rain"]["loss"]["loss_ratio"]}
out = {"table": rows, "text_numbers": text}
Path(__file__).with_name("forecast_table.json").write_text(json.dumps(out, indent=1))
md = ["| hazard | source | lead | county order | elevated tier | severe reached | false alarms | loss (95% interval) |", "|---|---|---|---|---|---|---|---|"]
for r in rows:
    md.append(f"| {r['hazard']} | {r['source']} | {r['lead']} | {r['county_order']:.2f} | {r['elevated_ratio']:.2f} | {r['severe_reached']} of {r['severe_events']} | {r['false_alarms']} | {r['loss_ratio']:.2f} ({r['loss_ci95'][0]:.2f}-{r['loss_ci95'][1]:.2f}) |")
Path(__file__).with_name("forecast_table.md").write_text("\n".join(md) + "\n")
print("\n".join(md)); print(json.dumps(text, indent=1))
