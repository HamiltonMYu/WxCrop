#!/usr/bin/env python3
"""BA. Emulate the deployed dry-heat forecast fill on archived NBM runs and write county_date_dz.csv and filled_days.csv.
Run from the repo root: /path/to/WxCrop/.venv/bin/python Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/BA_dryheat_forecast_test/build_forecast_fill.py [stride_days]
Policy: policy.json (frozen before this script was first run). No Agents code is modified; patches are in-process only; nothing is written under runtime/."""
import json, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import Agents.Hazard_Layers as HL
import Agents.County_Daily_Drought as CDD
from Agents.On_Demand_Weather import WeatherDataError
import requests

HERE = Path(__file__).resolve().parent
STRIDE = int(sys.argv[1]) if len(sys.argv) > 1 else 5
LEADS = (1, 3, 5, 7); YEARS = (2021, 2022, 2023, 2024, 2025)
TL = threading.local()

# ---- in-process patches (thread-local control) -------------------------------------------------------------
_orig_series = HL._GridMet.series.__func__
def _series_cut(cls, start, end, var):
    days, a = _orig_series(cls, start, end, var)
    cut = getattr(TL, "cutoff", None)
    if cut is None: return days, a
    m = days <= np.datetime64(cut); return days[m], a[m]
HL._GridMet.series = classmethod(_series_cut)
HL._utc_today = lambda: getattr(TL, "today", datetime.now(timezone.utc).date())

_nbm = HL._NBM
def _get_many_at(ends, kind):
    """Same leads/suffix logic as _NbmExtra.get_many, but the run is the thread's archived issue (step back 6 h up to 4 times)."""
    issue = TL.issue; min_lead = {"tmin": 12, "tmax": 12, "tcdc": 1, "apcp": 6}[kind]; last_err = None
    for back in range(5):
        t = issue - timedelta(hours=6 * back); leads = [int((e - t).total_seconds() // 3600) for e in ends]
        if all(min_lead <= L <= 240 for L in leads):
            try:
                arrs = []
                for L in leads:
                    suffix = {"tmin": f":TMIN:2 m above ground:{L-12}-{L} hour min fcst:", "tmax": f":TMAX:2 m above ground:{L-12}-{L} hour max fcst:", "tcdc": f":TCDC:surface:{L} hour fcst:", "apcp": f":APCP:surface:{L-6}-{L} hour acc fcst:"}[kind]
                    v, tr, crs = _nbm._read(t, L, suffix)
                    if kind in ("tmin", "tmax") and np.nanmean(v) > 100: v = v - 273.15
                    arrs.append(v)
                TL.used.add(t.isoformat()); return arrs, tr, crs, t
            except (WeatherDataError, requests.RequestException) as exc: last_err = exc
    TL.missing.add(f"{kind}@{ends[0].isoformat()}"); raise WeatherDataError(f"NBM {kind} not available for {ends[0]:%Y-%m-%d %HZ} from {issue:%Y-%m-%d %HZ}: {last_err}", status_code=404)
_nbm.get_many = _get_many_at

# ---- reference series ------------------------------------------------------------------------------------------
B = CDD._base(); DATES, CODES = B["dates"], B["codes"]; Z = CDD._table(); assert list(map(str, Z["counties"])) == CODES, "county order"
def dz_on(day: date, dates, P, E, H):
    s120, s30, hh = CDD._features(dates, P, E, H); dz, slow, _S = CDD._season_values(dates, s120, s30, hh, day); return dz, slow
def ref_dz(day: date):
    keep = DATES <= pd.Timestamp(day); return dz_on(day, DATES[keep], B["P"][keep], B["PET"][keep], B["dd32"][keep])

def one(job):
    d, L = job; cut = d - timedelta(days=L); t0 = time.time()
    TL.cutoff = cut; TL.today = d; TL.issue = datetime(cut.year, cut.month, cut.day, 12, tzinfo=timezone.utc); TL.used = set(); TL.missing = set()
    try: days, fP, fE, fH, info = CDD._extension(cut + timedelta(days=1), d)
    except Exception as exc: return {"error": f"{d} L{L}: {exc!r}"}
    keep = DATES <= pd.Timestamp(cut)
    dates = DATES[keep].append(pd.DatetimeIndex(days.astype("datetime64[ns]")))
    P = np.vstack([B["P"][keep], fP]); E = np.vstack([B["PET"][keep], fE]); H = np.vstack([B["dd32"][keep], fH])
    dz_f, slow_f = dz_on(d, dates, P, E, H)
    dz_p, slow_p = dz_on(d, DATES[keep], B["P"][keep], B["PET"][keep], B["dd32"][keep])          # persistence: stop at the last observation
    dz_r, slow_r = ref_dz(d)
    rows = [{"date": str(d), "lead": L, "county_code": c, "dz_ref": float(dz_r[j]), "dz_nbm": float(dz_f[j]), "dz_persist": float(dz_p[j]), "slow_ref": float(slow_r[j]), "slow_nbm": float(slow_f[j]),
             "tier_ref": CDD._tier(float(dz_r[j])), "tier_nbm": CDD._tier(float(dz_f[j])), "tier_persist": CDD._tier(float(dz_p[j])),
             "filled": int(info["filled"]), "sources": "|".join(sorted(info["sources"])), "issues": "|".join(sorted(TL.used)), "missing_fields": len(TL.missing)} for j, c in enumerate(CODES)]
    # filled-day skill: NBM-filled county P and dd32 vs the research series, by horizon
    fd = []
    for i, dd in enumerate(days):
        t = DATES.get_loc(pd.Timestamp(dd)); h = (pd.Timestamp(dd).date() - cut).days
        for j, c in enumerate(CODES):
            fd.append({"date": str(d), "lead": L, "day": str(pd.Timestamp(dd).date()), "horizon": h, "county_code": c, "P_obs": float(B["P"][t, j]), "P_nbm": float(fP[i, j]), "PET_obs": float(B["PET"][t, j]), "PET_clim": float(fE[i, j]), "dd32_obs": float(B["dd32"][t, j]), "dd32_nbm": float(fH[i, j])})
    return {"rows": rows, "filled": fd, "secs": time.time() - t0, "missing": sorted(TL.missing)}

if __name__ == "__main__":
    t0 = time.time(); dates = [date(y, 4, 1) + timedelta(days=k) for y in YEARS for k in range(0, 153, STRIDE)]; dates = [d for d in dates if d <= date(d.year, 8, 31)]
    # table check: reference from the research csv vs the research npz Dz_season on every test date
    chk = []
    for d in dates:
        dz_r, _ = ref_dz(d); t = Z["didx"][str(d)]; chk.append(float(np.nanmax(np.abs(dz_r - np.nan_to_num(Z["Dz_season"][t].astype(float))))))
    print(f"{len(dates)} dates; reference vs research table: max |diff| = {max(chk):.2e}", flush=True)
    jobs = [(d, L) for d in dates for L in LEADS]; print(len(jobs), "jobs", flush=True)
    out, filled, errs, missing = [], [], [], []
    with ThreadPoolExecutor(10) as ex:
        for k, r in enumerate(ex.map(one, jobs)):
            if "error" in r: errs.append(r["error"]); print(r["error"], flush=True); continue
            out += r["rows"]; filled += r["filled"]; missing += r["missing"]
            if k % 40 == 0: print(f"{k}/{len(jobs)} {time.time()-t0:.0f}s last job {r['secs']:.1f}s", flush=True)
    R = pd.DataFrame(out); R.to_csv(HERE / "county_date_dz.csv", index=False); F = pd.DataFrame(filled); F.to_csv(HERE / "filled_days.csv.gz", index=False)
    json.dump({"dates": [str(d) for d in dates], "stride_days": STRIDE, "jobs": len(jobs), "errors": errs, "missing_fields": missing, "table_check_max_abs_diff": max(chk), "wall_s": round(time.time() - t0)}, open(HERE / "build_info.json", "w"), indent=1)
    print(f"DONE {len(R)} rows, {len(F)} filled-day rows, {len(errs)} errors, {len(missing)} missing fields, {time.time()-t0:.0f}s", flush=True)
