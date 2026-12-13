#!/usr/bin/env python3
"""County yield + production series 2000-2025 for 5 states x 4 crops via Quick Stats API (key from repo .env, never written to outputs)."""
import json, time, hashlib, requests, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; CACHE = HERE / "cache"
key = [l.split("=", 1)[1].strip().strip('"').strip("'") for l in Path("/path/to/WxCrop/.env").read_text().splitlines() if l.startswith("QUICKSTATS_API_KEY")][0]
CROPS = {"COTTON": {"commodity_desc": "COTTON", "class_desc": "UPLAND"}, "PEANUTS": {"commodity_desc": "PEANUTS", "class_desc": "ALL CLASSES"}, "CORN": {"commodity_desc": "CORN", "util_practice_desc": "GRAIN"}, "SOYBEANS": {"commodity_desc": "SOYBEANS"}}
STATES = ["FL", "GA", "AL", "SC", "NC"]; frames = []; reg = []
for st in STATES:
    for crop, filt in CROPS.items():
        for stat in ["YIELD", "PRODUCTION"]:
            name = f"{st}_{crop}_{stat}"; cp = CACHE / f"{name}.json"
            if not cp.exists():
                params = {"key": key, "source_desc": "SURVEY", "agg_level_desc": "COUNTY", "state_alpha": st, "statisticcat_desc": stat, "freq_desc": "ANNUAL", "reference_period_desc": "YEAR", "year__GE": "2000", "format": "JSON", **filt}
                r = requests.get("https://quickstats.nass.usda.gov/api/api_GET/", params=params, timeout=180)
                if r.status_code != 200: reg.append({"request": name, "status": r.status_code, "text": r.text[:120]}); time.sleep(1); continue
                cp.write_text(r.text); time.sleep(1.2)
            data = json.loads(cp.read_text()).get("data", []); reg.append({"request": name, "status": 200, "rows": len(data), "sha256": hashlib.sha256(cp.read_bytes()).hexdigest()[:16]})
            if data: frames.append(pd.DataFrame(data).assign(request=name, crop=crop))
D = pd.concat(frames, ignore_index=True)
keep = ["request", "crop", "state_alpha", "county_code", "county_name", "year", "statisticcat_desc", "unit_desc", "short_desc", "domain_desc", "prodn_practice_desc", "util_practice_desc", "class_desc", "Value", "CV (%)"]
D = D[[c for c in keep if c in D.columns]]; D = D[(D.domain_desc == "TOTAL") & (D.county_code != "998")]
D["value_num"] = pd.to_numeric(D.Value.str.replace(",", ""), errors="coerce"); D["year"] = D.year.astype(int)
D.to_csv(HERE / "quickstats_county_rows.csv.gz", index=False, compression="gzip"); pd.DataFrame(reg).to_csv(HERE / "request_registry.csv", index=False)
Y = D[D.statisticcat_desc == "YIELD"].pivot_table(index=["state_alpha", "county_code", "county_name", "crop"], columns="year", values="value_num", aggfunc="first")
print("series:", len(Y), "| by state-crop:"); print(Y.reset_index().groupby(["state_alpha", "crop"]).size().unstack().to_string())
print("rows with numeric yield 2004-2024:", int(Y.loc[:, 2004:2024].notna().sum().sum()))
