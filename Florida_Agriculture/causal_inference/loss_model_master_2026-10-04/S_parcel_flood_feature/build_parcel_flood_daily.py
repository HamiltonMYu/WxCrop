#!/usr/bin/env python3
"""Daily county x agricultural-cell flood summaries from NWM retrospective v3 (policy.json). Streams chunks; keeps only summaries."""
import json, sys, time, hashlib, io
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np, pandas as pd, numcodecs, requests
HERE = Path(__file__).resolve().parent; OUT = HERE / "daily"
B = Path("/path/to/WxCrop/research/ipwt_daily"); OLD = B / "ponding_interaction_2026_09_28"
SUPPORT = json.loads((OLD / "support.json").read_text()); TILES = SUPPORT["tiles"]
Y0 = min(t["ty"] for t in TILES) * 350; X0 = min(t["tx"] for t in TILES) * 350; Y1 = (max(t["ty"] for t in TILES) + 1) * 350; X1 = (max(t["tx"] for t in TILES) + 1) * 350
TIMES = np.load(B / "long_archive_audit_2026_09_25/nwm_times.npy"); DAYAXIS = (TIMES - np.timedelta64(1, "s")).astype("datetime64[D]")
BINS = np.array([0, 1, 2, 5, 10, 20, 30, 50, 75, 100, 150, 200, 300, 400, 10**9], dtype=float)
K0, K1 = 324, 572

def build_masks():
    """window arrays: weights (area km2), county label, ag flag."""
    import geopandas as gpd
    from rasterio.features import rasterize
    from affine import Affine
    W = np.zeros((Y1 - Y0, X1 - X0)); 
    for t in TILES:
        with np.load(OLD / "weights" / f"{t['ty']}_{t['tx']}.npz") as z:
            j, i = t["ty"] * 350 - Y0, t["tx"] * 350 - X0; W[j:j + 350, i:i + 350] = z["weights"]
    with np.load(B / "report_grade_inputs_2026_10_01/native_county_weights.npz") as z: LAB_masked = z["labels"]
    MASK = W > 0; LAB = np.zeros(W.shape, dtype="i2"); LAB[MASK] = LAB_masked
    x = np.load(OLD / "x.npy"); y = np.load(OLD / "y.npy"); crs = json.loads((B / "long_archive_audit_2026_09_25/nwm_metadata.json").read_text())["metadata"][".zattrs"]["proj4"]
    xs, ys = x[X0:X1], y[Y0:Y1]; dx = float(xs[1] - xs[0]); dy = float(ys[1] - ys[0])
    g = gpd.read_file("/path/to/WxCrop/Florida_Agriculture/alg_4326.fgb", columns=["ALG_ID"]).to_crs(crs)
    if dy > 0:   # south-up grid: rasterize north-up then flip
        aff = Affine(dx, 0, xs[0] - dx / 2, 0, -dy, ys[-1] + dy / 2); ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=W.shape, transform=aff, fill=0, dtype="uint8")[::-1, :]
    else:
        aff = Affine(dx, 0, xs[0] - dx / 2, 0, dy, ys[0] - dy / 2); ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=W.shape, transform=aff, fill=0, dtype="uint8")
    AG = (ag > 0) & MASK
    np.savez_compressed(HERE / "masks.npz", W=W, LAB=LAB, AG=AG)
    return W, LAB, AG

def summarize_tile(a, j, i, W, LAB, AG, day_groups, acc):
    """a: (224,350,350) int32 mm. Accumulate per day per county weighted histograms over ag cells and all cells."""
    w = W[j:j + 350, i:i + 350]; lab = LAB[j:j + 350, i:i + 350]; ag = AG[j:j + 350, i:i + 350]; m = w > 0
    if not m.any(): return
    wv, lv, agv = w[m], lab[m], ag[m]
    for di, idx in enumerate(day_groups):
        v = a[idx][:, m]; valid = (v != -9999).all(axis=0); peak = np.where(v != -9999, v, 0).max(axis=0); wet24 = (v > 0).all(axis=0)
        ww = wv * valid; b = np.clip(np.searchsorted(BINS, peak, side="right") - 1, 0, len(BINS) - 2)
        for key, sel in (("ag", agv), ("all", np.ones_like(agv))):
            s = sel & valid
            np.add.at(acc[key]["hist"][di], (lv[s], b[s]), ww[s])
            acc[key]["wet24"][di] += np.bincount(lv[s & wet24], weights=wv[s & wet24], minlength=68)
            acc[key]["area"][di] += np.bincount(lv[s], weights=wv[s], minlength=68)
        acc["cover"][di] += np.bincount(lv, weights=ww, minlength=68); acc["total"][di] += np.bincount(lv, weights=wv, minlength=68)

def fetch(k, ty, tx):
    for p in (OLD / "chunks" / f"{k}_{ty}_{tx}.zstd", B / "rma_hurricane_expansion_2026_10_01/chunks" / f"{k}_{ty}_{tx}.zstd"):
        if p.exists(): return p.read_bytes(), "local"
    url = f"https://noaa-nwm-retrospective-3-0-pds.s3.amazonaws.com/CONUS/zarr/rtout.zarr/sfcheadsubrt/{k}.{ty}.{tx}"
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=180); r.raise_for_status(); return r.content, "s3"
        except Exception as e:
            time.sleep(3 * (attempt + 1)); err = e
    raise RuntimeError(f"{url}: {err}")

def process_chunk(k):
    out = OUT / f"{k}.csv.gz"
    if out.exists(): return k, "cached", 0
    with np.load(HERE / "masks.npz") as z: W, LAB, AG = z["W"], z["LAB"], z["AG"]
    t0 = time.time(); s0 = 224 * k; days = DAYAXIS[s0:s0 + 224]; uniq = np.unique(days); day_groups = [np.nonzero(days == d)[0] for d in uniq]
    full = [d for d, g in zip(uniq, day_groups) if len(g) == 8]; day_groups = [g for g in day_groups if len(g) == 8]
    nd = len(full); acc = {key: {"hist": np.zeros((nd, 68, len(BINS) - 1)), "wet24": np.zeros((nd, 68)), "area": np.zeros((nd, 68))} for key in ("ag", "all")}; acc["cover"] = np.zeros((nd, 68)); acc["total"] = np.zeros((nd, 68)); nbytes = 0
    for t in TILES:
        raw, origin = fetch(k, t["ty"], t["tx"]); nbytes += len(raw)
        a = np.frombuffer(numcodecs.Zstd().decode(raw), dtype="<i4").reshape(224, 350, 350)
        summarize_tile(a, t["ty"] * 350 - Y0, t["tx"] * 350 - X0, W, LAB, AG, day_groups, acc); del a, raw
    rows = []
    for di, d in enumerate(full):
        for c in range(1, 68):
            rec = {"date": str(d), "county_idx": c, "coverage": acc["cover"][di, c] / acc["total"][di, c] if acc["total"][di, c] > 0 else np.nan}
            for key in ("ag", "all"):
                h = acc[key]["hist"][di, c]; A = h.sum(); rec[f"{key}_area_km2"] = A
                if A > 0:
                    cum = np.cumsum(h) / A
                    for q in (0.5, 0.9): rec[f"{key}_p{int(q*100)}_mm"] = float(BINS[min(int(np.searchsorted(cum, q)), len(BINS) - 2) + 1])  # upper edge of the bin holding the quantile
                    for thr in (25, 50, 100, 200): rec[f"{key}_frac_ge{thr}"] = float(h[BINS[:-1] >= thr].sum() / A)
                    rec[f"{key}_wet24_frac"] = float(acc[key]["wet24"][di, c] / A)
                else:
                    for q in (50, 90): rec[f"{key}_p{q}_mm"] = np.nan
                    for thr in (25, 50, 100, 200): rec[f"{key}_frac_ge{thr}"] = np.nan
                    rec[f"{key}_wet24_frac"] = np.nan
            rows.append(rec)
    pd.DataFrame(rows).to_csv(out, index=False, compression="gzip")
    return k, f"{nd} days {nbytes/1e6:.0f} MB {time.time()-t0:.0f}s", nbytes

if __name__ == "__main__":
    if not (HERE / "masks.npz").exists():
        W, LAB, AG = build_masks(); print(f"masks: florida cells {int((W>0).sum())}, ag cells {int(AG.sum())} ({AG[W>0].mean()*100:.1f}% of land), ag area {W[AG].sum():.0f} km2", flush=True)
    ks = list(range(K0, K1 + 1)); done = 0; t0 = time.time(); total = 0
    with ProcessPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(process_chunk, k): k for k in ks}
        for f in as_completed(futs):
            try: k, msg, nb = f.result(); total += nb; done += 1; print(f"[{done}/{len(ks)}] chunk {k}: {msg}  cum {total/1e9:.2f} GB  [{time.time()-t0:.0f}s]", flush=True)
            except Exception as e: print(f"chunk {futs[f]} FAILED: {e!r}", flush=True)
    print("ALL DONE", flush=True)
