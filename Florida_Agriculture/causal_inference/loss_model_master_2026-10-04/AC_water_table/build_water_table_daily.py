#!/usr/bin/env python3
"""Daily county x agricultural-cell water-table summaries from NWM retrospective v3 zwattablrt (policy.json). Streams chunks; keeps only summaries."""
import json, time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np, pandas as pd, numcodecs, requests
HERE = Path(__file__).resolve().parent; OUT = HERE / "daily"; S = HERE.parent / "S_parcel_flood_feature"
B = Path("/path/to/WxCrop/research/ipwt_daily"); OLD = B / "ponding_interaction_2026_09_28"
SUPPORT = json.loads((OLD / "support.json").read_text()); TILES = SUPPORT["tiles"]
Y0 = min(t["ty"] for t in TILES) * 350; X0 = min(t["tx"] for t in TILES) * 350
TIMES = np.load(B / "long_archive_audit_2026_09_25/nwm_times.npy"); DAYAXIS = (TIMES - np.timedelta64(1, "s")).astype("datetime64[D]")
K0, K1 = 324, 572; FILL = -99990  # values are int tenths of a metre: 0,1,4,10,20
THR = {"sat0": 0, "le01": 1, "le04": 4}

def summarize_tile(a, j, i, W, LAB, AG, day_groups, acc):
    w = W[j:j + 350, i:i + 350]; lab = LAB[j:j + 350, i:i + 350]; ag = AG[j:j + 350, i:i + 350]; m = w > 0
    if not m.any(): return
    wv, lv, agv = w[m], lab[m], ag[m]
    for di, idx in enumerate(day_groups):
        v = a[idx][:, m]; valid = (v != FILL).all(axis=0); vv = np.where(v != FILL, v, 99)
        shallow = vv.min(axis=0); n_le01 = (vv <= 1).sum(axis=0)
        for key, sel in (("ag", agv), ("all", np.ones_like(agv))):
            s = sel & valid; ws = wv[s]; ls = lv[s]
            acc[key]["area"][di] += np.bincount(ls, weights=ws, minlength=68)
            for name, thr in THR.items(): acc[key][name][di] += np.bincount(ls, weights=ws * (shallow[s] <= thr), minlength=68)
            acc[key]["h01"][di] += np.bincount(ls, weights=ws * n_le01[s] * 3.0, minlength=68)
        acc["cover"][di] += np.bincount(lv, weights=wv * valid, minlength=68); acc["total"][di] += np.bincount(lv, weights=wv, minlength=68)

def fetch(k, ty, tx):
    url = f"https://noaa-nwm-retrospective-3-0-pds.s3.amazonaws.com/CONUS/zarr/rtout.zarr/zwattablrt/{k}.{ty}.{tx}"
    for attempt in range(5):
        try:
            r = requests.get(url, timeout=300); r.raise_for_status(); return r.content
        except Exception as e:
            time.sleep(5 * (attempt + 1)); err = e
    raise RuntimeError(f"{url}: {err}")

def process_chunk(k):
    out = OUT / f"{k}.csv.gz"
    if out.exists(): return k, "cached", 0
    with np.load(S / "masks.npz") as z: W, LAB, AG = z["W"], z["LAB"], z["AG"]
    t0 = time.time(); s0 = 224 * k; days = DAYAXIS[s0:s0 + 224]; uniq = np.unique(days); day_groups = [np.nonzero(days == d)[0] for d in uniq]
    full = [d for d, g in zip(uniq, day_groups) if len(g) == 8]; day_groups = [g for g in day_groups if len(g) == 8]; nd = len(full)
    acc = {key: {n: np.zeros((nd, 68)) for n in ("area", "sat0", "le01", "le04", "h01")} for key in ("ag", "all")}; acc["cover"] = np.zeros((nd, 68)); acc["total"] = np.zeros((nd, 68)); nbytes = 0
    for t in TILES:
        raw = fetch(k, t["ty"], t["tx"]); nbytes += len(raw)
        a = np.frombuffer(numcodecs.Zstd().decode(raw), dtype="<i4").reshape(224, 350, 350)
        summarize_tile(a, t["ty"] * 350 - Y0, t["tx"] * 350 - X0, W, LAB, AG, day_groups, acc); del a, raw
    rows = []
    for di, d in enumerate(full):
        for c in range(1, 68):
            rec = {"date": str(d), "county_idx": c, "coverage": acc["cover"][di, c] / acc["total"][di, c] if acc["total"][di, c] > 0 else np.nan}
            for key in ("ag", "all"):
                A = acc[key]["area"][di, c]; rec[f"{key}_area_km2"] = A
                for n in ("sat0", "le01", "le04"): rec[f"{key}_frac_{n}"] = acc[key][n][di, c] / A if A > 0 else np.nan
                rec[f"{key}_hours_le01"] = acc[key]["h01"][di, c] / A if A > 0 else np.nan
            rows.append(rec)
    pd.DataFrame(rows).to_csv(out, index=False, compression="gzip")
    return k, f"{nd} days {nbytes/1e6:.0f} MB {time.time()-t0:.0f}s", nbytes

if __name__ == "__main__":
    ks = list(range(K0, K1 + 1)); done = 0; t0 = time.time(); total = 0
    with ProcessPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(process_chunk, k): k for k in ks}
        for f in as_completed(futs):
            try: k, msg, nb = f.result(); total += nb; done += 1; print(f"[{done}/{len(ks)}] chunk {k}: {msg}  cum {total/1e9:.2f} GB  [{time.time()-t0:.0f}s]", flush=True)
            except Exception as e: print(f"chunk {futs[f]} FAILED: {e!r}", flush=True)
    print("ALL DONE", flush=True)
