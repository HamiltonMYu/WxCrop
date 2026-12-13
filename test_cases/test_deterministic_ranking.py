from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import pandas as pd

from Agents import Crop_Chat_Agent as crop_agent
from Agents.Deterministic_Ranking import rank_records


class DeterministicRankingCoreTests(unittest.TestCase):
    def test_filters_partitions_and_compact_ties_are_domain_neutral(self):
        rows = [
            {"item": "A", "group": "north", "score": 5},
            {"item": "B", "group": "north", "score": 5},
            {"item": "C", "group": "south", "score": 4},
            {"item": "D", "group": "south", "score": 2},
        ]
        result = rank_records(
            rows, [{
                "metric": "score", "n": 1, "include_ties": True,
                "partition_by": "group",
                "filters": [{"field": "score", "op": "ge", "value": "4"}],
            }],
            entity_field="item",
            metric_metadata={"score": {"unit": "points", "aggregation": "value"}},
            filter_fields={"group"}, default_metric="score", max_n=10,
        )[0]

        self.assertEqual(result["output_format"], "tie_groups")
        self.assertEqual(result["returned_entities"], 3)
        self.assertEqual(result["tie_groups"][0]["entities"], ["A", "B"])
        self.assertEqual(result["tie_groups"][1]["entities"], ["C"])


class CropAndParcelRankingAdapterTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame([
            {"ALG_ID": "c1", "COUNTY": "Polk", "Crop": "Oranges", "CROP2023": "Citrus", "ACRES2023": 10.0, "Irrig2023": "Y", "age_min": 8, "value_fix": 100},
            {"ALG_ID": "c2", "COUNTY": "Polk", "Crop": "Grapefruit", "CROP2023": "Citrus", "ACRES2023": 5.0, "Irrig2023": "N", "age_min": 12, "value_fix": 90},
            {"ALG_ID": "v1", "COUNTY": "Polk", "Crop": "Tomatoes", "CROP2023": "Vegetables", "ACRES2023": 20.0, "Irrig2023": "N", "age_min": None, "value_fix": 50},
            {"ALG_ID": "f1", "COUNTY": "Polk", "Crop": "Fallow_Citrus", "CROP2023": "Fallow", "ACRES2023": 100.0, "Irrig2023": "N", "age_min": None, "value_fix": None},
        ])

    def test_crop_adapter_aggregates_one_grain_and_excludes_fallow(self):
        with patch.object(crop_agent, "_df", return_value=self.frame), patch.object(
            crop_agent, "_runtime_data_meta", return_value={"fsaid_dataset": "test"},
        ):
            result = crop_agent.rank_crops(
                "Polk", "coarse_class", [{
                    "metric": "acres", "n": 2, "output_format": "rows",
                    "select": ["parcel_count"],
                }],
            )

        rows = result["rankings"][0]["rows"]
        self.assertEqual([row["crop"] for row in rows], ["Vegetables", "Citrus"])
        self.assertEqual(rows[1]["parcel_count"], 2)
        self.assertFalse(result["fallow_included"])
        self.assertEqual(result["acreage_share_denominator_acres"], 35.0)

    def test_parcel_adapter_keeps_parcel_grain_and_bounds_results(self):
        with patch.object(crop_agent, "_df", return_value=self.frame), patch.object(
            crop_agent, "_runtime_data_meta", return_value={"fsaid_dataset": "test"},
        ):
            result = crop_agent.rank_parcels(
                "Polk", "Citrus", None, [{
                    "metric": "acres", "n": 2, "output_format": "rows",
                    "select": ["crop", "county"],
                }],
            )

        rows = result["rankings"][0]["rows"]
        self.assertEqual([row["parcel_id"] for row in rows], ["c1", "c2"])
        self.assertEqual(result["crop_filter"]["granularity"], "class")
        self.assertIn("FSAID polygon", result["caveat"])

    def test_ranking_intent_exposes_only_one_domain_adapter(self):
        tools = crop_agent._tools_for_request([{
            "role": "user", "content": "Rank the largest citrus parcels in Polk County."
        }], {})
        conditional = {
            item["function"]["name"] for item in tools
            if item["function"]["name"] in crop_agent._CONDITIONAL_TOOL_NAMES
        }
        self.assertEqual(conditional, {"rank_parcels"})


if __name__ == "__main__":
    unittest.main()
