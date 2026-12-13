"""Pooled histogram of AORC v1.1 7-day precipitation totals (7 UTC days, as the map layer computes them) at the native 30-arc-second grid over Florida land,
2004-01-01 to the latest published day. Streams the public per-year Zarr stores (anonymous), tile by tile, keeps only a log-spaced histogram of the positive totals
plus the zero count. Tiles run in spawned workers (forking after s3fs was used in the parent deadlocks). Outputs go to the git-ignored runtime/legend_quantiles/aorc_tiles/.
Run: python aorc_rain7_native_hist.py [--workers K] [--years A B] [--tiles N]"""
import sys, json, time, argparse, multiprocessing, numpy as np, s3fs, xarray as xr
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1] / "runtime" / "legend_quantiles"; OUT = CACHE / "aorc_tiles"; OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(HERE.parents[1]))
EDGES = np.concatenate([[0.0], np.logspace(-2, 3.5, 1801)])        # mm
BUCKET = "noaa-nws-aorc-v1-1-1km"; BBOX = (-87.8, 24.2, -79.8, 31.2)   # west, south, east, north
def store(year):
    fs = s3fs.S3FileSystem(anon=True, default_fill_cache=False)
    return xr.open_zarr(s3fs.S3Map(root=f"{BUCKET}/{year}.zarr", s3=fs, check=False), consolidated=True, chunks=None)
def tiles():
    ds = store(2010); lat = ds["latitude"].values; lon = ds["longitude"].values; ct, cy, cx = ds["APCP_surface"].encoding["chunks"]
    ys = np.where((lat >= BBOX[1]) & (lat <= BBOX[3]))[0]; xs = np.where((lon >= BBOX[0]) & (lon <= BBOX[2]))[0]
    rows = range(int(ys.min()) // cy * cy, int(ys.max()) + 1, cy); cols = range(int(xs.min()) // cx * cx, int(xs.max()) + 1, cx)
    return [(r, c, cy, cx) for r in rows for c in cols], (lat, lon)
def landmask(lat, lon, r, c, cy, cx):
    import json as _j
    from rasterio.features import geometry_mask
    from rasterio.transform import Affine
    feature = _j.loads((HERE.parents[1] / "Agents/data/florida_boundary.geojson").read_text())
    la, lo = lat[r:r + cy], lon[c:c + cx]; dy = float(lat[1] - lat[0]); dx = float(lon[1] - lon[0])
    tr = Affine(dx, 0, lo[0] - dx / 2, 0, dy, la[0] - dy / 2)
    return geometry_mask([feature["geometry"]], (len(la), len(lo)), tr, invert=True)
def do_tile(args):
    (r, c, cy, cx), years = args
    f = OUT / f"t_{r}_{c}.npz"
    if f.exists(): return (r, c), 0.0
    t0 = time.time(); lat = lon = None
    hist = np.zeros(len(EDGES) - 1, np.int64); zeros = 0; nan = 0; prev = None; mask = None
    for year in range(years[0], years[1] + 1):
        try: ds = store(year)
        except Exception: continue
        if mask is None:
            lat = ds["latitude"].values; lon = ds["longitude"].values; mask = landmask(lat, lon, r, c, cy, cx)
            if not mask.any(): np.savez(f, hist=hist, zeros=0, nan=0); return (r, c), time.time() - t0
        v = ds["APCP_surface"]; nt = v.shape[0]; days = []
        for t in range(0, nt, 144):
            a = v.isel(time=slice(t, min(t + 144, nt)), latitude=slice(r, r + cy), longitude=slice(c, c + cx)).values.astype("float32")
            n = a.shape[0] // 24
            if n: days.append(a[: n * 24].reshape(n, 24, a.shape[1], a.shape[2]).sum(axis=1))
        D = np.concatenate(days) if days else None
        if D is None: continue
        if prev is not None: D = np.concatenate([prev, D])
        cs = np.cumsum(np.nan_to_num(D, nan=0.0), axis=0, dtype=np.float64); bad = np.cumsum(np.isnan(D), axis=0)
        r7 = cs[6:] - np.vstack([np.zeros((1, *D.shape[1:])), cs[:-7]]); b7 = bad[6:] - np.vstack([np.zeros((1, *D.shape[1:]), bad.dtype), bad[:-7]])
        r7 = np.where(b7 > 0, np.nan, r7)     # window k ends on day k+6 of D: first year starts on day 7, later years (D begins with the previous 6 days) end on the new year's days
        x = r7[:, mask]; fin = np.isfinite(x); nan += int((~fin).sum()); x = x[fin]; zeros += int((x <= 0).sum()); hist += np.histogram(x[x > 0], bins=EDGES)[0]
        prev = D[-6:]
    np.savez(f, hist=hist, zeros=zeros, nan=nan); return (r, c), time.time() - t0
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=16); ap.add_argument("--years", type=int, nargs=2, default=[2004, 2026]); ap.add_argument("--tiles", type=int, default=0); a = ap.parse_args()
    tl, _ = tiles(); tl = tl[:a.tiles] if a.tiles else tl; print("tiles", len(tl), "years", a.years, flush=True); t0 = time.time()
    with ProcessPoolExecutor(a.workers, mp_context=multiprocessing.get_context("spawn")) as ex:
        for key, dt in ex.map(do_tile, [(t, a.years) for t in tl]): print("tile", key, f"{dt:.0f}s", f"elapsed {time.time()-t0:.0f}s", flush=True)
    H = np.zeros(len(EDGES) - 1, np.int64); Z = N = 0
    for f in sorted(OUT.glob("t_*.npz")): z = np.load(f); H += z["hist"]; Z += int(z["zeros"]); N += int(z["nan"])
    np.savez(CACHE / "aorc_rain7_hist.npz", hist=H, zeros=Z, nan=N, edges=EDGES)
    tot = H.sum() + Z; c = Z + np.cumsum(H); print("land cell-windows", int(tot), "zeros %.1f%%" % (100 * Z / tot), "nan", N)
    for q in (.5, .75, .9, .95, .975, .99): print("Q%g 7-day rain (mm): %.1f" % (q * 100, EDGES[1:][np.searchsorted(c, q * tot)]))
