#!/usr/bin/env python3
"""Order check of policy.json: correction before the bilinear reprojection (the product) against after it (this calibration), on every third freeze night, leads 48 and 168 h,
k = 1.0 and the deployed band value. Also, without new reads, the deployed value on every night-lead of AZ county_night_forecast.csv (F_deb there is computed the product's way).
Output order_check.json."""
import sys, json
from datetime import datetime
import numpy as np, pandas as pd
import common as M
from Agents.Hazard_Layers import _NbmExtra, _reproject_to, PrismTminProvider
nbm = _NbmExtra(); TEMPLATE = PrismTminProvider().template(); cmf = M.cm; DES_FULL = cmf["design"]
def county_F_grid(grid):
    t = np.asarray(grid, "float64").ravel(); dep = np.maximum(DES_FULL - t, 0); F = np.zeros(M.NC)
    for i, cc in enumerate(M.CODES):
        if cc in cmf["map"]: u, aw = cmf["map"][cc]; F[i] = float(np.nansum(dep[u] * aw))
    return F
freeze = np.where(np.nanmax(M.FZ_AN, axis=1) >= M.ELEVATED)[0]; sample = freeze[::3]; out = {"sample_nights": [str(M.NIGHTS[i].date()) for i in sample], "cases": {}}
for L in (48, 168):
    j = M.li[L]
    for k in (1.0, M.DEPLOYED[M.band_of(L)]):
        d, tiers_diff, n = [], 0, 0
        for i in sample:
            if not M.VALID[i, j]: continue
            issue = datetime.fromisoformat(str(M.ISSUE[i, j])); La = int(M.LA[i, j]); v, tr, crs = nbm._read(issue, La, f":TMIN:2 m above ground:{La-12}-{La} hour min fcst:"); v = v - 273.15 if np.nanmean(v) > 100 else v
            Fb = county_F_grid(_reproject_to(M.apply_k(v, k), tr, crs, TEMPLATE)); Fa = county_F_grid(M.apply_k(np.asarray(_reproject_to(v, tr, crs, TEMPLATE), "float64"), k))
            F_pairs, _ = M.county_F(M.apply_k(M.FC[i:i + 1, j].astype(float), k)); assert np.abs(F_pairs[0] - Fa).max() < 1e-4, (i, L, np.abs(F_pairs[0] - Fa).max())   # the npz reproduces the fresh read
            d.append(np.abs(Fb - Fa)); s = np.sqrt(M.MULT[i, j]); tiers_diff += int((M.tier(Fb * s) != M.tier(Fa * s)).sum()); n += 1
        d = np.concatenate(d); out["cases"][f"lead{L}_k{k}"] = {"n_nights": n, "n_county_nights": int(d.size), "max_abs_diff_F": round(float(d.max()), 4), "mean_abs_diff_F": round(float(d.mean()), 5), "tier_differences": tiers_diff}
        print(L, k, out["cases"][f"lead{L}_k{k}"], flush=True)
# deployed value on the whole AZ sample, no reads
az = pd.read_csv(M.AZ / "county_night_forecast.csv", dtype={"county_code": str}); az["county_code"] = az.county_code.str.zfill(3); ni = {str(d.date()): i for i, d in enumerate(M.NIGHTS)}; cix = {c: k for k, c in enumerate(M.CODES)}
ext = {}
for L, g in az.groupby("lead_h"):
    j = M.li[int(L)]; ii = g.night.map(ni).values; cc = g.county_code.map(cix).values; nights_u = np.unique(ii)
    k_row = np.where(g.lead_actual_h.values <= 132, 3.0, 3.6); Fafter = np.full(len(g), np.nan); Fraw = np.full(len(g), np.nan)
    for k in (3.0, 3.6):
        Fk, _ = M.county_F(M.apply_k(M.FC[nights_u, j].astype(float), k)); lut = {n: r for r, n in enumerate(nights_u)}; sel = k_row == k
        Fafter[sel] = Fk[[lut[n] for n in ii[sel]], cc[sel]]
    F0, _ = M.county_F(M.FC[nights_u, j].astype(float)); lut = {n: r for r, n in enumerate(nights_u)}; Fraw = F0[[lut[n] for n in ii], cc]
    dd = np.abs(Fafter - g.F_deb.values); s = np.sqrt(g.mult.values); td = int((M.tier(Fafter * s) != M.tier(g.F_deb.values * s)).sum())
    ext[int(L)] = {"n_county_nights": int(len(g)), "max_abs_diff_F": round(float(dd.max()), 4), "mean_abs_diff_F": round(float(dd.mean()), 5), "tier_differences": td, "raw_F_max_abs_diff_vs_AZ": round(float(np.abs(Fraw - g.F_raw.values).max()), 5),
                   "mult_max_abs_diff_vs_AZ": round(float(np.abs(M.MULT[ii, j, cc] - g.mult.values).max()), 6)}
    print("AZ sample", L, ext[int(L)], flush=True)
out["deployed_value_on_AZ_sample"] = ext
mx = max(c["max_abs_diff_F"] for c in out["cases"].values()); td = sum(c["tier_differences"] for c in out["cases"].values())
out["material"] = bool(mx > 0.05 or td > 0); out["rule"] = "material if max abs diff of county F > 0.05 degC or any tier differs (policy.json order_check)"
json.dump(out, open(M.HERE / "order_check.json", "w"), indent=1); print("material:", out["material"])
