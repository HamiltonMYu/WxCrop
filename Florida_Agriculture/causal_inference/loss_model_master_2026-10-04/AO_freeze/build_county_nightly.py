"""County nightly freeze features from ERA5 per-cell nightly summaries: coldest-cell (min over cells with county weight>0) and weight-mean."""
import glob, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
W = np.load(HERE / "era5_county_weights.npz"); Wm = W["W"]; codes = [str(c) for c in W["county_codes"]]; mask = Wm > 0
rows = []
for f in sorted(glob.glob(str(HERE / "era5_t2m/*_nightly.npz"))):
    z = np.load(f); dates = z["dates"]
    for k in range(len(dates)):
        tmin, dh0, dh2, h0, h2, tp = z["tmin"][k], z["degh_below0"][k], z["degh_below_m2"][k], z["hours_le0"][k], z["hours_le_m2"][k], z["tmax_prev24"][k]
        if not np.isfinite(tmin).any(): continue
        for ci, cc in enumerate(codes):
            m = mask[ci]; w = Wm[ci][m]
            rows.append({"date": str(dates[k]), "county_code": cc, "tmin_cold": float(np.nanmin(tmin[m])), "tmin_mean": float(np.nansum(tmin[m] * w)), "degh0_cold": float(np.nanmax(dh0[m])), "degh0_mean": float(np.nansum(dh0[m] * w)),
                         "degh2_cold": float(np.nanmax(dh2[m])), "degh2_mean": float(np.nansum(dh2[m] * w)), "hours0_cold": float(np.nanmax(h0[m])), "hours2_cold": float(np.nanmax(h2[m])), "tmax_prev24_mean": float(np.nansum(tp[m] * w)) if np.isfinite(tp[m]).all() else np.nan})
df = pd.DataFrame(rows); df.to_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", index=False)
print("rows", len(df), df.date.min(), df.date.max()); print("nights with coldest-cell tmin<=0 by season (Dec-Feb of season end year):")
df["date"] = pd.to_datetime(df.date); df["season"] = np.where(df.date.dt.month >= 10, df.date.dt.year + 1, df.date.dt.year)
print(df[df.tmin_cold <= 0].groupby("season").agg(county_nights=("county_code", "size"), counties=("county_code", "nunique"), min_T=("tmin_cold", "min")).to_string())
