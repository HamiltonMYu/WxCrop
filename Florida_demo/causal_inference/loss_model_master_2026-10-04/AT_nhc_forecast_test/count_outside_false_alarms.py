#!/usr/bin/env python3
"""Secondary figure of policy_v2.json: Atlantic storms of 2004-2024 that are NOT among the 98 (best track never reached 10 m/s in Florida) but for which an official advisory had a forecast point
at tau 24..72 h whose largest 34-kt wind radius reached a Florida county cell. The same point test is applied to the 98 for scale. A-deck files are fetched from the public NHC archive and parsed in memory
(nothing but the summary is kept). Output outside_false_alarms.json."""
import sys, gzip, io, json, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import re, requests, numpy as np, pandas as pd
sys.argv = [sys.argv[0], "onset"]
import build_ofcl_wind as B
HERE = Path(__file__).resolve().parent; BASE = "https://ftp.nhc.noaa.gov/atcf/archive"; NM = 1.852; t0 = time.time()
B.init(); lon, lat = B.G["lon"][::25], B.G["lat"][::25]   # every 25th 1-km county cell is ample for a radius test
S98 = set(pd.read_csv(B.PV2 / "storm_county_wind_dose.csv").storm_id.unique()); ses = requests.Session(); ses.headers["User-Agent"] = "python-requests"
def listing(y):
    r = ses.get(f"{BASE}/{y}/", timeout=60); r.raise_for_status(); return sorted(set(re.findall(r"aal(\d{2})" + str(y) + r"\.dat\.gz", r.text)))
def ll(s, neg): v = float(s[:-1]) / 10; return -v if s[-1] in neg else v
def one(job):
    y, nn = job; sid = f"AL{nn}{y}"
    if int(nn) >= 50: return None   # 50+ are test or invest numbers, not named systems
    for k in range(3):
        try: r = requests.get(f"{BASE}/{y}/aal{nn}{y}.dat.gz", timeout=120, headers={"User-Agent": "python-requests"}); r.raise_for_status(); break
        except Exception as exc:
            if k == 2: return {"storm_id": sid, "error": str(exc)[:80]}
            time.sleep(2)
    pts = {}   # (dtg, tau) -> [lat, lon, vmax, r34max]
    for line in gzip.open(io.BytesIO(r.content), "rt", errors="ignore"):
        p = [x.strip() for x in line.split(",")]
        if len(p) < 17 or p[4] != "OFCL": continue
        try: tau = int(p[5]); la = ll(p[6], "S"); lo = ll(p[7], "W"); vmax = float(p[8]); rad = int(p[11] or 0)
        except ValueError: continue
        if not (24 <= tau <= 72): continue
        d = pts.setdefault((p[2], tau), [la, lo, vmax, 0.0])
        if rad == 34:
            try: d[3] = max(d[3], max(float(x or 0) for x in p[13:17]))
            except ValueError: pass
    n_adv = len(set(k[0] for k in pts)); hit_adv = set(); best = None
    for (dtg, tau), (la, lo, vmax, r34) in pts.items():
        if r34 <= 0 or abs(la - 28) > 12 or abs(lo + 83) > 15: continue
        dmin = float(B.haversine(lo, la, lon, lat).min())
        if dmin <= r34 * NM:
            hit_adv.add(dtg)
            if best is None or vmax > best[0]: best = (vmax, dtg, tau, round(dmin), r34)
    return {"storm_id": sid, "in_98": sid in S98, "n_advisories_tau24_72": n_adv, "n_advisories_r34_reaches_florida": len(hit_adv), "example": best}
years = range(2004, 2025); jobs = [(y, nn) for y in years for nn in listing(y)]; print(len(jobs), "a-deck files listed", f"{time.time()-t0:.0f}s", flush=True)
with ThreadPoolExecutor(8) as ex: res = [r for r in ex.map(one, jobs) if r]
err = [r for r in res if "error" in r]; R = pd.DataFrame([r for r in res if "error" not in r])
Dw = pd.read_csv(HERE / "daily_wind.csv"); ev18 = set(Dw[(Dw.source == "hurdat") & (Dw.day_max_ms >= 18)].storm_id)
out = {"definition": "storm counted when at least one official advisory has a forecast point at tau 24..72 h whose largest 34-kt radius (17.5 m/s) reaches a Florida county cell; point test on the forecast radii, more liberal than a county p90 of 18 m/s",
       "n_adeck_storms_2004_2024": int(len(R)), "fetch_errors": err, "outside_98": {"n_storms": int((~R.in_98).sum()), "n_forecast_reached_florida": int(((~R.in_98) & (R.n_advisories_r34_reaches_florida > 0)).sum()),
                                                                                  "n_with_3_or_more_such_advisories": int(((~R.in_98) & (R.n_advisories_r34_reaches_florida >= 3)).sum()),
                                                                                  "storms": R[(~R.in_98) & (R.n_advisories_r34_reaches_florida > 0)][["storm_id", "n_advisories_r34_reaches_florida", "example"]].to_dict("records")},
       "inside_98_for_scale": {"n_storms_with_adeck": int(R.in_98.sum()), "n_forecast_reached_florida": int((R.in_98 & (R.n_advisories_r34_reaches_florida > 0)).sum()), "n_best_track_field_ge18_on_a_florida_cell": len(ev18),
                               "n_both": int((R.in_98 & (R.n_advisories_r34_reaches_florida > 0) & R.storm_id.isin(ev18)).sum())}, "wall_s": round(time.time() - t0)}
json.dump(out, open(HERE / "outside_false_alarms.json", "w"), indent=1, default=str); print(json.dumps({k: v for k, v in out.items() if k != "definition"}, indent=1, default=str)[:3000])
