"""Sample HRRR daily-max surface gust (3 km, hourly analyses) aggregated to Florida county means, for quantile mapping against ERA5 county gust (daily_factors w).
Days: every 3rd day of Jun-Nov 2016-2024 + all days in storm windows (Matthew, Irma, Michael, Ian, Idalia, Debby, Helene, Milton). Uses the repo's HrrrWindProvider (byte-range GUST only)."""
import sys, os, json, time, numpy as np, pandas as pd
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, "/path/to/WxCrop"); os.environ.setdefault("WEATHER_HRRR_WORKERS", "6")
from Agents.On_Demand_Weather import HrrrWindProvider, FLORIDA_BBOX
from Agents.Weather_Counties import county_domain, project_moments, summarize_moments
HERE = Path(__file__).resolve().parent; OUT = HERE / "daily"
features, labels, affine = county_domain(); codes = [f["properties"]["COUNTY"] for f in features]
prov = HrrrWindProvider()
days = set()
for y in range(2016, 2025):
    d = date(y, 6, 1)
    while d <= date(y, 11, 30): days.add(d); d += timedelta(days=3)
for d0, d1 in (("2016-10-05", "2016-10-09"), ("2017-09-08", "2017-09-13"), ("2018-10-08", "2018-10-12"), ("2022-09-26", "2022-10-01"), ("2023-08-28", "2023-09-01"), ("2024-08-03", "2024-08-07"), ("2024-09-24", "2024-09-28"), ("2024-10-07", "2024-10-12")):
    for d in pd.date_range(d0, d1): days.add(d.date())
days = sorted(days); print("days to sample:", len(days), flush=True)
t0 = time.time()
for i, d in enumerate(days):
    out = OUT / f"{d}.json"
    if out.exists(): continue
    try:
        g = prov.fetch(d, FLORIDA_BBOX); num, den = project_moments(g, labels.shape, affine); means, cov, areas = summarize_moments(num, den, labels, len(features))
        json.dump({"date": str(d), "n_hours": len(g.source_times), "county_mean_gust": {c: (None if not np.isfinite(means[k + 1]) else float(means[k + 1])) for k, c in enumerate(codes)}, "coverage": {c: float(cov[k + 1]) for k, c in enumerate(codes)}}, open(out, "w"))
        print(f"[{i+1}/{len(days)}] {d} hours={len(g.source_times)} max county mean={np.nanmax(means[1:]):.1f} [{time.time()-t0:.0f}s]", flush=True)
    except Exception as e:
        print(f"[{i+1}/{len(days)}] {d} FAILED {e!r}", flush=True)
print("ALL DONE", flush=True)
