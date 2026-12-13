"""On-demand seven-day NOAA forecast inputs for the existing weather contract.

Only selected UTC days are fetched.  GRIB messages are byte-range selected; no full CONUS file is saved.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import os
import threading
import time

import numpy as np
import requests

from Agents.On_Demand_Weather import FLORIDA_BBOX, RasterGrid, WeatherDataError

NBM_BASE = os.getenv("NBM_FORECAST_BASE_URL", "https://noaa-nbm-grib2-pds.s3.amazonaws.com").rstrip("/")
REQUEST_TIMEOUT = (10, 30)


def forecast_day(day: date, now: datetime | None = None) -> bool:
    today = (now or datetime.now(timezone.utc)).date()
    return today <= day <= today + timedelta(days=7)


def check_forecast_day(day: date, now: datetime | None = None) -> None:
    if not forecast_day(day, now):
        raise WeatherDataError("Forecast dates must be today or within the next seven UTC calendar days", status_code=404)


def ending_times(day: date, step: int) -> tuple[datetime, ...]:
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return tuple(start + timedelta(hours=h) for h in range(step, 25, step))


def _stamp(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class ForecastRun:
    issue: datetime

    @property
    def identity(self) -> str:
        return _stamp(self.issue)

    def lead(self, valid: datetime) -> int:
        hours = (valid - self.issue).total_seconds() / 3600
        if not hours.is_integer() or not 1 <= hours <= 240:
            raise WeatherDataError("Requested forecast valid time is outside the selected run", status_code=404)
        return int(hours)

    def nbm_url(self, lead: int) -> str:
        return (f"{NBM_BASE}/blend.{self.issue:%Y%m%d}/{self.issue:%H}/core/"
                f"blend.t{self.issue:%H}z.core.f{lead:03d}.co.grib2")


def _nbm_gust_leads(run: ForecastRun, day: date) -> tuple[int, ...]:
    result = []
    for valid in ending_times(day, 1):
        lead = run.lead(valid)
        if lead <= 36 or (lead <= 192 and lead % 3 == 0) or lead % 6 == 0:
            result.append(lead)
    if not result:
        raise WeatherDataError("No NBM gust samples cover the requested day", status_code=404)
    return tuple(result)


class ForecastRunSelector:
    def __init__(self):
        self._lock = threading.Lock()
        self._cache = {}
        self.session = requests.Session()

    def select(self, day: date, *, latest_before: datetime | None = None) -> ForecastRun:
        if latest_before is None:
            check_forecast_day(day)
        now = datetime.now(timezone.utc)
        bound = min(latest_before or now, now)
        key = (day, bound.date() if latest_before is not None else None)
        with self._lock:
            cached = self._cache.get(key)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1]
            cycle = bound.replace(minute=0, second=0, microsecond=0)
            cycle -= timedelta(hours=cycle.hour % 6)
            end = ending_times(day, 24)[0]
            for _ in range(9):
                run = ForecastRun(cycle)
                lead = int((end - cycle).total_seconds() / 3600)
                if 1 <= lead <= 240:
                    try:
                        gust = set(_nbm_gust_leads(run, day))
                        rain = {run.lead(t) for t in ending_times(day, 6)}
                        if any(n % 6 for n in rain):
                            raise WeatherDataError("NBM six-hour rain alignment changed")
                        complete = True
                        for n in sorted(gust | rain):
                            inventory = self.session.get(run.nbm_url(n) + ".idx", timeout=REQUEST_TIMEOUT)
                            if inventory.status_code != 200:
                                complete = False; break
                            if n in gust and f":GUST:10 m above ground:{n} hour fcst:" not in inventory.text:
                                complete = False; break
                            if n in rain and f":APCP:surface:{n-6}-{n} hour acc fcst:" not in inventory.text:
                                complete = False; break
                        if complete:
                            self._cache[key] = (time.monotonic(), run)
                            return run
                    except (requests.RequestException, ValueError):
                        pass
                cycle -= timedelta(hours=6)
        raise WeatherDataError("No complete NBM forecast run covers this UTC day", status_code=503)


_selector = ForecastRunSelector()


def select_run(day: date) -> ForecastRun:
    if day == datetime.now(timezone.utc).date():
        midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        return _selector.select(day, latest_before=midnight - timedelta(seconds=1))
    return _selector.select(day)


class NbmForecast:
    def __init__(self):
        self.session = requests.Session()
        self._cache = OrderedDict()
        self._lock = threading.RLock()

    def _field(self, run: ForecastRun, lead: int, kind: str, bbox) -> RasterGrid:
        from rasterio.io import MemoryFile
        from rasterio.warp import transform_bounds
        from rasterio.windows import Window, from_bounds
        key = (run.identity, lead, kind, tuple(bbox))
        with self._lock:
            item = self._cache.get(key)
            if item and time.monotonic() - item[0] < 900:
                self._cache.move_to_end(key)
                return item[1]
            url = run.nbm_url(lead)
            try:
                index_response = self.session.get(url + ".idx", timeout=REQUEST_TIMEOUT)
                index_response.raise_for_status()
                lines = index_response.text.splitlines()
                suffix = (f":GUST:10 m above ground:{lead} hour fcst:" if kind == "gust"
                          else f":APCP:surface:{lead-6}-{lead} hour acc fcst:")
                matches = [i for i, line in enumerate(lines) if line.endswith(suffix)]
                if len(matches) != 1 or matches[0] + 1 >= len(lines):
                    raise WeatherDataError("NBM inventory lacks the exact requested forecast field", status_code=404)
                i = matches[0]
                start, stop = int(lines[i].split(":", 2)[1]), int(lines[i + 1].split(":", 2)[1])
                if not 0 < stop - start <= 16 * 1024**2:
                    raise WeatherDataError("NBM field exceeded the bounded byte-range budget", status_code=503)
                response = self.session.get(url, headers={"Range": f"bytes={start}-{stop-1}"}, timeout=REQUEST_TIMEOUT)
                response.raise_for_status()
                if response.status_code != 206 or len(response.content) != stop - start:
                    raise WeatherDataError("NBM did not return the exact selected GRIB field", status_code=503)
                with MemoryFile(response.content) as remote:
                    with remote.open() as ds:
                        expected = "[m/s]" if kind == "gust" else "[kg/(m^2)]"
                        if ds.tags(1).get("GRIB_UNIT") != expected:
                            raise WeatherDataError("NBM forecast field units changed")
                        left, bottom, right, top = transform_bounds("EPSG:4326", ds.crs, *bbox, densify_pts=21)
                        window = from_bounds(left, bottom, right, top, ds.transform).round_offsets().round_lengths()
                        window = window.intersection(Window(0, 0, ds.width, ds.height))
                        if window.width * window.height > 1_000_000:
                            raise WeatherDataError("NBM forecast crop exceeds spatial memory budget", status_code=400)
                        data = np.asarray(ds.read(1, window=window, masked=True).filled(np.nan), dtype="float32")
                        transform = ds.window_transform(window)
                        crs = ds.crs
                valid = run.issue + timedelta(hours=lead)
                grid = RasterGrid(data, transform, crs, "m s-1" if kind == "gust" else "mm",
                    "GUST" if kind == "gust" else "APCP", suffix, (_stamp(valid),), (url,), 1,
                    "NOAA NBM forecast", "nearest", extra_metadata={"data_kind": "forecast",
                        "forecast_issue_time": run.identity, "forecast_lead_hours": lead})
                self._cache[key] = (time.monotonic(), grid)
                self._cache.move_to_end(key)
                while len(self._cache) > 8:
                    self._cache.popitem(last=False)
                return grid
            except requests.RequestException as exc:
                raise WeatherDataError(f"NBM forecast source unavailable: {exc}", status_code=503) from exc

    def _combine(self, fields, *, maximum, units, variable, aggregation, run):
        from dataclasses import replace
        first = fields[0]
        if any(g.values.shape != first.values.shape or g.transform != first.transform or g.crs != first.crs for g in fields):
            raise WeatherDataError("NBM forecast grids differ within the selected day")
        stack = np.stack([g.values for g in fields])
        valid = np.isfinite(stack).all(axis=0) & (stack >= 0).all(axis=0)
        values = np.where(valid, stack.max(axis=0) if maximum else stack.sum(axis=0, dtype="float64"), np.nan).astype("float32")
        return replace(first, values=values, units=units, variable=variable, aggregation=aggregation,
            source_times=tuple(t for g in fields for t in g.source_times),
            source_urls=tuple(dict.fromkeys(u for g in fields for u in g.source_urls)),
            expected_source_samples=len(fields), collection="NOAA NBM forecast",
            warning="Forecast guidance; wind maxima use available forecast samples, which are sparse at longer leads.",
            extra_metadata={"data_kind":"forecast","forecast_issue_time":run.identity})

    def wind(self, day: date, bbox, run: ForecastRun) -> RasterGrid:
        fields = [self._field(run, lead, "gust", bbox) for lead in _nbm_gust_leads(run, day)]
        return self._combine(fields, maximum=True, units="m s-1", variable="GUST",
            aggregation="maximum of available NBM 10 m gust forecast samples in UTC day", run=run)

    def rain(self, day: date, bbox, run: ForecastRun) -> RasterGrid:
        leads = [run.lead(t) for t in ending_times(day, 6)]
        if any(lead % 6 for lead in leads):
            raise WeatherDataError("NBM six-hour rain periods do not align with UTC day")
        fields = [self._field(run, lead, "rain", bbox) for lead in leads]
        return self._combine(fields, maximum=False, units="mm", variable="APCP",
            aggregation="sum of four nonoverlapping 6-hour NBM QPF periods", run=run)

    def rain_7d(self, day: date, bbox, run: ForecastRun) -> RasterGrid:
        """Historical completed days plus issued NBM forecasts, never future analyses."""
        from Agents.Daily_Rain import AorcDailyRain, _land_average
        from dataclasses import replace
        today = datetime.now(timezone.utc).date()
        fields = []
        day_sources = []
        fallback_days = []
        for offset in range(6, -1, -1):
            d = day - timedelta(days=offset)
            if d < today:
                try:
                    historical = AorcDailyRain().fetch(d, bbox)
                    fields.append(historical)
                    day_sources.append({"date": str(d), "source": historical.collection})
                except WeatherDataError as exc:
                    if exc.status_code != 404:
                        raise
                    midnight = datetime(d.year,d.month,d.day,tzinfo=timezone.utc)
                    prior = _selector.select(d,latest_before=midnight-timedelta(seconds=1))
                    fields.append(self.rain(d,bbox,prior))
                    day_sources.append({"date": str(d), "source": "archived NBM forecast", "issue": prior.identity})
                    fallback_days.append(str(d))
            elif d == today:
                # The selected run began after today's first QPF period.  Use
                # one already issued before 00Z for the full current UTC day.
                prior = _selector.select(d, latest_before=datetime(d.year,d.month,d.day,tzinfo=timezone.utc)-timedelta(seconds=1))
                fields.append(self.rain(d, bbox, prior))
                day_sources.append({"date":str(d),"source":"issued NBM forecast","issue":prior.identity})
            else:
                fields.append(self.rain(d, bbox, run))
                day_sources.append({"date":str(d),"source":"issued NBM forecast","issue":run.identity})
        target = fields[-1]
        arrays = [g.values if g.crs == target.crs and g.transform == target.transform and g.values.shape == target.values.shape
                  else _land_average(g, target, 0) for g in fields]
        data = np.stack(arrays)
        complete = np.isfinite(data).all(axis=0) & (data >= 0).all(axis=0)
        values = np.where(complete, data.sum(axis=0,dtype="float64"), np.nan).astype("float32")
        return replace(target,values=values,variable="APCP_7d",
            aggregation="seven complete UTC daily totals, completed AORC days plus issued NBM forecast days",
            source_times=tuple(t for g in fields for t in g.source_times),
            source_urls=tuple(dict.fromkeys(u for g in fields for u in g.source_urls)),
            expected_source_samples=sum(g.expected_source_samples or 0 for g in fields),
            warning="Seven-day total uses published AORC where available and archived/issued NBM guidance otherwise; archived forecasts are not observations. Missing days remain NoData.",
            extra_metadata={**(target.extra_metadata or {}),"rain_7d_day_sources":day_sources,
                            "archived_forecast_fallback_days":fallback_days})


_nbm=NbmForecast()


def forecast_layer(layer: str, day: date, bbox=FLORIDA_BBOX):
    check_forecast_day(day)
    run=select_run(day)
    if layer=="wind":return _nbm.wind(day,bbox,run)
    if layer=="precip":return _nbm.rain_7d(day,bbox,run)
    raise WeatherDataError("Unknown forecast weather layer",status_code=404)
