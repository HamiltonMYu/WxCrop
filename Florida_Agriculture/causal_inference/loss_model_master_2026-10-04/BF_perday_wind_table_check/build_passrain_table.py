"""Third daily table of the check (2026-12-09): the per-day wind of perday_table_2004_2024.npz, with the rain of each storm day (a county-day with a per-day best-track field)
replaced by the largest daily rain z of that day and its two neighbours, the rain of the storm's passage. Days without a storm field keep their own rain. Deployed parameters.
Writes perday_passrain_table_2004_2024.npz and perday_passrain_H_2004_2024.npz (check only, nothing in the product reads them).
With the argument prevrain the neighbour is the day before alone, rain that has fallen when the wind arrives (perday_prevrain_*.npz)."""
import sys, numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); z = np.load(HERE / "perday_table_2004_2024.npz", allow_pickle=True); zh = np.load(M / "AH_new_S/daily_H_hazard_2004_2024.npz", allow_pickle=True)
w = z["w_day"].astype(float); sd = z["storm_day"].astype(bool); r0 = z["r_t"].astype(float); assert np.abs(r0 - C["r_t"]).max() < 1e-4
KIND = sys.argv[1] if len(sys.argv) > 1 else "passrain"; assert KIND in ("passrain", "prevrain", "prevrise"); prev, nxt = np.vstack([r0[:1], r0[:-1]]), np.vstack([r0[1:], r0[-1:]])
r3 = np.maximum.reduce([r0, prev, nxt]) if KIND == "passrain" else np.maximum(r0, prev); r = np.where(sd, r3, r0)
if KIND == "prevrise": r = np.where(sd & (w >= np.vstack([w[:1], w[:-1]])), r3, r0)   # prevrise: the day-before rain only while the county wind is not below that of the day before (storm arriving or at its peak)
RULE = {"passrain": "on storm days the largest daily rain z of the day and its two neighbours, else the rain of the day", "prevrain": "on storm days the larger daily rain z of the day and the day before, else the rain of the day",
        "prevrise": "on storm days whose county wind is not below that of the day before, the larger daily rain z of the day and the day before, else the rain of the day"}[KIND]
C2 = dict(C); C2["r_t"] = r; H = V.H_daily(C2, w); S = V.S_daily(C2, w)
np.savez_compressed(HERE / f"perday_{KIND}_table_2004_2024.npz", dates=z["dates"], counties=z["counties"], groups=z["groups"], w_day=w.astype("float32"), storm_day=z["storm_day"], r_t=r.astype("float32"), r_t_own_day=r0.astype("float32"),
                    H=H.astype("float32"), S=S.astype("float32"), wind_rule=str(z["wind_rule"]), rain_rule=RULE, version=f"check only, 2026-12-09, per-day wind, {KIND}")
np.savez_compressed(HERE / f"perday_{KIND}_H_2004_2024.npz", dates=zh["dates"], counties=zh["counties"], H=H.astype("float32"), formula=str(zh["formula"]) + f" | per-day wind, {KIND} (check only)")
print("storm county-days", int(sd.sum()), "of which rain raised", int((r > r0 + 1e-9).sum()), "| mean rise of rain z there", round(float((r - r0)[r > r0 + 1e-9].mean()), 3), "| H max abs diff vs per-day own rain", round(float(np.abs(H - z["H"]).max()), 2))
