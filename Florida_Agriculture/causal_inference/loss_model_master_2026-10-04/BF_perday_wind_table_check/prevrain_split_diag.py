"""Diagnostic (2026-12-09): does the day-before rain keep the index high after the storm has passed? Splits the storm days by whether the county wind is rising (or at its peak)
or falling against the day before, and scores the day-before rain on each part alone. Deployed parameters. Prints only. Reads only."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); L = V.load_labels(C); dates, cs, cidx = C["dates"], C["cs"], C["cidx"]
zp = np.load(HERE / "perday_table_2004_2024.npz", allow_pickle=True); w = zp["w_day"].astype(float); sd = zp["storm_day"].astype(bool); r0 = C["r_t"].copy()
prev = np.vstack([r0[:1], r0[:-1]]); wprev = np.vstack([w[:1], w[:-1]]); sdprev = np.vstack([sd[:1] * False, sd[:-1]])
rise = sd & (w >= wprev); fall = sd & (w < wprev) & sdprev        # arriving or at its peak / leaving (the storm field was already there the day before and was stronger)
yTC = L["yTC"].reshape(w.shape).astype(bool); tier = lambda h: np.digitize(h, V.H_TIERS)
def H_of(r): C2 = dict(C); C2["r_t"] = r; return V.H_daily(C2, w), C2
H_own, _ = H_of(r0)
def score(name, mask):
    r = np.where(mask, np.maximum(r0, prev), r0); H, C2 = H_of(r); ext = V.external(C2, L, V.S_daily(C2, w)); t = tier(H)
    print(name, {"auc": round(V.auc(H.ravel(), yTC.ravel()), 4), "ufifas": ext["ufifas_concord"], "nass": ext["nass_spearman"], "rma": ext["rma_storm_spearman"], "days_elev+": int((t >= 1).sum()),
                 "cyclone_share_by_tier": [round(float(yTC[t == i].mean()), 3) for i in (1, 2, 3)], "days_raised_to_higher_tier_vs_own_rain": int((t > tier(H_own)).sum())})
    return H
score("own rain", np.zeros_like(sd)); Ha = score("day before, all storm days", sd); Hr = score("day before, only while wind is rising or at its peak", rise); score("day before, only while wind is falling", fall)
up = tier(Ha) > tier(H_own); print("days raised to a higher tier by the day-before rain:", int(up.sum()), "| of them wind rising or at peak:", int((up & rise).sum()), "| wind falling:", int((up & fall).sum()), "| recorded cyclone among rising:", round(float(yTC[up & rise].mean()), 3), "among falling:", round(float(yTC[up & fall].mean()), 3))
lee = cs.index("071"); days = [list(dates.strftime("%Y-%m-%d")).index(d) for d in ("2017-09-09", "2017-09-10", "2017-09-11", "2017-09-12")]
print("Lee Irma H: own", [round(float(H_own[d, lee]), 2) for d in days], "all", [round(float(Ha[d, lee]), 2) for d in days], "rising only", [round(float(Hr[d, lee]), 2) for d in days])
