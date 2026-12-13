"""External checks of S_storm on non-RMA labels: (A) NASS county citrus production loss (G table); (B) UF/IFAS county x event report loss ratios (ipwt report_labels)."""
import json, numpy as np, pandas as pd, itertools
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; IP = M / "_inputs"
z = np.load(HERE / "daily_S_storm_2004_2024.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); G = list(z["groups"]); S = z["S"]; w_day = z["w_day"]
cidx = {c: i for i, c in enumerate(cs)}; gidx = {g: i for i, g in enumerate(G)}
def win_max(county, d0, d1, g=None):
    if county not in cidx: return np.nan
    m = (dates >= d0) & (dates <= d1)
    if not m.any(): return np.nan
    a = S[m, cidx[county]]; return float(a[:, gidx[g]].max()) if g else a
out = {}
# ---------- A. NASS citrus
g = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); g["county_code"] = g.county_code.str.zfill(3)
g["S_citrus_season"] = [win_max(c, f"{y-1}-06-01", f"{y-1}-11-30", "citrus") for c, y in zip(g.county_code, g.season_end_year)]
g["w_season"] = [float(w_day[(dates >= f"{y-1}-06-01") & (dates <= f"{y-1}-11-30"), cidx[c]].max()) if c in cidx else np.nan for c, y in zip(g.county_code, g.season_end_year)]
gg = g.dropna(subset=["S_citrus_season", "d_prod_obs"])
out["A_nass_citrus"] = {"n": int(len(gg)), "seasons": sorted(gg.season_end_year.unique().tolist()),
    "spearman_S_vs_d_prod": round(float(spearmanr(gg.S_citrus_season, gg.d_prod_obs)[0]), 3), "spearman_wind_vs_d_prod": round(float(spearmanr(gg.w_season, gg.d_prod_obs)[0]), 3), "spearman_dRMA_vs_d_prod": round(float(spearmanr(gg.d_rma, gg.d_prod_obs)[0]), 3),
    "median_ratio_S_over_kappa_to_d_prod_where_S>0.05": (lambda m: round(float(np.median(((gg.S_citrus_season / 1.65) / gg.d_prod_obs.clip(lower=0.01))[m])), 2) if m.sum() > 0 else None)(gg.S_citrus_season > 0.05)}
for y, s in gg.groupby("season_end_year"):
    if len(s) >= 8 and s.d_prod_obs.nunique() > 3: out["A_nass_citrus"][f"season_{y}_spearman_S/wind/dRMA"] = (round(float(spearmanr(s.S_citrus_season, s.d_prod_obs)[0]), 2), round(float(spearmanr(s.w_season, s.d_prod_obs)[0]), 2), round(float(spearmanr(s.d_rma, s.d_prod_obs)[0]), 2), int(len(s)))
print("A", json.dumps(out["A_nass_citrus"], indent=0))
# ---------- B. UF/IFAS county x event
r = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); r["county_code"] = r.county_code.str.zfill(3)
old = pd.read_csv(IP / "predictions.csv.gz"); old = old[(old.protocol == "report_forward") & (old.fit_id == -1)][["key", "score"]].drop_duplicates("key")
r = r.merge(old, on="key", how="left")
panel = pd.read_csv(M / "AB_did_causal/panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); panel["county_code"] = panel.county_code.str.zfill(3)
V = panel.groupby(["county_code", "year", "group"]).liability.sum().reset_index()
def s_county(c, y, d0, d1):
    a = win_max(c, d0, d1)
    if a is None or (isinstance(a, float) and np.isnan(a)): return np.nan, np.nan
    smax = a.max(axis=0)  # per group
    v = V[(V.county_code == c) & (V.year == y)].set_index("group").liability.reindex(G).fillna(0).values
    return (float(np.average(smax, weights=v)) if v.sum() > 0 else float(smax.max())), float(smax.max())
r[["S_val_weighted", "S_max_group"]] = [s_county(c, y, d0, d1) for c, y, d0, d1 in zip(r.county_code, r.year, r.window_start, r.window_end)]
rr = r.dropna(subset=["S_val_weighted", "ratio"])
def concord(df, x, y):
    n = a = 0
    for i, j in itertools.combinations(range(len(df)), 2):
        yi, yj, xi, xj = df[y].iloc[i], df[y].iloc[j], df[x].iloc[i], df[x].iloc[j]
        if yi == yj or xi == xj: continue
        n += 1; a += (yi > yj) == (xi > xj)
    return round(a / n, 3) if n else None, n
B = {"n": int(len(rr))}
for ev, s in rr.groupby("event"):
    B[ev] = {"n": int(len(s)), "spearman_new_valw": round(float(spearmanr(s.S_val_weighted, s.ratio)[0]), 3), "spearman_new_maxg": round(float(spearmanr(s.S_max_group, s.ratio)[0]), 3), "spearman_old_S": round(float(spearmanr(s.score, s.ratio, nan_policy="omit")[0]), 3),
             "concord_new": concord(s, "S_val_weighted", "ratio")[0], "concord_old": concord(s, "score", "ratio")[0]}
    print(ev, B[ev])
allc_new, n1 = concord(rr, "S_val_weighted", "ratio"); allc_old, n2 = concord(rr, "score", "ratio")
B["pooled_all_pairs_concordance_new/old"] = (allc_new, allc_old, n1); B["pooled_spearman_new/old"] = (round(float(spearmanr(rr.S_val_weighted, rr.ratio)[0]), 3), round(float(spearmanr(rr.score, rr.ratio, nan_policy="omit")[0]), 3))
print("pooled", B["pooled_all_pairs_concordance_new/old"], B["pooled_spearman_new/old"]); out["B_ufifas"] = B
rr[["event", "county_code", "county", "ratio", "amount", "S_val_weighted", "S_max_group", "score"]].to_csv(HERE / "ufifas_county_event_vs_S.csv", index=False)
json.dump(out, open(HERE / "external_checks.json", "w"), indent=1, default=float); print("DONE")
