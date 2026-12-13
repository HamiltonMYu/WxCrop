"""Same three external checks for the OLD equal-weight four-factor S, computed directly from daily_factors (same source as the map), so old and new are compared on identical windows."""
import json, numpy as np, pandas as pd, itertools
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02")
z = np.load(IP / "daily_factors.npz", allow_pickle=True); q = json.load(open(IP / "candidate.json"))["q95"]; V = z["values"]; dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); cidx = {c: i for i, c in enumerate(cs)}
Sold = ((1 + np.nan_to_num(V[..., 0]) / q["w"]) * (1 + np.nan_to_num(V[..., 1]) / q["r"]) * (1 + np.nan_to_num(V[..., 2]) / q["h"]) * (1 + np.nan_to_num(V[..., 3]) / q["d"]) - 1) / 15
zn = np.load(HERE / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); Snew = zn["S"]; G = list(zn["groups"]); assert list(zn["counties"]) == cs
def wmax(arr, d, c, d0, d1, agg="max"):
    m = (d >= d0) & (d <= d1)
    if c not in cidx or not m.any(): return np.nan
    a = arr[m, cidx[c]]; return float(a.max()) if agg == "max" else float(a.sum())
out = {}
# A. NASS citrus
g = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); g["county_code"] = g.county_code.str.zfill(3)
g["old_max"] = [wmax(Sold, dates, c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(g.county_code, g.season_end_year)]
g["old_sum"] = [wmax(Sold, dates, c, f"{y-1}-06-01", f"{y-1}-11-30", "sum") for c, y in zip(g.county_code, g.season_end_year)]
g["new_citrus"] = [wmax(Snew[..., G.index("citrus")], dn, c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(g.county_code, g.season_end_year)]
gg = g.dropna(subset=["old_max", "new_citrus"])
out["A_nass_citrus"] = {"n": int(len(gg)), "spearman_old_S_seasonmax": round(float(spearmanr(gg.old_max, gg.d_prod_obs)[0]), 3), "spearman_old_S_seasonsum": round(float(spearmanr(gg.old_sum, gg.d_prod_obs)[0]), 3), "spearman_new_S": round(float(spearmanr(gg.new_citrus, gg.d_prod_obs)[0]), 3),
                        "note": "old S has no scale; magnitude ratio not defined"}
print("A", out["A_nass_citrus"])
# B. UF/IFAS
r = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); r["county_code"] = r.county_code.str.zfill(3)
r["old_max"] = [wmax(Sold, dates, c, d0, d1) for c, d0, d1 in zip(r.county_code, r.window_start, r.window_end)]
r["old_mean"] = [wmax(Sold, dates, c, d0, d1, "sum") / (len(pd.date_range(d0, d1))) for c, d0, d1 in zip(r.county_code, r.window_start, r.window_end)]
r["new_maxg"] = [wmax(Snew.max(axis=-1), dn, c, d0, d1) for c, d0, d1 in zip(r.county_code, r.window_start, r.window_end)]
rr = r.dropna(subset=["old_max", "new_maxg", "ratio"])
def concord(df, x, y):
    n = a = 0
    for i, j in itertools.combinations(range(len(df)), 2):
        yi, yj, xi, xj = df[y].iloc[i], df[y].iloc[j], df[x].iloc[i], df[x].iloc[j]
        if yi == yj or xi == xj: continue
        n += 1; a += (yi > yj) == (xi > xj)
    return round(a / n, 3) if n else None
B = {}
for ev, s in rr.groupby("event"):
    B[ev] = {"n": int(len(s)), "spearman_old_max": round(float(spearmanr(s.old_max, s.ratio)[0]), 3), "spearman_old_mean": round(float(spearmanr(s.old_mean, s.ratio)[0]), 3), "spearman_new_maxg": round(float(spearmanr(s.new_maxg, s.ratio)[0]), 3),
             "concord_old_max": concord(s, "old_max", "ratio"), "concord_old_mean": concord(s, "old_mean", "ratio"), "concord_new": concord(s, "new_maxg", "ratio")}
    print(ev, B[ev])
B["pooled_cross_event"] = {"concord_old_max": concord(rr, "old_max", "ratio"), "concord_old_mean": concord(rr, "old_mean", "ratio"), "concord_new": concord(rr, "new_maxg", "ratio"),
                          "spearman_old_max": round(float(spearmanr(rr.old_max, rr.ratio)[0]), 3), "spearman_new": round(float(spearmanr(rr.new_maxg, rr.ratio)[0]), 3)}
print("pooled", B["pooled_cross_event"]); out["B_ufifas"] = B
out["C_stormevents"] = "see stormevents_detection_check.json (old S TC AUC 0.913, new 0.978; old S better on non-TC flood/wind by design)"
json.dump(out, open(HERE / "external_checks_old_S.json", "w"), indent=1, default=float); print("DONE")
