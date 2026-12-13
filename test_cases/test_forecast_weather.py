"""Contracts for seven-day forecast routing and frozen S normalization."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import numpy as np
from rasterio.transform import from_origin

from Agents.Forecast_Weather import check_forecast_day, forecast_day
from Agents.On_Demand_Weather import FLORIDA_BBOX, OnDemandWeatherService, RasterGrid, WeatherDataError


def sample_grid(value, collection="sample"):
    return RasterGrid(np.full((2, 2), value, dtype="float32"), from_origin(-82, 29, .25, .25),
        "EPSG:4326", "mm", "sample", "sample", ("2026-10-05T03:00:00Z",),
        ("https://example.test/issued-source",), 1, collection, "nearest")


class ForecastWeatherTests(unittest.TestCase):
    def test_utc_window_includes_today_and_seven_days_but_not_eight(self):
        now = datetime(2026, 10, 4, 23, tzinfo=timezone.utc)
        self.assertTrue(forecast_day(date(2026, 10, 4), now))
        self.assertTrue(forecast_day(date(2026, 10, 11), now))
        self.assertFalse(forecast_day(date(2026, 10, 12), now))

    def test_eighth_future_day_is_rejected(self):
        with self.assertRaises(WeatherDataError):
            check_forecast_day(datetime.now(timezone.utc).date() + timedelta(days=8))

    def test_standalone_future_routes_to_forecast_provider(self):
        day = datetime.now(timezone.utc).date() + timedelta(days=1)
        fake = SimpleNamespace(key="wind", fetch=lambda *args: (_ for _ in ()).throw(AssertionError("historical source used")))
        service = OnDemandWeatherService(providers={"wind": fake})
        with patch("Agents.Forecast_Weather.forecast_layer", return_value=sample_grid(3, "NBM forecast")) as forecast:
            grid = service._county_grid("wind", day, fetch=True)
        forecast.assert_called_once_with("wind", day, FLORIDA_BBOX)
        self.assertEqual(grid.collection, "NBM forecast")


if __name__ == "__main__":
    unittest.main()
