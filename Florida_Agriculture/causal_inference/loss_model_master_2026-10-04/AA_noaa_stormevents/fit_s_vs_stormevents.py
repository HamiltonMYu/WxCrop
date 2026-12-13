"""Fit / validate the daily four-factor S against NOAA StormEvents (Florida, 2004-2024).

Policy (written before running):
  * S = ((1+w)(1+r)(1+h)(1+d)-1)/15 with the frozen 2004-2021 Q95 denominators (candidate.json).
  * Unit = county x UTC day, 67 counties, 2004-01-01..2024-12-31.
  * Labels from StormEvents: a county-day is positive for a class if any event of that class
    covers the day (begin..end, local date, capped at 14 days) in that county. Zone (Z) records
    are mapped to counties with the NWS bp05mr24 correlation table (one zone -> several counties).
  * Classes: TC, WIND (non-TC), FLOOD, WEATHER = TC|WIND|FLOOD, FREEZE (negative control:
    S has no temperature term, so detection should be near chance).
  * Metrics: AUC (Mann-Whitney) of S and of each factor; precision of the top 1% county-days.
  * Weight fit: logistic regression of WEATHER on log1p(w,r,h,d), leave-one-year-out 2004-2024;
    held-out AUC compared with equal-weight S. Coefficients = implied weights.
  * Damage ranking: county-events with DAMAGE_CROPS>0 or DAMAGE_PROPERTY>0 (TC/WIND/FLOOD);
    feature = max S over the event window; Spearman pooled and within episodes with >=5 counties.
"""
import json, re, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr, rankdata
from sklearn.linear_model import LogisticRegression

HERE = Path(__file__).resolve().parent
ROOT = Path("/path/to/WxCrop")
FF = ROOT / "research/ipwt_daily/four_factor_index_2026_10_02"
cand = json.load(open(FF / "candidate.json")); Q = cand["q95"]
z = np.load(FF / "daily_factors.npz", allow_pickle=True)
dates = pd.to_datetime(z["dates"]); counties = list(z["counties"]); V = z["values"]  # (T,67,4) w,r,h,d
keep = (dates >= "2004-01-01") & (dates <= "2024-12-31"); dates = dates[keep]; V = V[keep]
w, r, h, d = (V[..., i] / Q[k] for i, k in enumerate("wrhd"))
S = ((1 + w) * (1 + r) * (1 + h) * (1 + d) - 1) / 15
T, C = S.shape
cidx = {c: i for i, c in enumerate(counties)}; didx = {dt: i for i, dt in enumerate(dates)}

# ---------------- StormEvents labels
fl = pd.read_csv(HERE / "florida_stormevents_1996_2026.csv.gz", low_memory=False)
fl = fl[(fl.YEAR >= 2004) & (fl.YEAR <= 2024)].copy()
zone = pd.read_csv(HERE / "nws_zone_county_FL_bp05mr24.psv", sep="|", header=None, dtype=str)
zone_map = {}
for _, row in zone.iterrows():
    zone_map.setdefault(int(row[1]), set()).add(row[6][2:])   # zone number -> county fips (3 digit)
CLASS = {
    "TC": {"Hurricane (Typhoon)", "Hurricane", "Tropical Storm", "Tropical Depression", "Storm Surge/Tide"},
    "WIND": {"High Wind", "Strong Wind", "Thunderstorm Wind"},
    "FLOOD": {"Flood", "Flash Flood", "Heavy Rain", "Coastal Flood"},
    "FREEZE": {"Frost/Freeze", "Cold/Wind Chill", "Extreme Cold/Wind Chill"},
}
def money(s):
    s = s.fillna("0").astype(str).str.strip().str.upper(); m = {"K": 1e3, "M": 1e6, "B": 1e9}
    out = []
    for x in s:
        mm = re.match(r"^([\d.]+)([KMB]?)$", x)
        out.append(float(mm.group(1)) * m.get(mm.group(2), 1) if mm else 0.0)
    return np.array(out)
fl["crop_usd"] = money(fl.DAMAGE_CROPS); fl["prop_usd"] = money(fl.DAMAGE_PROPERTY)
fl["b"] = pd.to_datetime(fl.BEGIN_YEARMONTH.astype(str) + fl.BEGIN_DAY.astype(str).str.zfill(2), format="%Y%m%d")
fl["e"] = pd.to_datetime(fl.END_YEARMONTH.astype(str) + fl.END_DAY.astype(str).str.zfill(2), format="%Y%m%d")
fl["e"] = fl[["b", "e"]].max(axis=1); fl["e"] = fl.e.where((fl.e - fl.b).dt.days <= 14, fl.b + pd.Timedelta(days=14))
def event_counties(row):
    if row.CZ_TYPE == "C": return {f"{int(row.CZ_FIPS):03d}"}
    if row.CZ_TYPE == "Z": return zone_map.get(int(row.CZ_FIPS), set())
    return set()
fl["cset"] = fl.apply(event_counties, axis=1)
labels = {k: np.zeros((T, C), bool) for k in CLASS}
rows = []  # county-event rows for damage ranking
for _, ev in fl.iterrows():
    cls = next((k for k, s in CLASS.items() if ev.EVENT_TYPE in s), None)
    if cls is None or not ev.cset: continue
    t0, t1 = didx.get(ev.b), didx.get(ev.e)
    if t0 is None or t1 is None: continue
    cis = [cidx[c] for c in ev.cset if c in cidx]
    for ci in cis:
        labels[cls][t0:t1 + 1, ci] = True
        if cls != "FREEZE" and (ev.crop_usd > 0 or ev.prop_usd > 0):
            win = slice(t0, t1 + 1)
            rows.append(dict(episode=ev.EPISODE_ID, event_id=ev.EVENT_ID, cls=cls, county=counties[ci], year=ev.YEAR,
                             crop_usd=ev.crop_usd / max(len(cis), 1), prop_usd=ev.prop_usd / max(len(cis), 1),
                             n_counties=len(cis), S_max=np.nanmax(S[win, ci]), w_max=np.nanmax(w[win, ci]),
                             r_max=np.nanmax(r[win, ci]), h_max=np.nanmax(h[win, ci]), d_max=np.nanmax(d[win, ci])))
labels["WEATHER"] = labels["TC"] | labels["WIND"] | labels["FLOOD"]

# ---------------- detection metrics
def auc(score, y):
    m = np.isfinite(score); s, y = score[m], y[m]
    if y.sum() == 0 or (~y).sum() == 0: return float("nan")
    rk = rankdata(s); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(s) - n1)))
def top_precision(score, y, frac=0.01):
    m = np.isfinite(score); s, y = score[m], y[m]; k = max(int(len(s) * frac), 1)
    top = np.argpartition(-s, k)[:k]; return float(y[top].mean())
feat = {"S": S, "w": w, "r": r, "h": h, "d": d, "sum": w + r + h + d, "max": np.nanmax(np.stack([w, r, h, d]), axis=0)}
det = {}
for cls, y in labels.items():
    yv = y.ravel(); det[cls] = {"positives": int(yv.sum()), "base_rate": float(yv.mean())}
    for f, x in feat.items():
        det[cls][f] = {"auc": round(auc(x.ravel(), yv), 4), "top1pct_precision": round(top_precision(x.ravel(), yv), 4)}

# ---------------- LOYO logistic weights
X = np.stack([np.log1p(w), np.log1p(r), np.log1p(h), np.log1p(d)], axis=-1).reshape(-1, 4)
yrs = np.repeat(dates.year.values, C); ok = np.isfinite(X).all(axis=1)
loyo = []
for cls in ("WEATHER", "TC"):
    y = labels[cls].ravel()
    pred = np.full(len(y), np.nan)
    for yr in range(2004, 2025):
        tr = ok & (yrs != yr); te = ok & (yrs == yr)
        if y[tr].sum() == 0 or y[te].sum() == 0: continue
        m = LogisticRegression(C=1.0, max_iter=500, class_weight=None).fit(X[tr], y[tr]); pred[te] = m.decision_function(X[te])
    full = LogisticRegression(C=1.0, max_iter=500).fit(X[ok], y[ok])
    loyo.append({"class": cls, "heldout_auc_logistic": round(auc(pred, y), 4), "auc_equal_weight_S": round(auc(S.ravel(), y), 4),
                 "auc_w_only": round(auc(w.ravel(), y), 4),
                 "coef_log1p_wrhd": [round(float(c), 3) for c in full.coef_[0]], "intercept": round(float(full.intercept_[0]), 3)})

# ---------------- damage ranking
ev = pd.DataFrame(rows)
rank = {}
for dmg in ("crop_usd", "prop_usd"):
    sub = ev[ev[dmg] > 0]
    rank[dmg] = {"n_county_events": int(len(sub)), "n_episodes": int(sub.episode.nunique())}
    for f in ("S_max", "w_max", "r_max", "h_max", "d_max"):
        rank[dmg][f"pooled_spearman_{f}"] = round(float(spearmanr(sub[f], sub[dmg], nan_policy="omit")[0]), 3) if len(sub) > 5 else None
    within = []
    for epi, g in sub.groupby("episode"):
        if len(g) >= 5 and g[dmg].nunique() > 1:
            within.append({"episode": int(epi), "year": int(g.year.iloc[0]), "n": len(g), "cls": g.cls.iloc[0],
                           "rho_S": round(float(spearmanr(g.S_max, g[dmg])[0]), 3), "rho_w": round(float(spearmanr(g.w_max, g[dmg])[0]), 3)})
    rank[dmg]["within_episode"] = within
    rank[dmg]["within_episode_median_rho_S"] = float(np.median([x["rho_S"] for x in within])) if within else None
    rank[dmg]["within_episode_median_rho_w"] = float(np.median([x["rho_w"] for x in within])) if within else None
ev.to_csv(HERE / "county_event_damage_vs_S.csv", index=False)
out = {"policy": __doc__, "n_county_days": int(T * C), "detection": det, "loyo_logistic": loyo, "damage_ranking": rank}
json.dump(out, open(HERE / "s_vs_stormevents_summary.json", "w"), indent=1, default=float)
print(json.dumps({"detection": det, "loyo": loyo, "rank": {k: {kk: vv for kk, vv in v.items() if kk != "within_episode"} for k, v in rank.items()}}, indent=1, default=float))
print("DONE")
