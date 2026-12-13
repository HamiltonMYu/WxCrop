from __future__ import annotations

import csv
import unittest
from pathlib import Path

from Agents.Crop_Value_Agent import (
    build_financial_result,
    enrich_parcel_value_at_risk,
    load_economic_value_registry,
)


class CropValueAgentTests(unittest.TestCase):
    @staticmethod
    def _all_mapping_keys(value):
        if isinstance(value, dict):
            for key, child in value.items():
                yield str(key)
                yield from CropValueAgentTests._all_mapping_keys(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                yield from CropValueAgentTests._all_mapping_keys(child)

    def test_registry_is_unique_and_numeric_ranges_are_ordered(self):
        registry = load_economic_value_registry()
        self.assertGreaterEqual(len(registry["rows"]), 40)
        self.assertEqual(len(registry["crop_index"]), len({
            row["lookup_key"] for row in registry["rows"] if row["lookup_level"] == "crop"
        }))
        for row in registry["rows"]:
            low = row["asset_value_low_usd_per_acre"]
            central = row["asset_value_central_usd_per_acre"]
            high = row["asset_value_high_usd_per_acre"]
            if low is not None:
                self.assertLessEqual(low, central)
                self.assertLessEqual(central, high)

    def test_annual_value_uses_acres_and_cal_key(self):
        parcel = enrich_parcel_value_at_risk({
            "parcel_id": "annual",
            "crop": "Strawberry",
            "cal_key": "Strawberries",
            "lifecycle": "annual",
            "ACRES2023": 10,
        })
        self.assertAlmostEqual(parcel["seasonal_value_at_risk_usd"], 328808.0)
        self.assertEqual(parcel["asset_value_at_risk_usd"], 0)
        self.assertEqual(parcel["valuation"]["lookup_level"], "cal_key")

    def test_specific_crop_overrides_coarse_group_and_v_fix_places_asset_age(self):
        parcel = enrich_parcel_value_at_risk({
            "parcel_id": "avocado",
            "crop": "Avocados",
            "cal_key": "OtherFruitTree",
            "lifecycle": "perennial",
            "area_acres": 2,
            "v_fix": 0.56,
        })
        self.assertEqual(parcel["valuation"]["lookup_key"], "Avocados")
        self.assertEqual(parcel["valuation"]["asset_value_method"], "v_fix_age_interpolation")
        self.assertAlmostEqual(parcel["seasonal_value_at_risk_usd"], 6336.0)
        self.assertAlmostEqual(parcel["asset_value_at_risk_usd"], 12800.0)

    def test_no_standing_canopy_has_zero_tree_asset_value(self):
        parcel = enrich_parcel_value_at_risk({
            "parcel_id": "cleared-citrus",
            "crop": "Citrus",
            "cal_key": "Citrus",
            "lifecycle": "perennial",
            "ACRES2023": 10,
            "v_fix": 0.0,
            "age_standing": "no_standing_screen",
        })
        self.assertEqual(parcel["seasonal_value_at_risk_usd"], 8835.4)
        self.assertEqual(parcel["asset_value_at_risk_usd"], 0.0)
        self.assertEqual(
            parcel["valuation"]["asset_value_method"],
            "no_standing_biological_asset",
        )

    def test_explicit_user_value_has_priority(self):
        parcel = enrich_parcel_value_at_risk({
            "parcel_id": "manual",
            "crop": "Citrus",
            "cal_key": "Citrus",
            "ACRES2023": 100,
            "seasonal_value_at_risk_usd": 2000,
            "asset_value_at_risk_usd": 3000,
        })
        self.assertEqual(parcel["value_at_risk_usd"], 5000)
        self.assertEqual(parcel["valuation"]["status"], "user_provided")

    def test_missing_pongamia_stays_damage_only(self):
        parcel = enrich_parcel_value_at_risk({
            "parcel_id": "pongamia",
            "crop": "Pongamia",
            "cal_key": "OtherFruitTree",
            "ACRES2023": 3,
        })
        self.assertNotIn("value_at_risk_usd", parcel)
        self.assertEqual(parcel["lifecycle"], "perennial")
        self.assertEqual(parcel["valuation"]["status"], "missing")

    def test_active_crop_taxonomy_has_automatic_coverage_except_documented_gap(self):
        data = Path(__file__).resolve().parent.parent / "Florida_Agriculture" / "crop_lifecycle.csv"
        uncovered = set()
        active_acres = 0.0
        covered_acres = 0.0
        with data.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row["lifecycle"] == "none":
                    continue
                acres = float(row["acres"])
                active_acres += acres
                parcel = enrich_parcel_value_at_risk({
                    "crop": row["Crop"],
                    "cal_key": row["cal_key"],
                    "lifecycle": row["lifecycle"],
                    "acres": acres,
                })
                if parcel.get("value_at_risk_usd") is None:
                    uncovered.add(row["Crop"])
                else:
                    covered_acres += acres
        self.assertEqual(uncovered, {"Pongamia", "Persimmon", "Caimito", "Macadamia"})
        self.assertGreater(covered_acres / active_acres, 0.999)

    def test_financial_result_is_dollar_first_but_retains_fractions(self):
        parcel = {
            "seasonal_value_at_risk_usd": 800,
            "asset_value_at_risk_usd": 200,
            "value_at_risk_usd": 1000,
            "valuation": {"status": "grounded"},
        }
        damage = {
            "seasonal_damage": {"lower": 0.05, "central": 0.1, "upper": 0.15},
            "asset_damage": {"lower": 0.1, "central": 0.2, "upper": 0.25},
        }
        result = build_financial_result(parcel, damage, case_status="accepted")
        self.assertEqual(result["metric"], "estimated_crop_loss_usd")
        self.assertEqual(result["estimated_loss_usd"]["central"], 120)
        self.assertEqual(result["damage_fractions"]["effective"]["central"], 0.12)

    def test_default_financial_result_has_no_insurance_value_basis(self):
        parcel = {
            "seasonal_value_at_risk_usd": 800,
            "asset_value_at_risk_usd": 200,
            "value_at_risk_usd": 1000,
            "valuation": {"status": "grounded"},
        }
        damage = {
            "seasonal_damage": {"lower": 0.05, "central": 0.1, "upper": 0.15},
            "asset_damage": {"lower": 0.1, "central": 0.2, "upper": 0.25},
        }
        result = build_financial_result(parcel, damage, case_status="accepted")
        forbidden = ("rma", "insurance", "liability", "coverage")
        leaking_keys = [
            key for key in self._all_mapping_keys(result)
            if any(token in key.casefold() for token in forbidden)
        ]
        self.assertEqual(leaking_keys, [])

    def test_unaccepted_result_never_exposes_dollar_values(self):
        parcel = {
            "seasonal_value_at_risk_usd": 800,
            "asset_value_at_risk_usd": 200,
            "value_at_risk_usd": 1000,
        }
        damage = {
            "seasonal_damage": {"lower": 0.1, "central": 0.2, "upper": 0.3},
            "asset_damage": {"lower": 0.1, "central": 0.2, "upper": 0.3},
        }
        for status in ("revision_requested", "abstained"):
            result = build_financial_result(parcel, damage, case_status=status)
            self.assertFalse(result["accepted"])
            self.assertEqual(
                result["estimated_loss_usd"],
                {"lower": None, "central": None, "upper": None},
            )

    def test_accepted_biological_result_can_report_valuation_unavailable(self):
        result = build_financial_result(
            {"parcel_id": "missing-value", "lifecycle": "perennial"},
            {
                "seasonal_damage": {"lower": 0.1, "central": 0.2, "upper": 0.3},
                "asset_damage": {"lower": 0.1, "central": 0.2, "upper": 0.3},
            },
            case_status="accepted",
        )
        self.assertTrue(result["accepted"])
        self.assertFalse(result["monetary_available"])
        self.assertEqual(result["status"], "valuation_unavailable")


if __name__ == "__main__":
    unittest.main()
