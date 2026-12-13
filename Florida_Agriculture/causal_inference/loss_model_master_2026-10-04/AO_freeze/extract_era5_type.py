"""ERA5 hourly t2m + d2m -> per-cell nightly: degree-hours below the CELL design temperature (p05 of winter nightly Tmin 2004-2024), dew-point depression at the coldest hour, previous-day Tmax. icechunk env."""
import glob, numpy as np, xarray as xr, icechunk, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE / "era5_t2m"
wg = np.load("/path/to/WxCrop/research/ipwt_daily/long_reference_data/era5_weights.npz"); lat, lon = wg["latitude"], wg["longitude"]
# cell design temperature from existing nightly files
tm, dd = [], []
for f in sorted(glob.glob(str(OUT / "*_nightly.npz"))):
    z = np.load(f); tm.append(z["tmin"]); dd.append(z["dates"])
T = np.concatenate(tm); dates = np.concatenate(dd); ok = np.isfinite(T[:, 0, 0]); T, dates = T[ok], dates[ok]
mon = dates.astype("datetime64[M]").astype(int) % 12 + 1; yr = dates.astype("datetime64[Y]").astype(int) + 1970
win = np.isin(mon, [11, 12, 1, 2, 3]) & (yr >= 2004) & (yr <= 2024); Tdes = np.nanquantile(T[win], 0.05, axis=0); np.save(HERE / "cell_design_temperature_p05.npy", Tdes)
storage = icechunk.s3_storage(bucket="earthmover-icechunk-era5", prefix="icechunkV2", region="us-east-1", anonymous=True); repo = icechunk.Repository.open(storage); session = repo.readonly_session(snapshot_id="ZFKDHBCTBVHVXM3BQFV0")
ds = xr.open_zarr(session.store, group="single/temporal", consolidated=False, chunks=None)
for year in range(2004, 2027):
    out = OUT / f"{year}_type.npz"
    if out.exists(): continue
    t0 = time.time(); sel = dict(valid_time=slice(f"{year}-01-01T00", f"{year+1}-01-01T12"), latitude=slice(float(lat[0]), float(lat[-1])), longitude=slice(float(lon[0] + 360), float(lon[-1] + 360)))
    try: t2 = ds["t2m"].sel(**sel); d2 = ds["d2m"].sel(**sel); Ta = t2.values.astype("float32") - 273.15; Da = d2.values.astype("float32") - 273.15; times = t2.valid_time.values
    except Exception as e: print("YEAR", year, "FAILED", repr(e)[:150], flush=True); continue
    if Ta.size == 0: continue
    days = np.arange(np.datetime64(f"{year}-01-01"), np.datetime64(f"{year+1}-01-01")); n = len(days); tidx = {t: i for i, t in enumerate(times)}
    DH = np.full((n, *Ta.shape[1:]), np.nan, "float32"); DPD = DH.copy(); TMAXP = DH.copy()
    for k, d in enumerate(days):
        start = np.datetime64(d, "h") + np.timedelta64(12, "h"); idx = [tidx.get(start + np.timedelta64(j, "h")) for j in range(24)]
        if any(i is None for i in idx): continue
        blk = Ta[idx]; DH[k] = np.maximum(Tdes[None] - blk, 0).sum(axis=0); cold = blk.argmin(axis=0); DPD[k] = np.take_along_axis(blk, cold[None], 0)[0] - np.take_along_axis(Da[idx], cold[None], 0)[0]
        pidx = [tidx.get(start - np.timedelta64(j, "h")) for j in range(1, 25)]
        if all(i is not None for i in pidx): TMAXP[k] = Ta[pidx].max(axis=0)
    np.savez_compressed(out, dates=days, degh_below_design=DH, dpd_coldest_hour=DPD, tmax_prev24=TMAXP); print("YEAR", year, f"{time.time()-t0:.0f}s", flush=True)
print("ALL DONE", flush=True)
