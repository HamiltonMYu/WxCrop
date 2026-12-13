"""Question 1 for the freeze line: single-quantity AUC of each candidate nightly quantity against
Storm Events Frost/Freeze county-days (2004-2024), same label machinery as select_F.py.
Each quantity is oriented so that larger = more freeze-like under its physical prior; an AUC below 0.5
means the data run the other way. Post hoc (2026-11-04), run so that the paper's first question is
answered for freezes by the same score as for hurricanes. Output: single_factor_auc_freeze.json."""
import json, glob, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AA = M / "AA_noaa_stormevents"
# ---- county-night quantities
e = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}); e["date"] = pd.to_datetime(e.date)
p = pd.read_csv(HERE / "county_nightly_freeze_prism_2003_2026.csv.gz", dtype={"county_code": str}, usecols=["date", "county_code", "tmin_cold", "F_ag_mean"]).rename(columns={"tmin_cold": "tmin_cold_prism"}); p["date"] = pd.to_datetime(p.date) - pd.Timedelta(days=1)  # PRISM day = morning low -> night d-1, as in fit_prism_line.py
c = pd.read_csv(HERE / "county_nightly_tcc_2004_2026.csv.gz", dtype={"county_code": str}); c["date"] = pd.to_datetime(c.date)
n = e.merge(p, on=["date", "county_code"], how="left").merge(c, on=["date", "county_code"], how="left"); n = n[(n.date >= "2004-01-01") & (n.date <= "2024-12-31")]
# v5 fields at the coldest cell / farmland-weighted, as in test_v5.py
W = np.load(HERE / "era5_county_weights.npz"); Wm = W["W"]; codes = [str(cc) for cc in W["county_codes"]]; rows = []
for f in sorted(glob.glob(str(HERE / "era5_t2m/*_v5.npz"))):
    yr = Path(f).name[:4]; z = np.load(f); zn = np.load(HERE / f"era5_t2m/{yr}_nightly.npz"); dates = pd.to_datetime(z["dates"]); tmin = zn["tmin"]; ok = np.isfinite(z["tcc"][:, 0, 0]) & np.isfinite(tmin[:, 0, 0])
    for ci, cc in enumerate(codes):
        m = Wm[ci] > 0; w = Wm[ci][m] / Wm[ci][m].sum(); tm = np.where(m[None], tmin[ok], np.inf).reshape(ok.sum(), -1); cold = tm.argmin(axis=1); flat = lambda a: a[ok].reshape(ok.sum(), -1)
        rows.append(pd.DataFrame({"date": dates[ok], "county_code": cc, "W10N": np.take_along_axis(flat(z["w10"]), cold[:, None], 1)[:, 0], "SOIL": (z["swvl1"][ok][:, m] * w[None]).sum(axis=1), "WARM14": (z["warm14"][ok][:, m] * w[None]).sum(axis=1), "CHILL30": (z["chill30"][ok][:, m] * w[None]).sum(axis=1)}))
n = n.merge(pd.concat(rows, ignore_index=True), on=["date", "county_code"], how="left")
win = n.date.dt.month.isin([11, 12, 1, 2, 3]); cl = n[win].groupby("county_code")[["WARM14", "SOIL"]].agg(["mean", "std"])
n["WARM14_a"] = (n.WARM14 - n.county_code.map(cl[("WARM14", "mean")])) / n.county_code.map(cl[("WARM14", "std")]); n["SOIL_a"] = (n.SOIL - n.county_code.map(cl[("SOIL", "mean")])) / n.county_code.map(cl[("SOIL", "std")])
CANDS = {  # name: (series oriented so larger = more freeze-like under the prior, prior direction note)
    "prism_depth_below_design_p05_agmean": (n.F_ag_mean, "deployed main input"),
    "prism_coldness_minus_tmin": (-n.tmin_cold_prism, "raw night minimum, colder = larger"),
    "era5_coldness_minus_tmin": (-n.tmin_cold, "raw night minimum, coldest cell"),
    "era5_degree_hours_below_0": (n.degh0_cold, "duration x depth"),
    "era5_hours_below_0": (n.hours0_cold, "duration"),
    "era5_prev_day_max_cold": (-n.tmax_prev24_mean, "cold day before (advective)"),
    "era5_clear_sky_minus_tcc": (-n.TCC, "clear night (radiative)"),
    "era5_night_wind_w10": (n.W10N, "windy night (advective)"),
    "era5_warm14_anomaly": (n.WARM14_a, "warm fortnight before (de-hardening)"),
    "era5_chill30_hours": (n.CHILL30, "cold month before"),
    "era5_soil_dry_minus_swvl1_anomaly": (-n.SOIL_a, "dry soil"),
}
for k, (v, _) in CANDS.items(): n[k] = v.values
# ---- StormEvents freeze labels (AA machinery)
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA)
yF = nsAA["labels"]["FREEZE"]; dates = nsAA["dates"]; cs = nsAA["counties"]; didx = {d: i for i, d in enumerate(dates)}; cidx = {cc: i for i, cc in enumerate(cs)}
def auc(score, y): ok = np.isfinite(score); score, y = score[ok], y[ok]; rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
ti = n.date.map(didx); ci = n.county_code.map(cidx); ok = ti.notna() & ci.notna()
out = {"n_county_days": int(yF.size), "freeze_positives": int(yF.sum()), "label": "Storm Events Frost/Freeze, Cold/Wind Chill, Extreme Cold/Wind Chill county-days 2004-2024; night d-1 or d", "auc": {}}
for k, (_, note) in CANDS.items():
    A = np.full((len(dates), len(cs)), np.nan); A[ti[ok].astype(int).values, ci[ok].astype(int).values] = n.loc[ok, k].values
    Aday = np.fmax(A, np.vstack([A[:1] * np.nan, A[:-1]])); out["auc"][k] = {"auc": round(auc(Aday.ravel(), yF.ravel()), 3), "prior": note}
    print(f"{k:40s} AUC {out['auc'][k]['auc']:.3f}  ({note})", flush=True)
json.dump(out, open(HERE / "single_factor_auc_freeze.json", "w"), indent=1); print("DONE")
