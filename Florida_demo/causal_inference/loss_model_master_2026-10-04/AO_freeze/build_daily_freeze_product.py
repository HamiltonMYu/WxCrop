"""Daily county x crop-group freeze products 2004-2025: F (design-exceedance degC), Tmin, S_g = 1-exp(-theta_g phi_g(t)^gamma F)."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(HERE / "fit_freeze_layer.json"))["params"]; th = np.array([P["theta"][g] for g in GROUPS]); gamma = P["gamma"]; rho = P.get("rho", 1.0)
n = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}); n["date"] = pd.to_datetime(n.date)
clim = pd.read_csv(HERE / "county_design_temperature.csv", dtype={"county_code": str}); n = n.merge(clim[["county_code", "p05"]], on="county_code"); n["F"] = np.maximum(n.p05 - n.tmin_cold, 0)
dates = pd.date_range("2004-01-01", "2026-03-31"); cs = sorted(n.county_code.unique()); cidx = {c: i for i, c in enumerate(cs)}; didx = {d: i for i, d in enumerate(dates)}
F = np.zeros((len(dates), len(cs)), "float32"); T = np.full((len(dates), len(cs)), np.nan, "float32"); H0 = np.zeros((len(dates), len(cs)), "float32")
ti = n.date.map(didx); ci = n.county_code.map(cidx); ok = (ti.notna() & ci.notna()).values
F[ti[ok].astype(int).values, ci[ok].astype(int).values] = n.loc[ok, "F"].values; T[ti[ok].astype(int).values, ci[ok].astype(int).values] = n.loc[ok, "tmin_cold"].values; H0[ti[ok].astype(int).values, ci[ok].astype(int).values] = n.loc[ok, "hours0_cold"].values
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dates.dayofyear.values.clip(1, 365)
S = np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * F ** rho) for i, g in enumerate(GROUPS)], axis=-1).astype("float32")
np.savez_compressed(HERE / "daily_freeze_2004_2026.npz", dates=dates.strftime("%Y-%m-%d").values, counties=np.array(cs), groups=np.array(GROUPS), F=F, tmin_cold=T, hours_le0=H0, S=S, T_design_p05={c: float(v) for c, v in zip(clim.county_code, clim.p05)} and np.array([clim.set_index("county_code").p05[c] for c in cs], "float32"),
                    formula="F = max(T_design(county p05 of winter-night coldest-cell Tmin, ERA5 2004-2024) - Tmin_coldest_cell, 0); night = 12Z d..11Z d+1 labelled d; S_g = 1-exp(-theta_g phi_g^gamma F^rho), rho=2")
print("F>0 share of county-nights", round(float((F > 0).mean()), 4), "| max F", round(float(F.max()), 1), "| max S citrus", round(float(S[..., 0].max()), 3))
for d0 in ("2010-01-10", "2010-12-14", "2022-01-30", "2022-12-24", "2025-01-21"):
    t = didx[pd.Timestamp(d0)]; top = sorted(zip(cs, F[t], S[t, :, 0], S[t, :, 7]), key=lambda x: -x[1])[:4]; print(d0, [(c, round(float(f), 1), round(float(sc), 3), round(float(sv), 3)) for c, f, sc, sv in top])
