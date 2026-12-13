import glob, numpy as np, xarray as xr, icechunk, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE / "era5_t2m"
wg = np.load("/path/to/WxCrop/research/ipwt_daily/long_reference_data/era5_weights.npz"); lat, lon = wg["latitude"], wg["longitude"]
storage = icechunk.s3_storage(bucket="earthmover-icechunk-era5", prefix="icechunkV2", region="us-east-1", anonymous=True); repo = icechunk.Repository.open(storage); session = repo.readonly_session(snapshot_id="ZFKDHBCTBVHVXM3BQFV0")
ds = xr.open_zarr(session.store, group="single/temporal", consolidated=False, chunks=None)
prevT = None
for year in range(2003, 2027):
    out = OUT / f"{year}_v5.npz"
    if out.exists() and year > 2003: continue
    t0 = time.time(); sel = dict(valid_time=slice(f"{year}-01-01T00", f"{year+1}-01-01T12"), latitude=slice(float(lat[0]), float(lat[-1])), longitude=slice(float(lon[0] + 360), float(lon[-1] + 360)))
    try:
        T = ds["t2m"].sel(**sel).values.astype("float32") - 273.15; C = ds["tcc"].sel(**sel).values.astype("float32"); U = ds["u10"].sel(**sel).values.astype("float32"); V = ds["v10"].sel(**sel).values.astype("float32"); SW = ds["swvl1"].sel(**sel).values.astype("float32"); times = ds["t2m"].sel(**sel).valid_time.values
    except Exception as e: print("YEAR", year, "FAILED", repr(e)[:150], flush=True); continue
    if T.size == 0: continue
    WS = np.sqrt(U ** 2 + V ** 2); days = np.arange(np.datetime64(f"{year}-01-01"), np.datetime64(f"{year+1}-01-01")); n = len(days); tidx = {t: i for i, t in enumerate(times)}
    if year == 2003: prevT = (T, times); continue
    Tall = np.concatenate([prevT[0], T]) if prevT else T; tall = np.concatenate([prevT[1], times]) if prevT else times; tall_idx = {t: i for i, t in enumerate(tall)}
    TCC = np.full((n, *T.shape[1:]), np.nan, "float32"); W10 = TCC.copy(); SOIL = TCC.copy(); WARM = TCC.copy(); CHILL = TCC.copy()
    for k, d in enumerate(days):
        start = np.datetime64(d, "h") + np.timedelta64(12, "h"); idx = [tidx.get(start + np.timedelta64(j, "h")) for j in range(24)]
        if any(i is None for i in idx): continue
        blk = T[idx]; cold = blk.argmin(axis=0); TCC[k] = C[idx].mean(axis=0); W10[k] = WS[idx].mean(axis=0); SOIL[k] = np.take_along_axis(SW[idx], cold[None], 0)[0]
        i0 = tall_idx.get(start)
        if i0 is not None and i0 >= 24 * 30: WARM[k] = Tall[i0 - 24 * 14:i0].mean(axis=0); CHILL[k] = (Tall[i0 - 24 * 30:i0] <= 7.0).sum(axis=0)
    np.savez_compressed(out, dates=days, tcc=TCC, w10=W10, swvl1=SOIL, warm14=WARM, chill30=CHILL); prevT = (T, times); print("YEAR", year, f"{time.time()-t0:.0f}s", flush=True)
print("ALL DONE", flush=True)
