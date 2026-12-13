"""gridMET Florida subset via OPeNDAP (THREDDS): pr, pet, tmmx, vpd, srad daily 2003-2025 -> per-year npz on the native 4 km grid, FL box."""
import time, numpy as np, xarray as xr
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE / "gridmet"; OUT.mkdir(exist_ok=True)
VARS = {"pr": "precipitation_amount", "pet": "potential_evapotranspiration", "tmmx": "air_temperature", "vpd": "mean_vapor_pressure_deficit", "srad": "surface_downwelling_shortwave_flux_in_air"}
for year in range(2003, 2027):
    out = OUT / f"gridmet_fl_{year}.npz"
    if out.exists(): continue
    t0 = time.time(); data = {}; ok = True
    for v, name in VARS.items():
        try:
            ds = xr.open_dataset(f"http://thredds.northwestknowledge.net:8080/thredds/dodsC/MET/{v}/{v}_{year}.nc", decode_times=True)
            sub = ds[name].sel(lat=slice(31.2, 24.4), lon=slice(-87.8, -79.9)); a = sub.values.astype("float32"); data[v] = a; data["lat"] = sub.lat.values; data["lon"] = sub.lon.values; data["day"] = sub.day.values.astype("datetime64[D]") if "day" in sub.dims else sub.time.values.astype("datetime64[D]")
        except Exception as e:
            print("YEAR", year, v, "FAILED", repr(e)[:160], flush=True); ok = False; break
    if ok: np.savez_compressed(out, **data); print("YEAR", year, {k: data[k].shape for k in VARS}, f"{time.time()-t0:.0f}s", flush=True)
print("ALL DONE", flush=True)
