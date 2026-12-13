import json, time, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; V2 = HERE.parent / "C_censored_rma/pilot_v2"
import sys, importlib.util
spec = importlib.util.spec_from_file_location("hurdat_dose_v2", V2 / "build_hurdat_wind_dose.py"); mod = importlib.util.module_from_spec(spec); sys.modules["hurdat_dose_v2"] = mod; spec.loader.exec_module(mod); ns = vars(mod)
parse_hurdat, interp_hourly, haversine, bearing_quadrant, wind_profile, county_domain = (ns[k] for k in ("parse_hurdat", "interp_hourly", "haversine", "bearing_quadrant", "wind_profile", "county_domain"))
HURDAT, YEARS, NEAR_KM, KT, FSAID = ns["HURDAT"], ns["YEARS"], ns["NEAR_KM"], ns["KT"], ns["FSAID"]
t0 = time.time(); features, labels, affine = county_domain(); rows, cols = np.nonzero(labels)
x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
from pyproj import Transformer; lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y); lab = labels[rows, cols]
codes = {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}
try:
    import pyogrio; from rasterio.features import rasterize
    g = pyogrio.read_dataframe(FSAID, columns=["ALG_ID"], read_geometry=True).to_crs(5070)
    ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=labels.shape, transform=affine, fill=0, dtype="uint8"); agw = ag[rows, cols].astype(float)
except Exception as e: agw = np.ones(len(rows)); print("ag mask fallback", e)
storms = parse_hurdat(HURDAT); bbox_lon, bbox_lat = (lon.min(), lon.max()), (lat.min(), lat.max()); recs = []
for (sid, name), pts in storms.items():
    yr = int(sid[-4:])
    if yr < YEARS[0] or yr > YEARS[1] or len(pts) < 2: continue
    pts = [p for p in pts if not np.isnan(p.vmax)]
    if len(pts) < 2 or not [p for p in pts if (bbox_lon[0] - 6 <= p.lon <= bbox_lon[1] + 6) and (bbox_lat[0] - 6 <= p.lat <= bbox_lat[1] + 6)]: continue
    hourly = interp_hourly(pts); cellmax = np.zeros(len(rows)); H = {th: np.zeros(len(rows)) for th in (18, 25, 33)}; closest_t = None; closest_d = np.inf
    for pt in hourly:
        if haversine(pt.lon, pt.lat, np.array([np.mean(bbox_lon)]), np.array([np.mean(bbox_lat)]))[0] > NEAR_KM + 400: continue
        d = haversine(pt.lon, pt.lat, lon, lat); m = d <= NEAR_KM
        if not m.any(): continue
        v = wind_profile(d[m], bearing_quadrant(pt.lon, pt.lat, lon[m], lat[m]), pt) * KT
        cellmax[m] = np.maximum(cellmax[m], v)
        for th in H: H[th][m] += (v >= th)
        md = d.mean()
        if md < closest_d: closest_d, closest_t = md, pt.t
    if cellmax.max() < 10: continue
    for lid in np.unique(lab):
        m = lab == lid; aw = agw[m]
        rec = {"storm_id": sid, "storm_name": name, "year": yr, "loss_ym": closest_t.strftime("%Y-%m"), "county_code": codes[lid], "w_h_p90": float(np.quantile(cellmax[m], 0.9))}
        for th in H:
            h = H[th][m]; rec[f"hrs{th}_p90"] = float(np.quantile(h, 0.9)); rec[f"hrs{th}_max"] = float(h.max()); rec[f"hrs{th}_agw"] = float(np.average(h, weights=aw)) if aw.sum() > 0 else float("nan")
        recs.append(rec)
    print(f"{sid} {name} {yr}: max county p90 hrs>=18 {max(r['hrs18_p90'] for r in recs if r['storm_id']==sid):.0f} h  [{time.time()-t0:.0f}s]", flush=True)
S = pd.DataFrame(recs); S.to_csv(HERE / "storm_county_wind_duration.csv", index=False)
agg = {c: "sum" for c in S.columns if c.startswith("hrs")}; agg["w_h_p90"] = "max"
M = S.groupby(["county_code", "loss_ym"]).agg(agg).reset_index(); M.to_csv(HERE / "county_month_wind_duration.csv", index=False)
print("storm-county rows", len(S), "county-months", len(M)); print(M[["w_h_p90", "hrs18_p90", "hrs25_p90", "hrs33_p90"]].describe().round(1).to_string())
from scipy.stats import spearmanr; print("Spearman(hrs18_p90, w_h_p90) over storm-county rows with p90>=18:", round(float(spearmanr(S[S.w_h_p90 >= 18].hrs18_p90, S[S.w_h_p90 >= 18].w_h_p90)[0]), 3))
