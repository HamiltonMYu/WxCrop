#!/usr/bin/env python3
"""v3 (policy_v3_dayahead.json): county p90 wind of each UTC day D from the official forecast initialised at or before 12 UTC (primary) or 00 UTC (early) of day D - L, L = 1..4 days.
Same wind-field code as build_daily.py. Output daily_wind_dayahead.csv: variant, lead_days, storm_id, day, county_code, w_p90, day_max_ms, advisory."""
import sys, time
sys.argv = [sys.argv[0], "onset"]
from build_ofcl_wind import *            # noqa
import build_ofcl_wind as B
from build_daily import daily_fields
LEAD_DAYS = [1, 2, 3, 4]; VARIANTS = {"primary": 12, "early": 0}

def job(args):
    sid, = args
    if not B.G: B.init()
    adv = parse_adeck(sid); ok = [d for d in sorted(adv) if 0 in adv[d] and len(adv[d]) >= 2]; out = []; cache = {}
    if not ok: return out
    days = pd.date_range(ok[0].normalize(), ok[-1].normalize() + pd.Timedelta(days=5), freq="D")
    for var, hh in VARIANTS.items():
        for L in LEAD_DAYS:
            for D in days:
                cut = D - pd.Timedelta(days=L) + pd.Timedelta(hours=hh); c = [d for d in ok if d <= cut]
                if not c: continue
                dtg = c[-1]
                if dtg not in cache:
                    pts = to_pts(dtg, adv[dtg]); cache[dtg] = daily_fields(pts) if len(pts) >= 2 else {}
                cm = cache[dtg].get(D)
                if cm is None: continue
                w = cm * KT
                if w.max() < 10: continue
                for lid in np.unique(B.G["lab"]):
                    mm = B.G["lab"] == lid
                    out.append({"variant": var, "lead_days": L, "storm_id": sid, "day": D, "county_code": B.G["codes"][lid], "w_p90": float(np.quantile(w[mm], 0.9)), "day_max_ms": float(w.max()), "advisory": dtg})
    return out

if __name__ == "__main__":
    t0 = time.time(); S = pd.read_csv(PV2 / "storm_county_wind_dose.csv", dtype={"county_code": str}); ids = sorted(S.storm_id.unique())
    with Pool(12) as p: res = p.map(job, [(s,) for s in ids], chunksize=1)
    D = pd.DataFrame([r for rs in res for r in rs]); D.to_csv(HERE / "daily_wind_dayahead.csv", index=False); print(D.groupby(["variant", "lead_days"]).storm_id.nunique().to_string(), len(D), f"{time.time()-t0:.0f}s")
