import unittest
from datetime import date
from types import SimpleNamespace

import numpy as np

from Agents.Hazard_Layers import HurdatFirstWindProvider
from Agents.On_Demand_Weather import FLORIDA_BBOX


class FakeBase:
    def __init__(self):
        self.calls = []
    def catalog_entry(self):
        return {"key": "wind", "label": "base", "source": "base"}
    def fetch(self, d, bbox):
        self.calls.append(d)
        return SimpleNamespace(collection="HRRR analysis", extra_metadata=None)


class HurdatFirstWindTests(unittest.TestCase):
    def setUp(self):
        self.base = FakeBase(); self.p = HurdatFirstWindProvider(self.base)

    def test_storm_day_uses_hurdat_sustained_field(self):
        g = self.p.fetch(date(2022, 9, 28), FLORIDA_BBOX)
        self.assertTrue(g.collection.startswith("HURDAT2"))
        self.assertIn("Ian", g.collection)
        self.assertEqual(g.extra_metadata["wind_basis"], "sustained")
        self.assertGreater(float(np.nanmax(g.values)), 50)       # Ian near landfall
        self.assertEqual(self.base.calls, [])

    def test_quiet_day_falls_back_to_model_gust(self):
        g = self.p.fetch(date(2022, 9, 15), FLORIDA_BBOX)
        self.assertEqual(g.collection, "HRRR analysis")
        self.assertEqual(self.base.calls, [date(2022, 9, 15)])

    def test_before_2004_never_uses_hurdat(self):
        self.p.fetch(date(2003, 9, 18), FLORIDA_BBOX)             # Isabel year: radii not available, keep ERA5
        self.assertEqual(self.base.calls, [date(2003, 9, 18)])

    def test_catalog_names_both_sources(self):
        e = self.p.catalog_entry()
        self.assertIn("HURDAT2", e["source"]); self.assertIn("HRRR", e["source"])


if __name__ == "__main__":
    unittest.main()
