"""PRISM 4 km daily tmin, Florida-cropped GeoTIFF, Oct 15..Apr 15 winters 2003-04..2025-26; 6 parallel workers; resumable."""
import io, zipfile, requests, numpy as np, rasterio
from rasterio.windows import from_bounds
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import date, timedelta
D = Path(__file__).resolve().parent / "prism_tmin"; D.mkdir(exist_ok=True)
days = []
for y in range(2003, 2026):
    d = date(y, 10, 15)
    while d <= date(y + 1, 4, 15): days.append(d); d += timedelta(days=1)
def one(d):
    out = D / f"fl_tmin_{d:%Y%m%d}.tif"
    if out.exists() and out.stat().st_size > 1000: return "cached"
    url = f"https://data.prism.oregonstate.edu/time_series/us/an/4km/tmin/daily/{d.year}/prism_tmin_us_25m_{d:%Y%m%d}.zip"; err = ""
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=120); r.raise_for_status(); zf = zipfile.ZipFile(io.BytesIO(r.content)); tif = next(n for n in zf.namelist() if n.endswith(".tif"))
            with rasterio.open(io.BytesIO(zf.read(tif))) as src:
                w = from_bounds(-87.7, 24.4, -79.9, 31.1, src.transform); a = src.read(1, window=w); pr = src.profile; pr.update(height=a.shape[0], width=a.shape[1], transform=src.window_transform(w), compress="deflate", driver="GTiff")
                with rasterio.open(out, "w", **pr) as o: o.write(a, 1)
            return "ok"
        except Exception as e: err = repr(e)[:80]
    return f"FAIL {d} {err}"
with ThreadPoolExecutor(6) as ex: res = list(ex.map(one, days))
print("days", len(days), "ok", sum(r == "ok" for r in res), "cached", sum(r == "cached" for r in res), "fail", [r for r in res if r.startswith("FAIL")][:5], flush=True); print("ALL DONE", flush=True)
