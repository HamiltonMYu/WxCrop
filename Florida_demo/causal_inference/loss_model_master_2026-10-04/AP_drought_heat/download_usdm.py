import json, time, requests, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE / "usdm"
fl = json.load(open("/path/to/WxCrop/web/data/fl_counties.geojson"))["features"]; fips = sorted("12" + f["properties"]["COUNTY"] for f in fl)
rows = []
for f in fips:
    for _ in range(3):
        try:
            r = requests.get("https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent", params={"aoi": f, "startdate": "1/1/2000", "enddate": "12/31/2026", "statisticsType": 1}, timeout=120, headers={"Accept": "text/csv"})
            if r.status_code == 200 and "MapDate" in r.text[:200]:
                from io import StringIO; d = pd.read_csv(StringIO(r.text)); rows.append(d); print(f, len(d), flush=True); break
            print(f, "status", r.status_code, flush=True); time.sleep(3)
        except Exception as e: print(f, "ERR", repr(e)[:80], flush=True); time.sleep(5)
pd.concat(rows).to_csv(OUT / "usdm_fl_county_weekly_2000_2026.csv.gz", index=False); print("ALL DONE", flush=True)
