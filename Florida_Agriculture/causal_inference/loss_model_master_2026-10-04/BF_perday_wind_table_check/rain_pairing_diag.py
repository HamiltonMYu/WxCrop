"""Diagnostic for the rerun (2026-12-08): why do the outside-record scores of the adopted form fall slightly under the per-day wind table? Hypothesis: under the deployed rule the
storm's peak wind sits on three days, so it meets the heaviest rain of the passage, whereas per day the peak wind meets only the rain of its own UTC day. Test: the per-day wind
with the rain of each storm day replaced by the largest daily rain z of that day and its two neighbours. Deployed parameters, nothing refitted. Writes rain_pairing_diag.json. Reads only."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); L = V.load_labels(C); dates, cs, cidx = C["dates"], C["cs"], C["cidx"]
zo = np.load(M / "AH_new_S/daily_S_storm_2004_2024.npz", allow_pickle=True); zp = np.load(HERE / "perday_table_2004_2024.npz", allow_pickle=True)
w_dep, w_pd, sd = zo["w_day"].astype(float), zp["w_day"].astype(float), zp["storm_day"].astype(bool); r0 = C["r_t"].copy()
r3 = np.maximum.reduce([r0, np.vstack([r0[:1], r0[:-1]]), np.vstack([r0[1:], r0[-1:]])]); r_pass = np.where(sd, r3, r0)
yTC = L["yTC"].reshape(w_dep.shape).astype(bool); out = {}
def score(name, w, r):
    C2 = dict(C); C2["r_t"] = r; H = V.H_daily(C2, w); S = V.S_daily(C2, w); ext = V.external(C2, L, S)
    rep = L["rep"].copy(); rep["s"] = [float(S[(dates >= d0) & (dates <= d1), cidx[c_]].max()) if c_ in cidx and ((dates >= d0) & (dates <= d1)).any() else np.nan for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]
    by = {e: V.concord(g.s.values, g.ratio.values) for e, g in rep.dropna(subset=["s", "ratio"]).groupby("event")}
    out[name] = {"auc_H_cyclone_county_days": round(V.auc(H.ravel(), yTC.ravel()), 4), "ufifas_order_through_S": ext["ufifas_concord"], "nass_citrus_spearman": ext["nass_spearman"], "rma_storm_month_spearman": ext["rma_storm_spearman"], "ufifas_by_storm": by}
    print(name, json.dumps(out[name]))
score("deployed wind, rain of the day", w_dep, r0); score("per-day wind, rain of the day", w_pd, r0); score("per-day wind, largest rain of the day and its neighbours on storm days", w_pd, r_pass)
score("per-day wind, no rain multiplier", w_pd, np.zeros_like(r0)); score("deployed wind, no rain multiplier", w_dep, np.zeros_like(r0))
# 2026-12-09: which neighbour carries the gain? The day before is rain that has already fallen when the wind arrives; the day after is known only afterwards.
rp = np.where(sd, np.maximum(r0, np.vstack([r0[:1], r0[:-1]])), r0); rn = np.where(sd, np.maximum(r0, np.vstack([r0[1:], r0[-1:]])), r0)
score("per-day wind, largest rain of the day and the day before on storm days", w_pd, rp); score("per-day wind, largest rain of the day and the day after on storm days", w_pd, rn)
json.dump(out, open(HERE / "rain_pairing_diag.json", "w"), indent=1, default=str)
