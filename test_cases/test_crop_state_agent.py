"""Crop state from the map calendar (Agents/Crop_State_Agent.enrich_parcel_crop_state)."""
from __future__ import annotations

import unittest

from Agents.Crop_State_Agent import enrich_parcel_crop_state


def _parcel():
    return {
        "parcel_id": "ALG_CASE_TEST",
        "crop": "Citrus",
        "crop_group": "Citrus",
        "cal_key": "Citrus",
        "lifecycle": "perennial",
        "growth_stage": "fruit development",
        "value_at_risk_usd": 100000,
        "standing_asset_fraction": 0.6,
        "seasonal_progress": 0.5,
        "bbox": [-82.6, 27.8, -82.5, 27.9],
    }


class CropStateTests(unittest.TestCase):
    def test_map_calendar_derives_citrus_maturity_for_event_date(self):
        parcel = _parcel()
        parcel.pop("growth_stage")
        parcel.pop("seasonal_progress")
        derived = enrich_parcel_crop_state(
            parcel, event={"date": "2024-10-09"},
        )
        self.assertEqual(derived["growth_stage"], "Fruit maturation; timing varies by cultivar")
        self.assertEqual(derived["fruit_maturity"], "Fruit maturation; timing varies by cultivar")
        self.assertIsNone(derived.get("seasonal_progress"))   # perennial crops carry no numeric progress
        self.assertEqual(derived["growth_stage_source"], "representative_map_calendar")


if __name__ == "__main__":
    unittest.main()
