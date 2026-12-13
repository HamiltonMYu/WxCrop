"""Acreage conservation, missingness and temporal provenance of county layers."""
import math

import pandas as pd
import unittest
from unittest.mock import patch

from Agents import County_Crop_State as module


class CountyCropStateTests(unittest.TestCase):
    def test_county_filter_applies_before_parcel_limit_for_both_source_versions(self):
        import numpy as np
        import shapely
        from shapely.geometry import Point
        from Agents import Florida_Crop_Agent as parcels
        for day in ("2024-10-09", "2025-10-01"):
            with self.subTest(day=day):
                source = module.select_source(day)
                names = [source.field_map[name] for name in parcels._PROPS]
                columns = [np.array([None, None, None], dtype=object) for _ in names]
                columns[names.index(source.field_map['COUNTY'])] = np.array(['Alpha', 'StLucie', 'Alpha'])
                geometry = np.array([shapely.to_wkb(Point(-80, 27))] * 3, dtype=object)
                with patch('pyogrio.raw.read', return_value=({'fields': names}, None, geometry, columns)), \
                     patch.object(parcels, 'get_crop_ages', return_value={}), \
                     patch.object(parcels, 'get_crop_value_fix', return_value={}):
                    result = parcels.get_crop_parcels('-81,26,-80,27', 1, day, county='St. Lucie County')
                    assert len(result['features']) == 1
                    assert result['features'][0]['properties']['COUNTY'] == 'StLucie'
                    assert parcels.get_crop_parcels('-81,26,-80,27', 1, day)['tooMany']

    def test_area_weights_are_not_parcel_count_weights_and_missing_is_not_zero(self):
        frame = pd.DataFrame([
            ("St. Lucie County", "Citrus", 90, "Citrus", "S"),
            ("StLucie", "Fallow", 5, "Fallow", "S"),
            ("StLucie", "Fallow", 5, "Fallow", "S"),
            ("StLucie", "Potatoes", float("nan"), "Potatoes", "S"),
            ("StLucie", "Potatoes", float("inf"), "Potatoes", "S"),
            ("StLucie", "Potatoes", -4, "Potatoes", "S"),
            ("Not a county", "Citrus", 1000, "Citrus", "S"),
        ], columns=module.FIELDS)
        counties, unmatched = module.summarize_counties(module.aggregate_attributes(frame),
            ["St. Lucie", "Empty"], "2024-10-09", module.get_crop_calendar())
        county, empty = counties
        assert county["parcel_count"] == 6 and county["invalid_area_count"] == 3
        assert county["mapped_area_acres"] == 100 and county["dominant_crop"] == "Citrus"
        assert county["crops"][0]["share"] == .9
        assert unmatched == 1
        assert empty["status"] == "no_data" and empty["dominant_crop"] is None
        for key in ("crops", "calendar_stages"):
            assert math.isclose(sum(row["share"] for row in county[key]), 1)


    def test_missing_region_and_calendar_are_not_silently_filled(self):
        frame = pd.DataFrame([
            ("Test", "Vegetables (Fresh Market)", 60, "Tomatoes", ""),
            ("Test", "Unknown", 40, "missing", "N"),
        ], columns=module.FIELDS)
        counties, _ = module.summarize_counties(module.aggregate_attributes(frame),
            ["Test"], "2024-10-09", module.get_crop_calendar())
        assert counties[0]["calendar_known_share"] == 0
        assert counties[0]["calendar_stages"] == [{"name": "Unknown", "area_acres": 100., "share": 1.}]


    def test_historical_map_discloses_temporal_proxy(self):
        with patch.object(module, "_source_groups", return_value=[]) as read:
            result = module.get_county_crop_state("2017-09-10")
        read.assert_called_once()
        source = result["metadata"]["source"]
        self.assertEqual(source["base_year"], 2018)
        self.assertFalse(source["strict_prior_satisfied"])
        self.assertEqual(source["temporal_imputation"], "backward_substitution")
        self.assertTrue(any("proxy" in w for w in result["metadata"]["warnings"]))


    def test_invalid_dates_rejected(self):
        for value in ["2024", "2024-13-09", "2023-02-29", "2024-1-01"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                module.get_county_crop_state(value)


    def test_map_context_keeps_county_crop_provenance(self):
        from Agents.Crop_Weather_Tools import map_context
        value = {"enabled": True, "selected_county": "Test", "metadata": {
            "stage_source": "representative_map_calendar", "observed_crop_health": False}}
        assert map_context({"county_crop_layer": value})["county_crop_layer"] == value
