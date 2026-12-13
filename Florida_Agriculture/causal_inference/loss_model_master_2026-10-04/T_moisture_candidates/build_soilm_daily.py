#!/usr/bin/env python3
"""Candidate 2: NWM retrospective v3 ldasout SOIL_M (1 km, 3-hourly, layers 0-10 cm and 10-40 cm) -> daily county summaries over agricultural cells. Streams chunks."""
import json, sys, time, numpy as np, pandas as pd, numcodecs, requests
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
HERE = Path(__file__).resolve().parent; OUT = HERE / "soilm_daily"; S = HERE.parent / "S_parcel_flood_feature"
B = Path("/path/to/WxCrop/research/ipwt_daily")
TIMES = np.load(B / "long_archive_audit_2026_09_25/nwm_times.npy"); DAYAXIS = (TIMES - np.timedelta64(1, "s")).astype("datetime64[D]")
K0, K1 = 324, 572; LAYERS = [0, 1]; TY = [1, 2, 3]; TX = [9, 10, 11]
X0_250, Y0_250 = 12600, 1400   # 250 m window origin (cells); 1 km index = 250 m index // 4
BINS = np.array([0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.33, 0.36, 0.39, 0.42, 0.45, 0.50, 1.01])

def build_masks_1km():
    with np.load(S / "masks.npz") as z: W, LAB, AG = z["W"], z["LAB"], z["AG"]
    H, Wd = W.shape; H4, W4 = H // 4 * 4, Wd // 4 * 4
    W = W[:H4, :W4]; LAB = LAB[:H4, :W4]; AG = AG[:H4, :W4]
    w1 = W.reshape(H4 // 4, 4, W4 // 4, 4).sum(axis=(1, 3))
    agw = (W * AG).reshape(H4 // 4, 4, W4 // 4, 4).sum(axis=(1, 3))
    # county label: majority by area among the 16 sub-cells
    lab1 = np.zeros(w1.shape, dtype="i2")
    for j in range(w1.shape[0]):
        for i in range(w1.shape[1]):
            blk = LAB[4*j:4*j+4, 4*i:4*i+4].ravel(); wb = W[4*j:4*j+4, 4*i:4*i+4].ravel()
            if wb.sum() > 0: lab1[j, i] = np.bincount(blk, weights=wb, minlength=68).argmax()
    np.savez_compressed(HERE / "masks_1km.npz", w1=w1, agw=agw, lab1=lab1, y0=Y0_250 // 4, x0=X0_250 // 4)
    return w1, agw, lab1

def fetch(k, ty, lay, tx):
    url = f"https://noaa-nwm-retrospective-3-0-pds.s3.amazonaws.com/CONUS/zarr/ldasout.zarr/SOIL_M/{k}.{ty}.{lay}.{tx}"
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=240); r.raise_for_status(); return r.content
        except Exception as e:
            time.sleep(3 * (attempt + 1)); err = e
    raise RuntimeError(f"{url}: {err}")

def process_chunk(k):
    out = OUT / f"{k}.csv.gz"
    if out.exists(): return k, "cached", 0
    with np.load(HERE / "masks_1km.npz") as z: w1, agw, lab1, y0, x0 = z["w1"], z["agw"], z["lab1"], int(z["y0"]), int(z["x0"])
    s0 = 224 * k; days = DAYAXIS[s0:s0 + 224]; uniq = np.unique(days); groups = [np.nonzero(days == d)[0] for d in uniq]; full = [(d, g) for d, g in zip(uniq, groups) if len(g) == 8]; nd = len(full); t0 = time.time(); nbytes = 0
    acc = {lay: {"hist": np.zeros((nd, 68, len(BINS) - 1)), "area": np.zeros((nd, 68))} for lay in LAYERS}
    for ty in TY:
        for tx in TX:
            j0, i0 = ty * 350 - y0, tx * 350 - x0
            jj = slice(max(j0, 0), min(j0 + 350, w1.shape[0])); ii = slice(max(i0, 0), min(i0 + 350, w1.shape[1]))
            if jj.start >= jj.stop or ii.start >= ii.stop: continue
            aw = agw[jj, ii]; lab = lab1[jj, ii]; m = aw > 0
            if not m.any(): continue
            for lay in LAYERS:
                raw = fetch(k, ty, lay, tx); nbytes += len(raw)
                a = np.frombuffer(numcodecs.Zstd().decode(raw), dtype="<i4").reshape(224, 350, 350)
                a = a[:, jj.start - j0: jj.stop - j0, ii.start - i0: ii.stop - i0][:, m]   # (224, ncells)
                for di, (d, g) in enumerate(full):
                    v = a[g].astype(float); valid = (v > -999000).all(axis=0); sm = np.where(valid, v.mean(axis=0) * 0.01, np.nan)
                    b = np.clip(np.searchsorted(BINS, sm[valid], side="right") - 1, 0, len(BINS) - 2)
                    np.add.at(acc[lay]["hist"][di], (lab[m][valid], b), aw[m][valid]); acc[lay]["area"][di] += np.bincount(lab[m][valid], weights=aw[m][valid], minlength=68)
                del a, raw
    rows = []
    for di, (d, g) in enumerate(full):
        for c in range(1, 68):
            rec = {"date": str(d), "county_idx": c}
            for lay in LAYERS:
                h = acc[lay]["hist"][di, c]; A = h.sum(); rec[f"ag_area_l{lay}"] = A
                if A > 0:
                    cum = np.cumsum(h) / A
                    for q in (0.5, 0.9): rec[f"sm{lay}_p{int(q*100)}"] = float(BINS[min(int(np.searchsorted(cum, q)), len(BINS) - 2) + 1])
                    for thr in (0.36, 0.42): rec[f"sm{lay}_frac_ge{int(thr*100)}"] = float(h[BINS[:-1] >= thr].sum() / A)
                else:
                    for q in (50, 90): rec[f"sm{lay}_p{q}"] = np.nan
                    for thr in (36, 42): rec[f"sm{lay}_frac_ge{thr}"] = np.nan
            rows.append(rec)
    pd.DataFrame(rows).to_csv(out, index=False, compression="gzip"); return k, f"{nd} days {nbytes/1e6:.0f} MB {time.time()-t0:.0f}s", nbytes

if __name__ == "__main__":
    if not (HERE / "masks_1km.npz").exists():
        w1, agw, lab1 = build_masks_1km(); print(f"1 km masks: land cells {int((w1>0).sum())}, cells with ag {int((agw>0).sum())}, ag area {agw.sum():.0f} km2", flush=True)
    ks = list(range(K0, K1 + 1)); t0 = time.time(); done = 0; tot = 0
    with ProcessPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(process_chunk, k): k for k in ks}
        for f in as_completed(futs):
            try: k, msg, nb = f.result(); done += 1; tot += nb; print(f"[{done}/{len(ks)}] chunk {k}: {msg}  cum {tot/1e9:.2f} GB  [{time.time()-t0:.0f}s]", flush=True)
            except Exception as e: print(f"chunk {futs[f]} FAILED: {e!r}", flush=True)
    print("ALL DONE", flush=True)
