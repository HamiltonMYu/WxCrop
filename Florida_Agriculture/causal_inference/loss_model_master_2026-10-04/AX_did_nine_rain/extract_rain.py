"""County-mean daily gridMET precipitation for the nine states, one year per call: python extract_rain.py YEAR -> rain/county_daily_YEAR.csv.gz"""
import sys, zipfile, numpy as np, pandas as pd, geopandas as gpd, xarray as xr
from pathlib import Path
HERE = Path(__file__).resolve().parent; (HERE / "rain").mkdir(exist_ok=True)
year = int(sys.argv[1]); out = HERE / "rain" / f"county_daily_{year}.csv.gz"
if out.exists(): sys.exit()
ZIP = "/path/to/WxCrop/Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/I_regional_expansion/sources/cb_2023_us_county_5m.zip"
STATES = {"01", "12", "13", "22", "28", "37", "45", "48", "51"}
cty = gpd.read_file(f"zip://{ZIP}"); cty = cty[cty.STATEFP.isin(STATES)].to_crs(4326)[["GEOID", "geometry"]]
ds = xr.open_dataset(f"http://thredds.northwestknowledge.net:8080/thredds/dodsC/MET/pr/pr_{year}.nc")
sub = ds["precipitation_amount"].sel(lat=slice(40, 24), lon=slice(-107, -75)); lat, lon = sub.lat.values, sub.lon.values
LON, LAT = np.meshgrid(lon, lat); pts = gpd.GeoDataFrame({"iy": np.repeat(np.arange(len(lat)), len(lon)), "ix": np.tile(np.arange(len(lon)), len(lat))}, geometry=gpd.points_from_xy(LON.ravel(), LAT.ravel()), crs=4326)
j = gpd.sjoin(pts, cty, predicate="within")
a = sub.values.astype("float32"); days = pd.to_datetime(sub.day.values); rows = []
for geoid, g in j.groupby("GEOID"):
    v = np.nanmean(a[:, g.iy.values, g.ix.values], axis=1); rows.append(pd.DataFrame({"date": days, "geoid": geoid, "P": v}))
pd.concat(rows).to_csv(out, index=False); print(year, "done", len(j), "cells", flush=True)
