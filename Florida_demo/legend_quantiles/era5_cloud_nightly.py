"""ERA5 night-time total cloud cover (mean of 12Z..11Z next day, %) on the 0.25-degree grid over Florida, 2004 to the end of the store (2026-06),
from the public Earthmover ERA5 Icechunk store (anonymous). Needs Python >= 3.12 with icechunk >= 2, xarray, zarr, s3fs.
Pooled quantiles over the Florida land cells (era5_weights 'full' > 0) are printed; per-year arrays go to the git-ignored runtime/legend_quantiles/era5_tcc/."""
import sys, time, numpy as np, icechunk, xarray as xr
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "runtime" / "legend_quantiles" / "era5_tcc"; OUT.mkdir(parents=True, exist_ok=True)
W = np.load("/path/to/WxCrop/research/ipwt_daily/long_reference_data/era5_weights.npz")
lat, lon, land = W["latitude"], W["longitude"], W["full"] > 0
storage = icechunk.s3_storage(bucket="earthmover-icechunk-era5", prefix="icechunkV2", region="us-east-1", anonymous=True)
session = icechunk.Repository.open(storage).readonly_session(branch="main")
ds = xr.open_zarr(session.store, group="single/temporal", consolidated=False, chunks=None)
for year in range(2004, 2027):
    f = OUT / f"{year}.npz"
    if f.exists(): continue
    t0 = time.time()
    v = ds["tcc"].sel(valid_time=slice(f"{year}-01-01T12", f"{year+1}-01-01T11"), latitude=slice(float(lat[0]), float(lat[-1])), longitude=slice(float(lon[0] + 360), float(lon[-1] + 360)))
    a = v.values.astype("float32"); n = a.shape[0] // 24
    if n == 0: continue
    night = 100 * a[: n * 24].reshape(n, 24, *a.shape[1:]).mean(axis=1)
    np.savez(f, night=night, first=str(v.valid_time.values[0])); print(year, night.shape, f"{time.time()-t0:.0f}s", flush=True)
vals = np.concatenate([np.load(f)["night"][:, land].ravel() for f in sorted(OUT.glob("*.npz"))]); vals = vals[np.isfinite(vals)]
print("cell-nights", len(vals), "zero share", float((vals <= 0).mean()))
print("Q50/Q75/Q90/Q95/Q99 (%):", " / ".join(f"{np.quantile(vals, q):.1f}" for q in (.5, .75, .9, .95, .99)))
