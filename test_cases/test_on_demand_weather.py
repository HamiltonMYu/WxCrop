from __future__ import annotations

import base64
import io
import os
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from rasterio.transform import from_bounds

from Agents.On_Demand_Weather import (
    FLORIDA_BBOX,
    AorcPrecipProvider,
    HrrrWindProvider,
    OnDemandWeatherService,
    RasterGrid,
    WeatherDataError,
    _coord_slice,
    render_overlay,
)


class _FakeProvider:
    def __init__(self, key: str) -> None:
        self.key = key
        self.calls = []

    def catalog_entry(self):
        return {"key": self.key, "source": f"fake-{self.key}", "lazy": True}

    def fetch(self, selected_date, bbox):
        self.calls.append((selected_date, bbox))
        return RasterGrid(
            values=np.ones((2, 2), dtype=np.float32),
            transform=from_bounds(*bbox, 2, 2),
            crs="EPSG:4326",
            units="unit",
            variable=self.key,
            aggregation="test",
            source_times=(selected_date.isoformat(),),
            source_urls=(f"https://example.test/{self.key}",),
        )


def _fake_renderer(grid, layer, bbox):
    return {"layer": layer, "bounds": [[bbox[1], bbox[0]], [bbox[3], bbox[2]]], "metadata": {}}


class OnDemandWeatherServiceTests(unittest.TestCase):
    def setUp(self):
        self.providers = {key: _FakeProvider(key) for key in ("wind", "precip", "hindex")}
        self.environment = patch.dict(os.environ, {
            "WEATHER_MEMORY_CACHE_ITEMS": "9",
            "WEATHER_MEMORY_CACHE_TTL_SECONDS": "900",
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.service = OnDemandWeatherService(self.providers, renderer=_fake_renderer)

    def test_catalog_does_not_open_any_source(self):
        catalog = self.service.catalog()
        self.assertEqual([item["key"] for item in catalog["layers"]], ["wind", "precip", "hindex"])
        self.assertTrue(all(provider.calls == [] for provider in self.providers.values()))

    def test_only_requested_layer_is_fetched_and_repeat_is_memory_cached(self):
        first = self.service.overlay("precip", "2024-10-09")
        second = self.service.overlay("precip", "2024-10-09")
        self.assertEqual(first, second)
        self.assertEqual(len(self.providers["precip"].calls), 1)
        self.assertEqual(self.providers["wind"].calls, [])
        self.assertEqual(self.providers["hindex"].calls, [])

    def test_request_validation_precedes_source_access(self):
        with self.assertRaisesRegex(WeatherDataError, "YYYY-MM-DD"):
            self.service.overlay("wind", "10/09/2024")
        with self.assertRaisesRegex(WeatherDataError, "Florida"):
            self.service.overlay("wind", "2024-10-09", (-100, 20, -70, 35))
        self.assertEqual(self.providers["wind"].calls, [])


class SourceContractTests(unittest.TestCase):
    def test_aorc_chunked_sum_matches_complete_hour_contract(self):
        import xarray as xr

        for hours in (7, 25):
            values = np.ones((hours, 2, 3), dtype=np.float32)
            values[:, 0, 1] = np.arange(hours, dtype=np.float32)
            values[3, 1, 2] = np.nan
            part = xr.DataArray(values, dims=("time", "latitude", "longitude"))
            expected = part.sum(dim="time", skipna=True, min_count=hours).values.astype(np.float32)
            actual = AorcPrecipProvider._complete_time_sum(part, hours_per_chunk=6)
            np.testing.assert_allclose(actual, expected, rtol=0, atol=0, equal_nan=True)

    def test_aorc_chunked_sum_never_loads_full_time_window(self):
        class LimitedPart:
            sizes = {"time": 25, "latitude": 1, "longitude": 1}

            def isel(self, *, time):
                assert time.stop - time.start <= 6
                return type("Block", (), {"values": np.ones((min(time.stop, 25) - time.start, 1, 1))})()

        actual = AorcPrecipProvider._complete_time_sum(LimitedPart(), hours_per_chunk=6)
        np.testing.assert_array_equal(actual, np.array([[25]], dtype=np.float32))

    def test_coordinate_slice_pads_edges_and_accepts_subcell_requests(self):
        coordinates = np.array([0.0, 1.0, 2.0, 3.0])
        self.assertEqual(_coord_slice(coordinates, 1.0, 2.0, padding=1), slice(0, 4))
        self.assertEqual(_coord_slice(coordinates, 1.4, 1.6, padding=1), slice(0, 3))
        with self.assertRaisesRegex(WeatherDataError, "does not intersect"):
            _coord_slice(coordinates, 4.0, 5.0, padding=1)

    def test_aorc_missing_year_has_user_facing_error_without_storage_detail(self):
        provider = AorcPrecipProvider()
        with patch("s3fs.S3FileSystem", return_value=object()), \
             patch("s3fs.S3Map", return_value=object()), \
             patch("xarray.open_zarr", side_effect=KeyError(".zmetadata")):
            with self.assertRaises(WeatherDataError) as raised:
                provider._year_store(2026)
        message = str(raised.exception)
        self.assertIn("no readable public rainfall archive for 2026", message)
        self.assertIn("earlier weather date", message)
        self.assertNotIn("zmetadata", message)

    def test_hrrr_inventory_selects_only_surface_gust_message(self):
        inventory = "\n".join([
            "8:2570348:d=2024100900:REFD:263 K level:anl:",
            "9:2718255:d=2024100900:GUST:surface:anl:",
            "10:3843853:d=2024100900:UGRD:250 mb:anl:",
        ])
        self.assertEqual(HrrrWindProvider._range_for_gust(inventory), (2718255, 3843852))

    def test_renderer_returns_png_data_url_without_creating_a_file(self):
        grid = RasterGrid(
            values=np.array([[0, 10], [30, 50]], dtype=np.float32),
            transform=from_bounds(*FLORIDA_BBOX, 2, 2),
            crs="EPSG:4326",
            units="m s-1",
            variable="GUST",
            aggregation="daily maximum",
            source_times=("2024-10-09T00:00:00Z",),
            source_urls=("https://example.test/grib",),
        )
        with patch.dict(os.environ, {"WEATHER_OVERLAY_WIDTH": "256"}):
            result = render_overlay(grid, "wind", FLORIDA_BBOX)
        prefix, encoded = result["image_url"].split(",", 1)
        self.assertEqual(prefix, "data:image/png;base64")
        image = Image.open(io.BytesIO(base64.b64decode(encoded)))
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(result["metadata"]["persistence"], "memory only; no raw or rendered files written")
        self.assertEqual(result["metadata"]["data_status"], "complete")
        self.assertEqual(result["metadata"]["spatial_coverage_fraction"], 1.0)

    def test_renderer_returns_matching_legend_for_every_weather_layer(self):
        expected = {
            "wind": ("m s-1", 5, 0, 27.5, 7),
            "precip": ("mm", 0.5, 0, 291, 7),
            "hindex": ("H", 0.05, 0, 16, 7),
        }
        for layer, (units, threshold, first, last, count) in expected.items():
            with self.subTest(layer=layer):
                grid = RasterGrid(
                    values=np.array([[first, last], [threshold, last]], dtype=np.float32),
                    transform=from_bounds(*FLORIDA_BBOX, 2, 2), crs="EPSG:4326",
                    units=units, variable=layer, aggregation="test",
                    source_times=("2024-10-09T00:00:00Z",),
                    source_urls=("https://example.test",),
                )
                with patch.dict(os.environ, {"WEATHER_OVERLAY_WIDTH": "256"}):
                    legend = render_overlay(grid, layer, FLORIDA_BBOX)["metadata"]["legend"]
                self.assertEqual(legend["units"], units)
                self.assertEqual(legend["transparent_below"], threshold)
                self.assertEqual((legend["stops"][0], legend["stops"][-1]), (first, last))
                self.assertEqual(len(legend["stops"]), count)
                self.assertEqual(len(legend["colors"]), count)
                self.assertTrue(all(color.startswith("#") and len(color) == 7 for color in legend["colors"]))
                self.assertEqual(legend["nodata_style"], "gray hatch")

    def test_renderer_hatches_nodata_and_reports_spatial_coverage(self):
        grid = RasterGrid(
            values=np.array([[1, np.nan], [2, np.nan]], dtype=np.float32),
            transform=from_bounds(*FLORIDA_BBOX, 2, 2),
            crs="EPSG:4326",
            units="mm",
            variable="APCP_surface",
            aggregation="test",
            source_times=("2024-10-09T00:00:00Z",),
            source_urls=("https://example.test/aorc",),
            expected_source_samples=2,
            resampling="nearest",
        )
        with patch.dict(os.environ, {"WEATHER_OVERLAY_WIDTH": "256"}):
            result = render_overlay(grid, "precip", FLORIDA_BBOX)
        metadata = result["metadata"]
        self.assertEqual(metadata["data_status"], "partial")
        self.assertAlmostEqual(metadata["temporal_coverage_fraction"], 0.5)
        self.assertGreater(metadata["spatial_missing_fraction"], 0.45)
        image = Image.open(io.BytesIO(base64.b64decode(result["image_url"].split(",", 1)[1])))
        pixels = np.asarray(image)
        self.assertTrue(np.any((pixels[..., 0] == 100) & (pixels[..., 3] == 105)))

    def test_renderer_rejects_a_wholly_missing_area(self):
        grid = RasterGrid(
            values=np.full((2, 2), np.nan, dtype=np.float32),
            transform=from_bounds(*FLORIDA_BBOX, 2, 2),
            crs="EPSG:4326", units="mm", variable="x", aggregation="test",
            source_times=("2024-10-09T00:00:00Z",), source_urls=("https://example.test",),
        )
        with self.assertRaisesRegex(WeatherDataError, "no valid pixels"):
            render_overlay(grid, "precip", FLORIDA_BBOX)

    def test_browser_entrypoints_have_no_default_remote_layer(self):
        root = Path(__file__).resolve().parents[1]
        hurricane_path = root / "web" / "hurricane.js"   # NASA-Graph-Agent tab; absent in the standalone WxCrop page
        hurricane = hurricane_path.read_text() if hurricane_path.exists() else None
        crop = (root / "web" / "crop.js").read_text()
        html = (root / "web" / "index.html").read_text()
        if hurricane is not None:
            self.assertIn("const _visible = new Set();", hurricane)
            self.assertIn('input.value = "2024-10-09"', hurricane)
        self.assertIn("let _hazardVisible = new Set()", crop)
        self.assertIn('_hazardVisible.delete(key)', crop)
        # Crop pan/zoom reuse is verified by browser request counts; it no longer
        # schedules viewport-specific weather downloads.
        self.assertIn('data-weather-legend=', crop)
        if hurricane is not None:
            self.assertIn('data-weather-legend=', hurricane)
            self.assertIn('L.control({position: "bottomleft"})', hurricane)
            self.assertIn('_map.on("moveend", scheduleViewportRefresh)', hurricane)
        self.assertNotIn('crop-hazard-date', crop)
        self.assertNotIn('_map.on("moveend", loadParcels)', crop)
        self.assertNotIn('Date.now() - 14 * 86400000', crop + (hurricane or ""))
        self.assertNotIn('value="composite"', html)
        self.assertNotIn("showHazardLayer(\"composite\")", crop)


if __name__ == "__main__":
    unittest.main()
