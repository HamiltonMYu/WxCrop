from __future__ import annotations

import unittest

from Agents.FSAID_Source_Registry import (
    activate_source,
    infer_question_timeline,
    reset_source,
    select_for_question,
    select_source,
)


class FSAIDSourceSelectionTests(unittest.TestCase):
    def test_strict_prior_year_boundary(self):
        self.assertEqual(select_source("2024-01-01").source_id, "fsaid12")
        self.assertEqual(select_source("2024-12-31").source_id, "fsaid12")
        self.assertEqual(select_source("2025-01-01").source_id, "fsaid13")
        self.assertEqual(select_source("2026-08-13").source_id, "fsaid13")

    def test_before_available_coverage_is_explicit_fallback(self):
        for year in (2004, 2010, 2017):
            source = select_source(f"{year}-08-01")
            self.assertEqual(source.source_id, "fsaid7")
            self.assertFalse(source.strict_prior_satisfied)
            self.assertEqual(source.metadata()["temporal_imputation"], "backward_substitution")
            self.assertEqual(source.metadata()["base_year_age"], year - 2018)

    def test_historical_boundaries_and_gap_age(self):
        for year in (2019, 2020, 2021, 2022):
            source = select_source(f"{year}-01-01")
            self.assertEqual(source.source_id, "fsaid7")
            self.assertEqual(source.metadata()["base_year_age"], year - 2018)
        self.assertEqual(select_source("2023-01-01").source_id, "fsaid11")
        self.assertEqual(select_source("2018-12-31").source_id, "fsaid7")
        self.assertEqual(select_for_question([{"role":"user", "content":"Use FSAID VII"}]).source_id, "fsaid7")
        self.assertEqual(select_for_question([{"role":"user", "content":"Use FSAID11"}]).source_id, "fsaid11")
        with self.assertRaises(ValueError):
            select_for_question([{"role":"user", "content":"Use FSAID10"}])

    def test_latest_user_turn_controls_timeline(self):
        messages = [
            {"role": "user", "content": "What happened in 2024?"},
            {"role": "assistant", "content": "..."},
            {"role": "user", "content": "Now show 2025 crop acreage."},
        ]
        target, reason = infer_question_timeline(messages, {"date": "2026-01-01"})
        self.assertEqual(target.isoformat(), "2025-07-01")
        self.assertEqual(reason, "latest_user_explicit_year")
        self.assertEqual(select_for_question(messages).source_id, "fsaid13")

    def test_milton_resolves_to_pre_event_fsaid12(self):
        selected = select_for_question([
            {"role": "user", "content": "Estimate Hurricane Milton crop exposure."}
        ])
        self.assertEqual(selected.target_date, "2024-10-09")
        self.assertEqual(selected.source_id, "fsaid12")

    def test_explicit_version_overrides_timeline(self):
        selected = select_for_question([
            {"role": "user", "content": "Compare the official FSAID13 2024 baseline."}
        ])
        self.assertEqual(selected.source_id, "fsaid13")
        self.assertEqual(selected.selection_reason, "explicit_source_version_request")

    def test_common_fasid_transposition_is_accepted(self):
        selected = select_for_question([
            {"role": "user", "content": "请明确使用 FASID13 回答 2024 年问题"}
        ])
        self.assertEqual(selected.source_id, "fsaid13")
        self.assertEqual(selected.selection_reason, "explicit_source_version_request")

    def test_selected_artifacts_have_query_compatible_grain(self):
        from Agents import Crop_Chat_Agent as chat

        expected = {
            "fsaid12": (171135, 2023, 71466),
            "fsaid13": (165667, 2024, 75164),
        }
        for source_id, (rows, year, permit_rows) in expected.items():
            token = activate_source(select_source(explicit_version=source_id))
            try:
                frame = chat._build_df()
            finally:
                reset_source(token)
            self.assertEqual(len(frame), rows)
            self.assertTrue(frame["ALG_ID"].is_unique)
            self.assertEqual(frame["FSAID_BASE_YEAR"].unique().tolist(), [year])
            self.assertEqual(int(frame["PermitID"].notna().sum()), permit_rows)


if __name__ == "__main__":
    unittest.main()
