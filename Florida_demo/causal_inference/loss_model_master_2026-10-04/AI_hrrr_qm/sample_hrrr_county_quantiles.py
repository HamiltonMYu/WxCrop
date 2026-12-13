"""Re-sample the same HRRR days, this time keeping county p50/p90/p95/max of the 3 km daily-max gust (reprojected to the 1 km county grid, nearest)."""
import sys, os, json, time, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, "/path/to/WxCrop"); os.environ.setdefault("WEATHER_HRRR_WORKERS", "6")
from Agents.On_Demand_Weather import HrrrWindProvider, FLORIDA_BBOX
from Agents.Weather_Counties import county_domain
from rasterio.warp import reproject; from rasterio.enums import Resampling
HERE = Path(__file__).resolve().parent; OUT = HERE / "daily_q"
features, labels, affine = county_domain(); codes = [f["properties"]["COUNTY"] for f in features]; prov = HrrrWindProvider()
days = sorted(pd.to_datetime(Path(f).stem).date() for f in (HERE / "daily").glob("*.json"))
t0 = time.time()
for i, d in enumerate(days):
    out = OUT / f"{d}.json"
    if out.exists(): continue
    try:
        g = prov.fetch(d, FLORIDA_BBOX); dst = np.full(labels.shape, np.nan, dtype="float32")
        reproject(np.where(np.isfinite(g.values), g.values, np.nan).astype("float32"), dst, src_transform=g.transform, src_crs=g.crs, dst_transform=affine, dst_crs="EPSG:5070", resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
        rec = {"date": str(d), "n_hours": len(g.source_times), "q": {}}
        for k, c in enumerate(codes):
            v = dst[labels == k + 1]; v = v[np.isfinite(v)]
            rec["q"][c] = None if len(v) < 10 else {"p50": float(np.quantile(v, .5)), "p90": float(np.quantile(v, .9)), "p95": float(np.quantile(v, .95)), "max": float(v.max()), "mean": float(v.mean())}
        json.dump(rec, open(out, "w"))
        if (i + 1) % 50 == 0: print(f"[{i+1}/{len(days)}] {d} [{time.time()-t0:.0f}s]", flush=True)
    except Exception as e: print(f"{d} FAILED {e!r}", flush=True)
print("ALL DONE", flush=True)
