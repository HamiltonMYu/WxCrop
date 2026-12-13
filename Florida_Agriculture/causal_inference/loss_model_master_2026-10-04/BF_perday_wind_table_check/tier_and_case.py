"""Numbers of the manuscript that read the hurricane daily table and have no script of their own, computed on the tables of the mirror this file is copied into
(make_mirror.py copies it to <mirror>/BF_extra/): (1) the tier frequency table of Fig. 2e (logic of AM_hazard_H/build_v21_products.py, monthly maximum of daily H on the
county-months with insurance records), (2) the quantiles behind the tier boundaries 1, 2, 4 (monthly maximum of H over county-months whose monthly maximum county wind is at
least 17.5 m/s, 67 counties, 2004-2024), (3) the case day of Results (DeSoto and Jackson, 2022-09-28) through the serving code. Writes tier_and_case.json beside itself."""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"
zs = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); zh = np.load(AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True)
dn = pd.to_datetime(zh["dates"]); cs = list(zh["counties"]); H = zh["H"].astype(float); w = zs["w_day"].astype(float)
Hm = pd.DataFrame(H, index=dn, columns=cs).resample("MS").max(); Wm = pd.DataFrame(w, index=dn, columns=cs).resample("MS").max()
out = {"wind_rule": str(zs["wind_rule"])}
# (1) tier frequency table
Hx = Hm.copy(); Hx.index = Hx.index.strftime("%Y-%m"); hm = Hx.stack().rename("H").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
u = pd.read_csv(M / "Y_tail_fix/predictions.csv.gz", dtype={"county_code": str}); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u["obs"] = u.LC * u.liability
cm = u.groupby(["county_code", "loss_ym"]).agg(obs=("obs", "sum")).reset_index().merge(hm, on=["county_code", "loss_ym"])
def freq(d): return {"n": int(len(d)), "p_claim": round(float((d.obs > 0).mean()), 3), "p_claim_gt100k": round(float((d.obs > 1e5).mean()), 3)}
out["tier_table_bins"] = {str(k): freq(d) for k, d in cm.groupby(pd.cut(cm.H, [0, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 100], right=False), observed=True)}
out["tier_table"] = {t: freq(cm[(cm.H >= lo) & (cm.H < hi)]) for t, lo, hi in (("baseline", 0, 1), ("elevated", 1, 2), ("likely", 2, 4), ("severe", 4, 1e9))}
out["tier_table"]["months_with_H_below_0.1"] = freq(cm[cm.H < 0.1])
# (2) quantiles behind the boundaries
for thr in (17.5,):
    v = Hm.values[Wm.values >= thr]; out[f"H_month_max_quantiles_wind_ge_{thr}"] = {"n_county_months": int(len(v)), "p50": round(float(np.quantile(v, .5)), 2), "p75": round(float(np.quantile(v, .75)), 2), "p90": round(float(np.quantile(v, .9)), 2)}
# (3) case day through the serving code, reading the tables of this mirror
_ROOT = Path(__file__).resolve().parents[4]; sys.path.insert(0, str(_ROOT)); sys.path.insert(0, str(_ROOT / "Agents"))
import Agents.Geospatial_Loss_Reporting_Agent as G_
G_._STORM_INDEX_DIR = M; assert not G_._STORM_INDEX_CACHE
case = {}
for c in ("DeSoto", "Jackson"):
    a = G_.assess_storm_risk(c, "2022-09-28", 30); hz = a["hazard"]; cit = [g for g in a.get("groups", a.get("crop_groups", [])) if g.get("group") == "citrus"]
    case[c] = {"H_day": hz.get("H_day"), "H_window_max": hz.get("H_window_max"), "peak_day": hz.get("peak_day"), "tier": a.get("tier"), "tier_on_date": a.get("tier_on_date"), "wind_ms_day": hz.get("wind_ms_day"),
               "citrus": {k: cit[0].get(k) for k in cit[0] if any(s in k.lower() for s in ("s_", "p_", "prob", "expected_loss", "share"))} if cit else None}
out["case_day_2022-09-28"] = case
json.dump(out, open(HERE / "tier_and_case.json", "w"), indent=1, default=str); print(json.dumps(out, indent=1, default=str))
