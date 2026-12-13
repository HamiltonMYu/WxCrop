"""Table 1 of the WxCrop paper: percentage of weather-caused crop-insurance payouts by hazard family, Florida and nine
south-eastern states, commodity years 2004-2024, from the RMA Cause of Loss files in sources/ (colsom_<year>_gulfatl.txt.gz,
extracted by acquire_regional_rma.sh). Same plan and commodity-group filter as build_regional_label_table.py.
Families: hurricane/tropical; excess moisture/flood; freeze/cold (includes Cold Wet Weather, as the freeze label of
AO_freeze/build_freeze_labels.py does, moved here from excess moisture on 2026-11-05); drought/heat; wind; hail; other weather.
Non-weather causes (price decline, wildlife, plant disease, insects, mycotoxin) are excluded from the denominator.
Writes hazard_shares_table.json. Run with the NASA-Graph-Agent venv."""
import glob, json, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; SRC = HERE / "sources"
ns = {}; exec(open(HERE / "build_regional_label_table.py").read().split("def load(")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{HERE}")'), ns)
COL_COLS, PLANS, GMAP = ns["COL_COLS"], ns["PLANS"], ns["GMAP"]
d = pd.concat([pd.read_csv(f, sep="|", header=None, names=COL_COLS, dtype=str, keep_default_na=False) for f in sorted(glob.glob(str(SRC / "colsom_20*_gulfatl.txt.gz")))], ignore_index=True)
for c in ("cause", "state_code", "county_code", "plan_code", "commodity_code", "commodity_year", "indemnity"): d[c] = d[c].str.strip()
d["commodity_code"] = d.commodity_code.str.zfill(4); d["plan_code"] = d.plan_code.str.zfill(2); d["indemnity_usd"] = pd.to_numeric(d.indemnity, errors="coerce"); d["commodity_year"] = d.commodity_year.astype(int)
d = d[(d.commodity_year >= 2004) & (d.commodity_year <= 2024) & d.plan_code.isin(PLANS) & d.commodity_code.isin(GMAP) & (d.county_code.str.zfill(3) != "999")]
NONW = {"Decline in Price", "Wildlife", "Plant Disease", "Insects", "Mycotoxin (Aflatoxin)", "Mycotoxin"}
FAM = {"hurricane_tropical": {"Hurricane/Tropical Depression", "Hurricane", "Tropical Depression", "Tropical Storm"},
       "excess_moisture_flood": {"Excess Moisture/Precipitation/Rain", "Flood"},
       "freeze_cold": {"Freeze", "Frost", "Cold Winter", "Cold Wet Weather"},
       "drought_heat": {"Drought", "Heat", "Hot Wind", "Failure of Irrigation Supply"},
       "wind_non_cyclone": {"Wind/Excess Wind"}, "hail": {"Hail"}}
out = {"years": "2004-2024", "filter": "plans " + ",".join(sorted(PLANS)) + ", paper commodity groups, county != 999", "non_weather_excluded": sorted(NONW), "families": {k: sorted(v) for k, v in FAM.items()}, "columns": {}}
for label, df in (("Florida", d[d.state_code == "12"]), ("nine_states", d)):
    df = df[~df.cause.isin(NONW)]; tot = df.indemnity_usd.sum(); s = df.groupby("cause").indemnity_usd.sum()
    f = {k: float(s[s.index.isin(v)].sum() / tot * 100) for k, v in FAM.items()}; f["other_weather"] = 100 - sum(f.values())
    out["columns"][label] = {"share_pct": {k: round(v, 3) for k, v in f.items()}, "weather_payouts_usd_billion": round(float(tot / 1e9), 3),
                             "cold_wet_weather_pct": round(float(s.get("Cold Wet Weather", 0) / tot * 100), 3), "by_cause_usd_million": {k: round(float(v / 1e6), 2) for k, v in s.sort_values(ascending=False).items()}}
    print(label, {k: round(v, 1) for k, v in f.items()}, "total $B", round(tot / 1e9, 2))
json.dump(out, open(HERE / "hazard_shares_table.json", "w"), indent=1); print("DONE")
