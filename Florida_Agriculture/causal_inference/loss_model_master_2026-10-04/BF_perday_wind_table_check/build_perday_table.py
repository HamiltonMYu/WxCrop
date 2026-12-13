"""The per-day counterpart of AH_new_S/daily_S_storm_2004_2024.npz, for checks only (nothing in the product reads it).
w_day: best-track wind field by UTC day, county p90 of that day, where it is above zero (AT_nhc_forecast_test/daily_wind.csv, source hurdat); ERA5 gust / 1.3 elsewhere.
storm_day: 1 where the per-day field is above zero. r_t, dates and counties are those of the deployed table. H and S use the deployed parameters."""
import sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); zo = np.load(M / "AH_new_S/daily_S_storm_2004_2024.npz", allow_pickle=True)
assert list(pd.to_datetime(zo["dates"])) == list(C["dates"]) and [str(c) for c in zo["counties"]] == C["cs"] and np.abs(zo["r_t"].astype(float) - C["r_t"]).max() < 1e-4
hd = C["D"][(C["D"].source == "hurdat") & (C["D"].w_p90 > 0)]; w = V.w_daily(C, hd); field = np.zeros_like(w); t = hd.day.map(C["didx"]); c = hd.county_code.map(C["cidx"]); ok = t.notna() & c.notna()
np.maximum.at(field, (t[ok].astype(int).values, c[ok].astype(int).values), hd.w_p90[ok].values.astype(float)); assert np.allclose(w[field > 0], field[field > 0])
S = V.S_daily(C, w); assert S.shape == zo["S"].shape and list(zo["groups"]) == V.GROUPS
np.savez_compressed(HERE / "perday_table_2004_2024.npz", dates=zo["dates"], counties=zo["counties"], groups=zo["groups"], w_day=w.astype("float32"), storm_day=(field > 0).astype("float32"), r_t=zo["r_t"], H=V.H_daily(C, w).astype("float32"), S=S.astype("float32"),
                    wind_rule="best-track field by UTC day (county p90) where above zero, ERA5 gust / 1.3 elsewhere", version="check only, 2026-12-08")
dep = zo["w_day"].astype(float); print("county-days with a per-day storm field", int((field > 0).sum()), "| deployed table storm county-days differ from gust/1.3:", int((np.abs(dep - C["w_era"] / 1.3) > 1e-6).sum()), "| S max abs diff vs deployed", float(np.abs(S - zo["S"]).max()))
