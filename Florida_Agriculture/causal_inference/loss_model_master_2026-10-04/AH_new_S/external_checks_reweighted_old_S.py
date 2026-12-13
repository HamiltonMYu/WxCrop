"""Old four-factor S with unequal exponents: S_rw = (1+w)^aw (1+r)^ar (1+h)^ah (1+d)^ad - 1. Weights from the StormEvents logistic (AA, log1p scale: 2.88/2.38/0.46/0.36), normalized so they sum to 4 (equal-weight = 1 each); plus a 'w,r only' variant. Same three external checks."""
import json, numpy as np, pandas as pd, itertools
from pathlib import Path
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02"); AA = M / "AA_noaa_stormevents"
z = np.load(IP / "daily_factors.npz", allow_pickle=True); q = json.load(open(IP / "candidate.json"))["q95"]; V = z["values"]; dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); cidx = {c: i for i, c in enumerate(cs)}
F = {k: np.nan_to_num(V[..., i]) / q[k] for i, k in enumerate("wrhd")}
def Sw(aw, ar, ah, ad): return (1 + F["w"]) ** aw * (1 + F["r"]) ** ar * (1 + F["h"]) ** ah * (1 + F["d"]) ** ad - 1
lg = np.array([2.878, 2.377, 0.463, 0.356]); lg = lg / lg.sum() * 4
VARIANTS = {"equal": Sw(1, 1, 1, 1), "stormevents_weights": Sw(*lg), "w_r_only": Sw(1, 1, 0, 0), "w_only": Sw(1, 0, 0, 0)}
print("weights stormevents:", lg.round(2))
def wmax(arr, c, d0, d1):
    m = (dates >= d0) & (dates <= d1); return float(arr[m, cidx[c]].max()) if c in cidx and m.any() else np.nan
out = {}
g = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); g["county_code"] = g.county_code.str.zfill(3)
r = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); r["county_code"] = r.county_code.str.zfill(3)
def concord(x, y):
    n = a = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a += (y[i] > y[j]) == (x[i] > x[j])
    return round(a / n, 3) if n else None
# StormEvents TC labels (rebuild from AA script)
src = open(AA / "fit_s_vs_stormevents.py").read(); ns = {}
exec(src.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), ns)
keep = (dates >= "2004-01-01") & (dates <= "2024-12-31"); yTC = ns["labels"]["TC"].ravel()
def auc(score, y):
    rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
for name, S in VARIANTS.items():
    g["s"] = [wmax(S, c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(g.county_code, g.season_end_year)]
    r["s"] = [wmax(S, c, d0, d1) for c, d0, d1 in zip(r.county_code, r.window_start, r.window_end)]
    gg = g.dropna(subset=["s"]); rr = r.dropna(subset=["s", "ratio"])
    res = {"nass_spearman": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "ufifas_cross_event_concord": concord(rr.s.values, rr.ratio.values), "ufifas_cross_event_spearman": round(float(spearmanr(rr.s, rr.ratio)[0]), 3),
           "ufifas_by_event_spearman": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}, "stormevents_TC_auc": round(auc(S[keep].ravel(), yTC), 3)}
    out[name] = res; print(name, res)
out["new_S_reference"] = {"nass_spearman": 0.627, "ufifas_cross_event_concord": 0.686, "ufifas_cross_event_spearman": 0.508, "stormevents_TC_auc": 0.978}
json.dump(out, open(HERE / "external_checks_reweighted_old_S.json", "w"), indent=1, default=float); print("DONE")
