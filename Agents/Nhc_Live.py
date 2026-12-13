"""Live NHC tropical-cyclone wind for the forecast window (today .. today + 7 UTC days).

Source: NOAA National Hurricane Center ATCF files (public, anonymous)
  - https://www.nhc.noaa.gov/CurrentStorms.json            active storms
  - https://ftp.nhc.noaa.gov/atcf/fst/<id>.fst             official forecast (OFCL: position, vmax, 34/50/64 kt quadrant radii, tau 0..120 h)
  - https://ftp.nhc.noaa.gov/atcf/btk/b<id>.dat            best track so far (used for the hours of the day before the latest advisory)

The wind field is the same parametric profile used for the HURDAT county wind dose in the loss model (monotone through RMW, R64, R50, R34,
Willoughby-Rahn RMW when missing), taken as the daily (UTC) maximum sustained wind. Backtest and limits: Florida_Agriculture/causal_inference/
loss_model_master_2026-10-04/AT_nhc_forecast_test/README.md (county-wind error 4-6 m/s at 0-96 h vs 11-15 m/s for NBM gust/1.3; track error limits long leads).

Use: `nhc_first_forecast_layer("wind", day)` returns the NHC-derived layer on days when an active Atlantic storm puts >= 10 m/s on Florida,
otherwise the NBM layer. This module has no side effects on import.
"""
from __future__ import annotations

import dataclasses
import gzip
import io
import math
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np
import requests

CURRENT_STORMS_URL = "https://www.nhc.noaa.gov/CurrentStorms.json"
FST_URL = "https://ftp.nhc.noaa.gov/atcf/fst/{id}.fst"
BTK_URL = "https://ftp.nhc.noaa.gov/atcf/btk/b{id}.dat"
KT = 0.514444
NEAR_KM = 600.0
MIN_FL_WIND = 10.0          # m/s: a storm "affects Florida" on a day when the field reaches this anywhere in the state
GRID_STEP = 0.02            # degrees (~2 km) output grid over the Florida bounding box
CACHE_SECONDS = 600


@dataclass
class Pt:
    t: datetime
    lat: float
    lon: float
    vmax: float
    radii: dict
    rmw_nm: float


# ---------------------------------------------------------------- ATCF parsing
def parse_atcf(text: str, tech: str) -> dict[datetime, dict[int, dict]]:
    """{advisory/fix time: {tau: point}} for rows with the given technique (OFCL for .fst, BEST for btk)."""
    out: dict[datetime, dict[int, dict]] = {}
    for line in text.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 12 or p[4] != tech:
            continue
        try:
            dtg = datetime.strptime(p[2], "%Y%m%d%H").replace(tzinfo=timezone.utc); tau = int(p[5])
            lat = float(p[6][:-1]) / 10 * (-1 if p[6][-1] == "S" else 1); lon = float(p[7][:-1]) / 10 * (-1 if p[7][-1] == "W" else 1); vmax = float(p[8])
        except (ValueError, IndexError):
            continue
        if tau > 120:
            continue
        d = out.setdefault(dtg, {}).setdefault(tau, {"lat": lat, "lon": lon, "vmax": vmax if vmax > 0 else np.nan,
                                                     "radii": {34: [np.nan] * 4, 50: [np.nan] * 4, 64: [np.nan] * 4}, "rmw": np.nan})
        try:
            rad = int(p[11])
        except ValueError:
            rad = 0
        if rad in (34, 50, 64):
            for q in range(4):
                try:
                    v = float(p[13 + q]); d["radii"][rad][q] = v if v > 0 else np.nan
                except (ValueError, IndexError):
                    pass
        try:
            r = float(p[19]); d["rmw"] = r if r > 0 else d["rmw"]
        except (ValueError, IndexError):
            pass
    return out


def build_track(fst: dict, btk: dict) -> list[Pt]:
    """Best-track fixes before the latest advisory, then the official forecast from that advisory on."""
    if not fst:
        return []
    adv = max(fst)
    pts = [Pt(dtg, v[0]["lat"], v[0]["lon"], v[0]["vmax"], v[0]["radii"], v[0]["rmw"]) for dtg, v in sorted(btk.items()) if dtg < adv and 0 in v and not np.isnan(v[0]["vmax"])]
    pts += [Pt(adv + timedelta(hours=t), d["lat"], d["lon"], d["vmax"], d["radii"], d["rmw"]) for t, d in sorted(fst[adv].items()) if not np.isnan(d["vmax"])]
    return pts


# ---------------------------------------------------------------- wind field (same profile as build_hurdat_wind_dose.py)
def _lerp(a: float, b: float, w: float) -> float:
    if np.isnan(a) and np.isnan(b):
        return np.nan
    if np.isnan(a):
        return b
    if np.isnan(b):
        return a
    return a * (1 - w) + b * w


def interp_hourly(pts: list[Pt]) -> list[Pt]:
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(round((b.t - a.t).total_seconds() / 3600)))
        for k in range(n):
            w = k / n
            out.append(Pt(a.t + timedelta(hours=(b.t - a.t).total_seconds() / 3600 * w), a.lat * (1 - w) + b.lat * w, a.lon * (1 - w) + b.lon * w, _lerp(a.vmax, b.vmax, w),
                          {th: [_lerp(a.radii[th][q], b.radii[th][q], w) for q in range(4)] for th in (34, 50, 64)}, _lerp(a.rmw_nm, b.rmw_nm, w)))
    if pts:
        out.append(pts[-1])
    return out


def _haversine(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def _quadrant(lon_c, lat_c, lon, lat):
    dlon = np.radians(lon - lon_c); lat1, lat2 = np.radians(lat_c), np.radians(lat)
    x = np.sin(dlon) * np.cos(lat2); y = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(dlon)
    return (((np.degrees(np.arctan2(x, y)) + 360) % 360) // 90).astype(int)   # 0 NE, 1 SE, 2 SW, 3 NW


def _profile(d_km, quad, pt: Pt):
    """Sustained wind (kt) at distance d_km for each cell."""
    vmax = pt.vmax
    rmw_km = pt.rmw_nm * 1.852 if not np.isnan(pt.rmw_nm) else 51.6 * math.exp(-0.0223 * vmax + 0.0281 * abs(pt.lat))   # Willoughby & Rahn 2004
    out = np.zeros_like(d_km)
    for q in range(4):
        m = quad == q
        if not m.any():
            continue
        knots = [(rmw_km, vmax)]
        for th in (64, 50, 34):
            r = pt.radii[th][q]
            if not np.isnan(r) and vmax > th and r * 1.852 > knots[-1][0]:
                knots.append((r * 1.852, float(th)))
        rs = np.array([k[0] for k in knots]); vs = np.array([k[1] for k in knots]); d = d_km[m]
        v = np.interp(d, rs, vs)
        inner = d < rs[0]; v[inner] = vmax * np.sqrt(np.clip(d[inner] / rs[0], 0, 1))
        outer = d > rs[-1]; v[outer] = vs[-1] * np.sqrt(rs[-1] / d[outer])
        out[m] = v
    return out


def day_max_field(pts: list[Pt], day: date, lon: np.ndarray, lat: np.ndarray) -> np.ndarray | None:
    """Maximum sustained wind (m/s) over the UTC `day` on the lon/lat arrays (any shape); None if the track has no hour in that day."""
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc); end = start + timedelta(days=1)
    hours = [p for p in interp_hourly(pts) if start <= p.t < end]
    if not hours:
        return None
    flat_lon, flat_lat = lon.ravel(), lat.ravel(); best = np.zeros(flat_lon.size)
    for p in hours:
        d = _haversine(p.lon, p.lat, flat_lon, flat_lat); m = d <= NEAR_KM
        if not m.any():
            continue
        v = _profile(d[m], _quadrant(p.lon, p.lat, flat_lon[m], flat_lat[m]), p) * KT
        best[m] = np.maximum(best[m], v)
    return best.reshape(lon.shape)


# ---------------------------------------------------------------- live service
class NhcLive:
    def __init__(self, basins: tuple[str, ...] = ("al",)):
        self.basins = basins; self.session = requests.Session(); self.lock = threading.RLock(); self._cache: dict = {}

    def _get(self, url: str) -> str:
        r = self.session.get(url, timeout=(8, 25)); r.raise_for_status(); return r.text

    def storms(self) -> list[dict]:
        """Active storms in the configured basins with their tracks. Cached; errors return [] and are recorded in `last_error`."""
        with self.lock:
            hit = self._cache.get("storms")
            if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
                return hit[1]
        out, err = [], None
        try:
            for s in requests.get(CURRENT_STORMS_URL, timeout=(8, 25)).json().get("activeStorms", []):
                sid = s["id"].lower()
                if not any(sid.startswith(b) for b in self.basins):
                    continue
                try:
                    fst = parse_atcf(self._get(FST_URL.format(id=sid)), "OFCL")
                    try:
                        btk = parse_atcf(self._get(BTK_URL.format(id=sid)), "BEST")
                    except requests.RequestException:
                        btk = {}
                    track = build_track(fst, btk)
                    if len(track) >= 2:
                        out.append({"id": sid, "name": s.get("name"), "classification": s.get("classification"), "advisory": max(fst).isoformat(), "track": track})
                except requests.RequestException as exc:
                    err = f"{sid}: {exc}"
        except Exception as exc:   # network or JSON problems: behave as "no NHC data"
            err = str(exc)
        with self.lock:
            self.last_error = err; self._cache["storms"] = (time.monotonic(), out)
        return out

    def wind_grid(self, day: date, bbox: tuple[float, float, float, float], storms: list[dict] | None = None):
        """(values m/s sustained on a lon/lat grid, transform, info) when an active storm reaches MIN_FL_WIND in Florida that day; else None."""
        from rasterio.transform import Affine
        storms = self.storms() if storms is None else storms
        if not storms:
            return None
        west, south, east, north = bbox
        lons = west + GRID_STEP * (np.arange(int(round((east - west) / GRID_STEP))) + 0.5); lats = north - GRID_STEP * (np.arange(int(round((north - south) / GRID_STEP))) + 0.5)
        lon, lat = np.meshgrid(lons, lats); field = None; used = []
        for s in storms:
            f = day_max_field(s["track"], day, lon, lat)
            if f is None or f.max() < MIN_FL_WIND:
                continue
            field = f if field is None else np.maximum(field, f); used.append({k: s[k] for k in ("id", "name", "classification", "advisory")})
        if field is None:
            return None
        return field.astype("float32"), Affine(GRID_STEP, 0, west, 0, -GRID_STEP, north), used


_shared: NhcLive | None = None


def shared() -> NhcLive:
    global _shared
    if _shared is None:
        _shared = NhcLive()
    return _shared


def nhc_first_forecast_layer(layer: str, day: date, bbox=None, service: NhcLive | None = None):
    """Forecast layer for `day` (today..+7): NHC-derived wind when an active Atlantic storm affects Florida that day, otherwise the NBM layer.
    Only the wind layer has an NHC variant; other layers pass straight to the NBM/NWM forecast module."""
    from Agents.Forecast_Weather import forecast_layer
    from Agents.On_Demand_Weather import FLORIDA_BBOX
    bbox = bbox or FLORIDA_BBOX
    if layer != "wind":
        return forecast_layer(layer, day, bbox)
    nhc = (service or shared()); hit = None
    try:
        hit = nhc.wind_grid(day, tuple(bbox))
    except Exception as exc:     # never let NHC problems break the base forecast
        nhc.last_error = f"NHC wind failed: {exc}"
    note = {"nhc_checked_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"), "nhc_error": getattr(nhc, "last_error", None)}
    if hit is None:
        g = forecast_layer("wind", day, bbox)
        meta = {**(g.extra_metadata or {}), "wind_source": "NBM", **note}
        return dataclasses.replace(g, extra_metadata=meta, warning=((g.warning + "; ") if g.warning else "") + "no active Atlantic tropical cyclone puts 10 m/s on Florida this day: NOAA NBM gust forecast")
    sustained, transform, used = hit
    from Agents.On_Demand_Weather import RasterGrid
    gust = sustained * 1.3     # layer unit is gust; the hazard index divides by 1.3 again (deployed convention)
    names = ", ".join(f"{u['name']} ({u['id']}, advisory {u['advisory']})" for u in used)
    return RasterGrid(values=gust, transform=transform, crs="EPSG:4326", units="m s-1", variable="wind_gust_equivalent", aggregation="daily maximum of NHC parametric wind (sustained x 1.3)",
                      source_times=tuple(u["advisory"] for u in used), source_urls=(CURRENT_STORMS_URL, "https://ftp.nhc.noaa.gov/atcf/fst/"), expected_source_samples=len(used), collection="NHC official forecast: " + names, resampling="bilinear",
                      warning="NHC official forecast track and wind radii turned into a wind field; track error grows with lead time (about 100 n mi at 3 days)",
                      extra_metadata={"data_kind": "forecast", "wind_source": "NHC", "storms": used, "tiers_note": "county wind agreement with best track: MAE 4-6 m/s at 0-96 h in backtest", **note})
