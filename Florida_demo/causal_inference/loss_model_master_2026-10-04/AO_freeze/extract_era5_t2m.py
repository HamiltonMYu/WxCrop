#!/usr/bin/env python3
"""ERA5 hourly 2 m temperature -> per-cell nightly freeze summaries for the Florida box (icechunk store). Run in the icechunk env."""
import json, time, calendar, numpy as np, xarray as xr, icechunk
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE / "era5_t2m"; OUT.mkdir(exist_ok=True)
wg = np.load("/path/to/WxCrop/research/ipwt_daily/long_reference_data/era5_weights.npz"); lat, lon = wg["latitude"], wg["longitude"]
SNAPSHOT = "ZFKDHBCTBVHVXM3BQFV0"
storage = icechunk.s3_storage(bucket="earthmover-icechunk-era5", prefix="icechunkV2", region="us-east-1", anonymous=True)
repo = icechunk.Repository.open(storage); session = repo.readonly_session(snapshot_id=SNAPSHOT)
ds = xr.open_zarr(session.store, group="single/temporal", consolidated=False, chunks=None)
var = "t2m" if "t2m" in ds.data_vars else next(k for k in ds.data_vars if "2m" in k and "temp" in k.lower())
print("variables:", list(ds.data_vars)[:40], "| using", var, ds[var].attrs.get("units"), flush=True)
for year in range(2004, 2027):
    out = OUT / f"{year}_nightly.npz"
    if out.exists(): continue
    t0 = time.time()
    try:
        sub = ds[var].sel(valid_time=slice(f"{year}-01-01T00", f"{year+1}-01-01T12"), latitude=slice(float(lat[0]), float(lat[-1])), longitude=slice(float(lon[0] + 360), float(lon[-1] + 360)))
        raw = sub.values.astype("float32"); times = sub.valid_time.values
    except Exception as e:
        print("YEAR", year, "FAILED", repr(e)[:200], flush=True); continue
    if raw.size == 0: print("YEAR", year, "empty", flush=True); continue
    T = raw - 273.15 if np.nanmean(raw) > 100 else raw
    # nightly windows: 12Z day d .. 11Z day d+1, labelled by day d
    days = np.arange(np.datetime64(f"{year}-01-01"), np.datetime64(f"{year+1}-01-01")); n = len(days)
    tmin = np.full((n, *T.shape[1:]), np.nan, "float32"); dh0 = tmin.copy(); dh2 = tmin.copy(); h0 = tmin.copy(); h2 = tmin.copy(); tmax_prev = tmin.copy()
    tidx = {t: i for i, t in enumerate(times)}
    for k, d in enumerate(days):
        start = np.datetime64(d, "h") + np.timedelta64(12, "h"); idx = [tidx.get(start + np.timedelta64(j, "h")) for j in range(24)]
        if any(i is None for i in idx): continue
        block = T[idx]; tmin[k] = block.min(axis=0); dh0[k] = np.maximum(0 - block, 0).sum(axis=0); dh2[k] = np.maximum(-2 - block, 0).sum(axis=0); h0[k] = (block <= 0).sum(axis=0); h2[k] = (block <= -2).sum(axis=0)
        pidx = [tidx.get(start - np.timedelta64(j, "h")) for j in range(1, 25)]  # previous 24 h (daytime before the night)
        if all(i is not None for i in pidx): tmax_prev[k] = T[pidx].max(axis=0)
    np.savez_compressed(out, dates=days, tmin=tmin, degh_below0=dh0, degh_below_m2=dh2, hours_le0=h0, hours_le_m2=h2, tmax_prev24=tmax_prev, latitude=lat, longitude=lon)
    print("YEAR", year, "hours", len(times), "nights", int(np.isfinite(tmin[:, 0, 0]).sum()), f"{time.time()-t0:.0f}s", flush=True)
print("ALL DONE", flush=True)
