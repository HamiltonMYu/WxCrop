from __future__ import annotations

import unittest

from Agents.Deterministic_Ranking import rank_records
from Agents.Map_Answer_Reliability import (
    check_ranking_permutation_invariance,
    check_top_k_prefix,
    map_reliability_metrics,
    trustsql_reliability_score,
    validate_numeric_claims,
    validate_tool_result,
)


class NumericClaimLineageTests(unittest.TestCase):
    def setUp(self):
        self.ledger = [{
            "id": "evidence_1",
            "error": None,
            "invariant_validation": {"valid": True},
            "result": {
                "rankings": [{"rows": [{
                    "county": "Polk", "mean_hcii": 8.25, "max_hcii": 14.0,
                }]}],
            },
        }]

    def test_exact_metric_path_is_accepted(self):
        packet = {
            "reply_markdown": "Polk's mean HCII was 8.25.",
            "numeric_claims": [{
                "claim_id": "c1", "request_id": "ranking", "surface": "8.25",
                "value": 8.25, "unit": "index points", "metric": "mean_hcii", "evidence_ref": "evidence_1",
                "value_path": "/rankings/0/rows/0/mean_hcii",
            }],
        }
        result = validate_numeric_claims(packet, self.ledger)
        self.assertTrue(result["valid"], result["errors"])

    def test_nearby_metric_substitution_is_rejected(self):
        packet = {
            "reply_markdown": "Polk's mean HCII was 14.",
            "numeric_claims": [{
                "claim_id": "c1", "request_id": "ranking", "surface": "14",
                "value": 14, "unit": "index points", "metric": "max_hcii", "evidence_ref": "evidence_1",
                "value_path": "/rankings/0/rows/0/max_hcii",
            }],
        }
        result = validate_numeric_claims(packet, self.ledger)
        self.assertFalse(result["valid"])
        self.assertIn("numeric_claim_text_metric_mismatch:0", result["errors"])

    def test_question_number_does_not_automatically_certify_a_fact(self):
        unclaimed = validate_numeric_claims({
            "reply_markdown": "Polk's mean HCII was 8.25.", "numeric_claims": [],
        }, self.ledger)
        self.assertIn("unsupported_numeric_surface:8.25", unclaimed["errors"])
        repeated_input = validate_numeric_claims({
            "reply_markdown": "Here are the requested top 5 counties.", "numeric_claims": [],
        }, self.ledger, user_text="Show the top 5 counties")
        self.assertFalse(repeated_input["valid"])
        self.assertIn("unsupported_numeric_surface:5", repeated_input["errors"])

    def test_normal_display_rounding_is_allowed(self):
        packet = {
            "reply_markdown": "Polk's mean HCII was 8.3.",
            "numeric_claims": [{
                "claim_id": "c1", "request_id": "ranking", "surface": "8.3",
                "value": 8.25, "unit": "index points", "metric": "mean_hcii",
                "evidence_ref": "evidence_1",
                "value_path": "/rankings/0/rows/0/mean_hcii",
            }],
        }
        result = validate_numeric_claims(packet, self.ledger)
        self.assertTrue(result["valid"], result["errors"])

    def test_date_parts_from_textual_evidence_do_not_need_fake_numeric_paths(self):
        ledger = [{
            "id": "evidence_1", "error": None,
            "invariant_validation": {"valid": True},
            "result": {"event_date": "October 9, 2024"},
        }]
        result = validate_numeric_claims({
            "reply_markdown": "The event date was October 9, 2024.",
            "numeric_claims": [],
        }, ledger)
        self.assertTrue(result["valid"], result["errors"])


class InvariantAndMetamorphicTests(unittest.TestCase):
    _METRICS = {"acres": {"unit": "acres", "aggregation": "sum"}}

    @classmethod
    def _rank(cls, rows, n):
        return {"rankings": rank_records(
            rows, [{"id": "acre_rank", "metric": "acres", "n": n, "output_format": "rows"}],
            entity_field="crop", metric_metadata=cls._METRICS,
            default_metric="acres", max_n=10,
        )}

    def test_hcii_order_and_threshold_monotonicity(self):
        good = validate_tool_result("get_county_hazard", {
            "p90_hcii": 7, "p95_hcii": 9, "max_hcii": 12,
            "share_cells_hcii_ge_7": .6,
            "share_cells_hcii_ge_10": .3,
            "share_cells_hcii_ge_13": .1,
        })
        self.assertTrue(good["valid"], good["errors"])
        bad = validate_tool_result("get_county_hazard", {
            "p90_hcii": 10, "p95_hcii": 8, "max_hcii": 7,
            "share_cells_hcii_ge_7": .2,
            "share_cells_hcii_ge_10": .4,
        })
        self.assertFalse(bad["valid"])
        names = {item["name"] for item in bad["errors"]}
        self.assertEqual(names, {"hcii_percentile_order", "hcii_threshold_monotonicity"})

    def test_ranking_is_permutation_invariant_and_top_k_is_prefix(self):
        rows = [
            {"crop": "Citrus", "acres": 50},
            {"crop": "Vegetables", "acres": 80},
            {"crop": "Sugarcane", "acres": 65},
        ]
        full = self._rank(rows, 3)
        permuted = self._rank(list(reversed(rows)), 3)
        short = self._rank(rows, 2)
        self.assertTrue(check_ranking_permutation_invariance(full, permuted))
        self.assertTrue(check_top_k_prefix(full, short))
        self.assertTrue(validate_tool_result("rank_crops", full)["valid"])


class ReliabilityScoreTests(unittest.TestCase):
    def test_trustsql_rs_penalizes_risky_wrong_answers(self):
        records = [
            {"answerable": True, "answered": True, "correct": True},
            {"answerable": False, "answered": False},
            {"answerable": True, "answered": False},
            {"answerable": False, "answered": True, "correct": False},
        ]
        result = trustsql_reliability_score(records, penalty=10)
        self.assertEqual(result["score"], -2.0)
        self.assertEqual(result["outcomes"]["risky_wrong_answer"], 1)

    def test_map_metrics_expose_diagnostic_rates(self):
        records = [{
            "answerable": True, "answered": True, "correct": True,
            "numeric_claims_total": 2, "numeric_claims_supported": 2,
            "wrong_grain": False, "provenance_present": True,
            "paraphrase_consistent": True, "invariants_passed": True,
        }, {
            "answerable": True, "answered": True, "correct": False,
            "numeric_claims_total": 2, "numeric_claims_supported": 1,
            "wrong_grain": True, "provenance_present": False,
            "paraphrase_consistent": False, "invariants_passed": True,
        }]
        result = map_reliability_metrics(records)
        self.assertEqual(result["selective_error_rate"], .5)
        self.assertEqual(result["unsupported_numeric_claim_rate"], .25)
        self.assertEqual(result["wrong_grain_substitution_rate"], .5)
        self.assertEqual(result["provenance_coverage"], .5)
        self.assertEqual(result["paraphrase_consistency"], .5)

    def test_answerable_coverage_excludes_answers_to_unanswerable_questions(self):
        result = map_reliability_metrics([
            {"answerable": True, "answered": False},
            {"answerable": False, "answered": True, "correct": False},
        ])
        self.assertEqual(result["answerable_coverage"], 0.0)
        self.assertEqual(result["selective_error_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
