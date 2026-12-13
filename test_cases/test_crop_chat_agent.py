from __future__ import annotations

import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from Agents import Crop_Chat_Agent as agent
from Florida_Agriculture.sat_age.age_schema import canonicalize_row


def setUpModule():
    # These fixtures exercise the historical AnswerPacket/schema-plan path.
    # The new default entry and protocol have separate end-to-end tests.
    directory = unittest.enterModuleContext(tempfile.TemporaryDirectory())
    unittest.enterModuleContext(patch.dict(os.environ, {
        'CROP_SCHEMA_MODE': 'legacy_plan', 'PIPELINE_COST_LEDGER_PATH': directory + '/cost.sqlite3'}))


def _parcel(alg_id, county, crop, coarse, acres, age_class=None):
    windows = {
        "not_vegetated_now": "Landsat composite 2018-2024",
        "low_vegetation_epoch_2018_2024": "Landsat composite 2018-2024",
        "orchard_removed": "recent NAIP texture series",
        "possible_orchard_removed_recent": "recent NAIP texture series",
    }
    return {
        "ALG_ID": alg_id,
        "PermitID": None,
        "COUNTY": county,
        "WMD": "SFWMD",
        "Crop": crop,
        "CROP2023": coarse,
        "ACRES2023": acres,
        "Irrig2023": "N",
        "age_class": age_class,
        "observation_window": windows.get(age_class),
        "standing_status": "no_standing_screen" if age_class in windows else "standing_screen",
        "age_min": None,
        "age_display": None,
        "age_kind": "unknown",
        "age_confidence": "medium" if age_class in windows else None,
        "age_confidence_basis": (
            "heuristic screening confidence; not calibrated classification accuracy"
            if age_class in windows else None
        ),
        "value_fix": None,
        "value_conf": None,
    }


class CitrusDeclineSummaryTests(unittest.TestCase):
    def test_summary_includes_idle_former_and_no_canopy(self):
        frame = pd.DataFrame([
            _parcel("current-standing", "Highlands", "Citrus", "Citrus", 100.0, "mature_pre1985"),
            _parcel("current-cleared", "Highlands", "Citrus", "Citrus", 20.0, "not_vegetated_now"),
            _parcel("current-removed", "Highlands", "Citrus", "Citrus", 30.0, "orchard_removed"),
            _parcel("former-small", "Highlands", "Fallow_Citrus", "Fallow", 80.0),
            _parcel("former-largest", "Highlands", "Fallow_Citrus", "Fallow", 200.0),
            _parcel("other-fallow", "Highlands", "Fallow_Other", "Fallow", 500.0),
            _parcel("other-county", "Polk", "Fallow_Citrus", "Fallow", 900.0),
        ])
        with patch.object(agent, "_DF", frame), patch.object(
            agent, "_COUNTIES", ["Highlands", "Polk"]
        ):
            result = agent.citrus_decline_summary("Highlands")

        self.assertEqual(result["current_citrus"]["acres"], 150.0)
        self.assertEqual(result["current_citrus"]["parcels"], 3)
        self.assertEqual(result["current_citrus"]["source_year"], 2023)
        self.assertEqual(result["idle_former_citrus"]["acres"], 280.0)
        self.assertEqual(result["idle_former_citrus"]["parcels"], 2)
        self.assertEqual(result["current_citrus_no_standing_canopy"]["acres"], 50.0)
        self.assertEqual(result["current_citrus_no_standing_canopy"]["parcels"], 2)
        self.assertEqual(result["combined_inactive_citrus_proxy"]["acres"], 330.0)
        self.assertEqual(result["combined_inactive_citrus_proxy"]["parcels"], 4)
        self.assertEqual(
            result["combined_inactive_citrus_proxy"]["constructed_footprint_share_pct"],
            76.7,
        )
        self.assertEqual(
            result["combined_inactive_citrus_proxy"]["metric_role"], "secondary_context"
        )
        self.assertFalse(result["combined_inactive_citrus_proxy"]["official_metric"])
        self.assertEqual(
            result["combined_inactive_citrus_proxy"]["denominator"]["acres"], 430.0
        )
        self.assertEqual(result["broader_current_plus_former_citrus_footprint"]["acres"], 430.0)
        self.assertEqual(
            result["combined_inactive_citrus_proxy"]["largest_polygon"]["ALG_ID"],
            "former-largest",
        )
        serialized = str(result)
        self.assertNotIn("not_vegetated_now", serialized)
        statuses = result["current_citrus_no_standing_canopy"]["canonical_statuses_present"]
        self.assertNotIn("orchard_removed", statuses)
        self.assertIn("low_vegetation_epoch_2018_2024", statuses)
        self.assertIn("possible_orchard_removed_recent", statuses)
        self.assertIn("Landsat composite 2018-2024",
                      result["current_citrus_no_standing_canopy"]["observation_windows"])

    def test_intent_gate_and_answer_gate(self):
        decline_question = [{
            "role": "user",
            "content": "In Highlands, how much citrus is dead or abandoned from greening?",
        }]
        planting_question = [{
            "role": "user",
            "content": "Which counties planted citrus in 2024?",
        }]

        self.assertTrue(agent._requires_citrus_decline_summary(decline_question))
        self.assertFalse(agent._requires_citrus_decline_summary(planting_question))
        self.assertTrue(agent._citrus_decline_answer_is_complete(
            "In FSAID 2023, idle former citrus (`Fallow_Citrus`) is separate from current-coded Citrus with "
            "satellite no-standing-canopy screening evidence. This mapped screening proxy cannot be attributed "
            "solely to HLB."
        ))
        self.assertFalse(agent._citrus_decline_answer_is_complete(
            "Current Citrus with no standing canopy is 50 ac."
        ))

    def test_answer_gate_enforces_window_denominator_and_canonical_label(self):
        summary = {
            "current_citrus_no_standing_canopy": {
                "observation_windows": ["Landsat composite 2018-2024"],
            },
            "combined_inactive_citrus_proxy": {
                "constructed_footprint_share_pct": 44.7,
            },
        }
        good = (
            "In FSAID 2023, idle former citrus (`Fallow_Citrus`) is separate from current-coded Citrus with "
            "satellite no-standing-canopy screening evidence from the Landsat 2018-2024 window, with canonical "
            "status `low_vegetation_epoch_2018_2024`. The 44.7% is "
            "secondary, non-official context using a constructed current-plus-former denominator: "
            "current-coded Citrus + Fallow_Citrus. This mapped screening proxy cannot be attributed solely to HLB."
        )
        self.assertTrue(agent._validate_citrus_decline_answer(good, summary)["valid"])

        bad = (
            "Idle former citrus and current Citrus are inactive now. The largest has status "
            "`not_vegetated_now`, and 44.7% is gone from HLB."
        )
        errors = agent._validate_citrus_decline_answer(bad, summary)["errors"]
        self.assertIn("missing_fsaid_2023_time_anchor", errors)
        self.assertIn("unsupported_current_time_claim", errors)
        self.assertTrue(any(error.startswith("legacy_satellite_label:") for error in errors))
        self.assertIn("constructed_percentage_missing_denominator_or_role", errors)

    def test_tool_is_exposed_and_dispatchable(self):
        names = {tool["function"]["name"] for tool in agent._TOOLS}
        with patch.object(
            agent,
            "citrus_decline_summary",
            lambda county="": {"scope": county or "Florida", "idle_former_citrus": {"acres": 1.0}},
        ):
            result = agent._dispatch("citrus_decline_summary", {"county": "Highlands"}, [])

        self.assertIn("citrus_decline_summary", names)
        self.assertIn('"idle_former_citrus"', result)

    def test_run_chat_allows_decline_tool_without_name_gate(self):
        tool_call = SimpleNamespace(
            id="decline-call",
            function=SimpleNamespace(name="citrus_decline_summary", arguments='{"county":"Highlands"}'),
        )
        responses = iter([
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(content=None, tool_calls=[tool_call]),
            )]),
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(
                    content=("In FSAID 2023, idle former citrus (`Fallow_Citrus`) is shown separately from "
                             "current-coded Citrus with satellite no-standing-canopy screening evidence. This "
                             "mapped screening proxy cannot be attributed solely to HLB."),
                    tool_calls=None,
                ),
            )]),
        ])
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            return next(responses)

        fake_client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=create)
        ))
        messages = [{
            "role": "user",
            "content": "How much citrus in Highlands is dead or abandoned from greening?",
        }]
        with patch("openai.OpenAI", return_value=fake_client), patch.object(
            agent, "_taxonomy_block", return_value="taxonomy"
        ), patch.object(
            agent, "_dispatch", return_value='{"idle_former_citrus":{"acres":37550.6}}'
        ), patch.object(
            agent, "_plan_question", return_value=agent._fallback_question_spec(messages)
        ):
            result = agent.run_chat(messages)

        self.assertEqual(
            calls[0]["tool_choice"],
            "auto",
        )
        self.assertEqual(calls[1]["tool_choice"], "auto")
        self.assertIn("Fallow_Citrus", result["reply"])

    def test_run_chat_falls_back_after_two_rejected_decline_drafts(self):
        tool_call = SimpleNamespace(
            id="decline-call",
            function=SimpleNamespace(name="citrus_decline_summary", arguments='{"county":"Highlands"}'),
        )
        bad_message = SimpleNamespace(content="About 44.7% is inactive now.", tool_calls=None)
        responses = iter([
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(content=None, tool_calls=[tool_call]),
            )]),
            SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=bad_message)]),
            SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=bad_message)]),
        ])
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            return next(responses)

        fake_client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=create)
        ))
        summary = {
            "scope": "Highlands County",
            "idle_former_citrus": {"acres": 37550.6},
            "current_citrus_no_standing_canopy": {
                "acres": 4758.7,
                "pct_of_current_citrus_acres": 8.3,
                "observation_windows": ["Landsat composite 2018-2024"],
            },
            "combined_inactive_citrus_proxy": {
                "acres": 42309.3,
                "constructed_footprint_share_pct": 44.7,
                "largest_polygon": {"ALG_ID": "ALG_168542019", "acres": 4270.8},
            },
        }
        messages = [{
            "role": "user",
            "content": "How much Highlands citrus is dead or abandoned from greening?",
        }]
        with patch("openai.OpenAI", return_value=fake_client), patch.object(
            agent, "_taxonomy_block", return_value="taxonomy"
        ), patch.object(agent, "_dispatch", return_value=json.dumps(summary)):
            with patch.object(
                agent, "_plan_question", return_value=agent._fallback_question_spec(messages)
            ):
                result = agent.run_chat(messages)

        self.assertEqual(len(calls), 3)
        self.assertEqual(result["meta"]["answer_mode"], "deterministic_decline_fallback")
        self.assertEqual(result["meta"]["rejected_model_drafts"], 2)
        self.assertIn("Landsat composite 2018-2024", result["reply"])


class QuestionSpecCompletenessTests(unittest.TestCase):
    def setUp(self):
        self.question = [{
            "role": "user",
            "content": (
                "In Polk County, how many citrus parcels matched the 2018-2024 Landsat low-vegetation "
                "screen and what was their combined acreage? Which was largest? Give its parcel ID, acreage, "
                "water management district, irrigation status, observation window, screening status, and "
                "confidence description."
            ),
        }]

    def _spec(self):
        raw = {
            "is_data_question": True,
            "answer_language": "English",
            "scope_summary": "Polk FSAID-2023 Citrus, Landsat low-vegetation subset",
            "filters": [
                {"field": "COUNTY", "op": "eq", "value": "Polk"},
                {"field": "CROP2023", "op": "eq", "value": "Citrus"},
                {"field": "age_class", "op": "eq", "value": "low_vegetation_epoch_2018_2024"},
            ],
            "requested_outputs": [
                {
                    "id": "q1_count", "description": "matching parcel count", "operation": "count",
                    "field": "ALG_ID", "required_fields": ["ALG_ID"], "entity_ref": None,
                    "group_by": [], "limit": 1, "preferred_tool": "query_parcels", "requires_evidence": True,
                },
                {
                    "id": "q1_acres", "description": "combined acreage", "operation": "sum",
                    "field": "ACRES2023", "required_fields": ["ACRES2023"], "entity_ref": None,
                    "group_by": [], "limit": 1, "preferred_tool": "query_parcels", "requires_evidence": True,
                },
                {
                    "id": "q2_largest", "description": "largest matching parcel", "operation": "argmax",
                    "field": "ACRES2023", "required_fields": ["ALG_ID", "ACRES2023"], "entity_ref": None,
                    "group_by": [], "limit": 1, "preferred_tool": "query_parcels", "requires_evidence": True,
                },
                {
                    "id": "q3_fields", "description": "evidence fields on largest parcel", "operation": "field_lookup",
                    "field": None,
                    "required_fields": [
                        "age_class", "standing_status", "observation_window",
                        "age_confidence", "age_confidence_basis", "WMD", "Irrig2023",
                    ],
                    "entity_ref": "q2_largest", "group_by": [], "limit": 1,
                    "preferred_tool": "query_parcels", "requires_evidence": True,
                },
            ],
            "context_tools": [],
            "ambiguities": [],
        }
        # This is a synthetic protocol fixture, not the currently selected live
        # inventory (whose derived age classes may be unavailable in another year).
        with patch.object(agent, "_controlled_value_catalog", return_value={
            "COUNTY": ["Polk"], "CROP2023": ["Citrus"],
            "age_class": ["low_vegetation_epoch_2018_2024"],
        }):
            spec = agent._normalize_question_spec(raw, self.question)
        self.assertFalse(spec["query_contract_errors"])
        self.assertIn({"col": "age_class", "op": "eq", "value": "low_vegetation_epoch_2018_2024"}, spec["filters"])
        return spec

    def test_natural_field_mapping_includes_distinct_status_and_confidence_fields(self):
        fields = agent._explicit_requested_fields(agent._user_text(self.question))
        for field in (
            "age_class", "standing_status", "observation_window",
            "age_confidence", "age_confidence_basis", "ALG_ID", "WMD", "Irrig2023",
        ):
            self.assertIn(field, fields)

    def test_controlled_value_filters_resolve_live_enums_and_reject_invented_values(self):
        raw = {
            "is_data_question": True,
            "answer_language": "English",
            "scope_summary": "test",
            "filters": [
                {"field": "age_class", "op": "contains", "value": "low-vegetation"},
                {"field": "observation_window", "op": "contains", "value": "2018–2024 Landsat composite"},
                {"field": "age_kind", "op": "contains", "value": "Landsat"},
            ],
            "requested_outputs": [],
            "context_tools": [],
            "ambiguities": [],
        }
        catalog = {
            "age_class": ["low_vegetation_epoch_2018_2024", "possible_orchard_removed_recent"],
            "observation_window": ["Landsat composite 2018-2024", "recent NAIP texture series"],
            "age_kind": ["not_applicable", "unknown"],
        }
        with patch.object(agent, "_controlled_value_catalog", return_value=catalog):
            spec = agent._normalize_question_spec(raw, self.question)
        self.assertIn(
            {"col": "age_class", "op": "eq", "value": "low_vegetation_epoch_2018_2024"},
            spec["filters"],
        )
        self.assertIn(
            {"col": "observation_window", "op": "eq", "value": "Landsat composite 2018-2024"},
            spec["filters"],
        )
        self.assertFalse(any(condition["col"] == "age_kind" for condition in spec["filters"]))
        self.assertTrue(any("Rejected unresolved" in item for item in spec["ambiguities"]))

    def test_crop_ranking_preserves_model_declared_fallow_exclusion(self):
        raw = {
            "is_data_question": True,
            "answer_language": "English",
            "scope_summary": "statewide crop ranking",
            "filters": [{"field":"CROP2023","op":"ne","value":"Fallow"}],
            "requested_outputs": [{
                "id": "ranking", "description": "top crop classes", "operation": "group",
                "field": "ACRES2023", "required_fields": ["CROP2023", "ACRES2023"],
                "entity_ref": None, "group_by": ["CROP2023"], "limit": 3,
                "preferred_tool": "query_parcels", "requires_evidence": True,
            }],
            "context_tools": ["top_crops"],
            "ambiguities": [],
        }
        messages = [{"role": "user", "content": "What are the top three crop classes in Florida by acreage?"}]
        with patch.object(agent,"_controlled_value_catalog",return_value={"CROP2023":["Fallow","Citrus"]}):
            spec = agent._normalize_question_spec(raw, messages)
        self.assertIn({"col": "CROP2023", "op": "ne", "value": "Fallow"}, spec["filters"])
        self.assertFalse(any(output["id"] == "explicit_record_fields" for output in spec["requested_outputs"]))

    def test_context_tools_are_exposed_suggestions_not_required_gates(self):
        raw = {
            "is_data_question": False,
            "answer_language": "English",
            "scope_summary": "Explain available county context",
            "filters": [],
            "requested_outputs": [],
            "context_tools": ["storm_assessment"],
            "ambiguities": [],
        }
        spec = agent._normalize_question_spec(raw, [{
            "role": "user", "content": "Explain the available county context."
        }])
        self.assertEqual(spec["required_tools"], [])
        self.assertEqual(spec["context_tools"], ["storm_assessment"])

    def test_question_spec_compiles_exact_aggregate_and_scoped_argmax_queries(self):
        queries = agent._compile_question_spec_queries(self._spec())
        self.assertEqual(len(queries), 2)
        aggregate = next(query for query in queries if "aggregates" in query["args"])
        largest = next(query for query in queries if "sort" in query["args"])
        self.assertEqual({item["as"] for item in aggregate["args"]["aggregates"]}, {"q1_count", "q1_acres"})
        self.assertEqual(largest["args"]["sort"], {"by": "ACRES2023", "dir": "desc"})
        for field in (
            "ALG_ID", "ACRES2023", "WMD", "Irrig2023", "age_class", "standing_status",
            "observation_window", "age_confidence", "age_confidence_basis",
        ):
            self.assertIn(field, largest["args"]["select"])
        self.assertIn("q3_fields", largest["output_ids"])

    def test_answer_packet_rejects_summary_field_substitution_and_accepts_exact_evidence(self):
        spec = self._spec()
        q3 = next(output for output in spec["requested_outputs"] if output["id"] == "q3_fields")
        ledger = []
        agent._record_evidence(ledger, "citrus_decline_summary", {"county": "Polk"}, json.dumps({
            "largest_polygon": {
                "ALG_ID": "ALG_135405",
                "satellite_status": "low_vegetation_epoch_2018_2024",
                "satellite_observation_window": "Landsat composite 2018-2024",
                "temporal_meaning": "screening evidence; not verified current status",
            }
        }), output_ids=["q3_fields"])
        bad = {
            "reply_markdown": "partial",
            "items": [{
                "request_id": output["id"], "status": "answered",
                "fields_used": output["required_fields"], "evidence_refs": ["evidence_1"],
            } for output in spec["requested_outputs"]],
        }
        errors = agent._validate_answer_packet(bad, spec, ledger)["errors"]
        self.assertIn("answered_without_evidence:q3_fields", errors)
        self.assertEqual(agent._available_evidence_refs(q3, ledger), [])

        exact_row = {
            "matched_parcels": 108,
            "rows": [{
                "ALG_ID": "ALG_135405", "ACRES2023": 116.4, "WMD": "SWFWMD", "Irrig2023": "Y",
                "age_class": "low_vegetation_epoch_2018_2024", "standing_status": "no_standing_screen",
                "observation_window": "Landsat composite 2018-2024", "age_confidence": "medium",
                "age_confidence_basis": "heuristic screening confidence; not calibrated classification accuracy",
            }],
        }
        agent._record_evidence(
            ledger, "query_parcels", {"select": list(exact_row["rows"][0])},
            json.dumps(exact_row), output_ids=["q2_largest", "q3_fields"],
        )
        good_items = []
        for output in spec["requested_outputs"]:
            refs = agent._available_evidence_refs(output, ledger)
            good_items.append({
                "request_id": output["id"],
                "status": "answered" if refs else "unavailable",
                "fields_used": output["required_fields"] if refs else [],
                "evidence_refs": refs[:1],
            })
        validation = agent._validate_answer_packet(
            {"reply_markdown": "complete", "items": good_items}, spec, ledger
        )
        # q1 aggregate evidence was intentionally not added, so unavailable is valid; q3 is exact and answered.
        self.assertTrue(validation["valid"], validation["errors"])

    def test_numeric_value_path_instruction_is_relative_to_result(self):
        instructions = agent._answer_packet_instructions(self._spec(), [])
        self.assertIn("relative to the cited packet's result object", instructions)
        self.assertIn("never /result/rows/0/ACRES2023", instructions)

    def test_verified_partial_preserves_grounded_items_and_lists_omissions(self):
        spec = self._spec()
        ledger = []
        agent._record_evidence(
            ledger,
            "query_parcels",
            {"aggregates": [{"col": "ALG_ID", "func": "count", "as": "q1_count"}]},
            json.dumps({"matched_parcels": 108, "aggregate": {"q1_count": 108}}),
            output_ids=["q1_count"],
        )
        packet = {
            "reply_markdown": "The verified matching-parcel count is 108.",
            "items": [{
                "request_id": "q1_count", "status": "answered",
                "fields_used": ["ALG_ID"], "evidence_refs": ["evidence_1"],
            }],
            "numeric_claims": [{
                "claim_id": "claim_count", "request_id": "q1_count",
                "surface": "108", "value": 108, "unit": "parcels", "metric": "q1_count",
                "evidence_ref": "evidence_1", "value_path": "/aggregate/q1_count",
            }],
        }
        self.assertFalse(agent._validate_answer_packet(packet, spec, ledger)["valid"])
        partial = agent._verified_partial_answer(packet, spec, ledger)
        self.assertIsNotNone(partial)
        self.assertEqual(partial["answered_output_ids"], ["q1_count"])
        self.assertIn("Coverage note", partial["reply"])
        self.assertIn("combined acreage", partial["reply"])

    def test_verified_partial_rejects_an_unsupported_answered_item(self):
        spec = self._spec()
        packet = {
            "reply_markdown": "The count is 108.",
            "items": [{
                "request_id": "q1_count", "status": "answered",
                "fields_used": ["ALG_ID"], "evidence_refs": ["missing-evidence"],
            }],
        }
        self.assertIsNone(agent._verified_partial_answer(packet, spec, []))

    def test_run_chat_executes_compiled_query_and_accepts_grounded_answer_packet(self):
        spec = self._spec()
        response_packet = {
            "reply_markdown": "108 parcels; largest ALG_135405; standing_status no_standing_screen; confidence medium.",
            "items": [
                {
                    "request_id": "q1_count", "status": "answered",
                    "fields_used": ["ALG_ID"], "evidence_refs": ["evidence_1"],
                },
                {
                    "request_id": "q1_acres", "status": "answered",
                    "fields_used": ["ACRES2023"], "evidence_refs": ["evidence_1"],
                },
                {
                    "request_id": "q2_largest", "status": "answered",
                    "fields_used": spec["requested_outputs"][2]["required_fields"],
                    "evidence_refs": ["evidence_2"],
                },
                {
                    "request_id": "q3_fields", "status": "answered",
                    "fields_used": spec["requested_outputs"][3]["required_fields"],
                    "evidence_refs": ["evidence_2"],
                },
            ],
            "numeric_claims": [{
                "claim_id": "claim_count", "request_id": "q1_count",
                "surface": "108", "value": 108, "unit": "parcels", "metric": "q1_count",
                "evidence_ref": "evidence_1", "value_path": "/aggregate/q1_count",
            }],
        }
        fake_response = SimpleNamespace(choices=[SimpleNamespace(
            finish_reason="stop",
            message=SimpleNamespace(content=json.dumps(response_packet), tool_calls=None),
        )])
        fake_client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **kwargs: fake_response)
        ))
        dispatched = []

        def dispatch(name, args, actions, map_state=None):
            dispatched.append((name, args))
            if "aggregates" in args:
                return json.dumps({"matched_parcels": 108, "aggregate": {"q1_count": 108, "q1_acres": 2568.955}})
            return json.dumps({"matched_parcels": 108, "rows": [{
                "ALG_ID": "ALG_135405", "ACRES2023": 116.4, "COUNTY": "Polk",
                "CROP2023": "Citrus", "WMD": "SWFWMD", "Irrig2023": "Y",
                "age_class": "low_vegetation_epoch_2018_2024", "standing_status": "no_standing_screen",
                "observation_window": "Landsat composite 2018-2024", "age_confidence": "medium",
                "age_confidence_basis": "heuristic screening confidence; not calibrated classification accuracy",
            }]})

        with patch("openai.OpenAI", return_value=fake_client), patch.object(
            agent, "_plan_question", return_value=spec
        ), patch.object(agent, "_taxonomy_block", return_value="taxonomy"), patch.object(
            agent, "_dispatch", side_effect=dispatch
        ):
            result = agent.run_chat(self.question)

        self.assertEqual([name for name, _args in dispatched], ["query_parcels", "query_parcels"])
        self.assertIn("standing_status no_standing_screen", result["reply"])
        self.assertTrue(result["meta"]["question_spec_enforced"])

    def test_run_chat_returns_best_verified_partial_after_completeness_retries(self):
        spec = self._spec()
        partial_packet = {
            "reply_markdown": "The verified matching-parcel count is 108.",
            "items": [{
                "request_id": "q1_count", "status": "answered",
                "fields_used": ["ALG_ID"], "evidence_refs": ["evidence_1"],
            }],
            "numeric_claims": [{
                "claim_id": "claim_count", "request_id": "q1_count",
                "surface": "108", "value": 108, "unit": "parcels", "metric": "q1_count",
                "evidence_ref": "evidence_1", "value_path": "/aggregate/q1_count",
            }],
        }
        fake_response = SimpleNamespace(choices=[SimpleNamespace(
            finish_reason="stop",
            message=SimpleNamespace(content=json.dumps(partial_packet), tool_calls=None),
        )])
        fake_client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **_kwargs: fake_response)
        ))

        def dispatch(_name, args, _actions, _map_state=None):
            if "aggregates" in args:
                return json.dumps({
                    "matched_parcels": 108,
                    "aggregate": {"q1_count": 108, "q1_acres": 2568.955},
                })
            return json.dumps({"matched_parcels": 108, "rows": [{
                "ALG_ID": "ALG_135405", "ACRES2023": 116.4,
                "WMD": "SWFWMD", "Irrig2023": "Y",
                "age_class": "low_vegetation_epoch_2018_2024",
                "standing_status": "no_standing_screen",
                "observation_window": "Landsat composite 2018-2024",
                "age_confidence": "medium",
                "age_confidence_basis": "heuristic screening confidence; not calibrated classification accuracy",
            }]})

        with patch("openai.OpenAI", return_value=fake_client), patch.object(
            agent, "_plan_question", return_value=spec
        ), patch.object(agent, "_taxonomy_block", return_value="taxonomy"), patch.object(
            agent, "_dispatch", side_effect=dispatch
        ), patch(
            "pipeline_cost_guard.guarded_chat_completions_create",
            side_effect=lambda client, **kwargs: client.chat.completions.create(**kwargs),
        ):
            result = agent._run_chat_active(self.question)

        self.assertEqual(result["meta"]["answer_mode"], "verified_partial")
        self.assertEqual(result["meta"]["answered_output_ids"], ["q1_count"])
        self.assertIn("Coverage note", result["reply"])
        self.assertIn("combined acreage", result["reply"])


class EntityAndEvidenceHardeningTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame([
            _parcel("c1", "Highlands", "Citrus", "Citrus", 10.0),
            _parcel("s1", "PalmBeach", "Sugarcane", "Sugarcane", 20.0),
            _parcel("a1", "MiamiDade", "Avocados", "Fruit (Non-citrus)", 3.0),
        ])

    def test_spellings_that_differ_only_in_case_or_spaces_are_one_crop(self):
        names = pd.Series(["DryBeans"] * 3 + ["Dry Beans", "Avocados", "Fallow_melons", "Fallow_Melons", None])
        self.assertEqual(agent._spelling_variants(names), {"Dry Beans": "DryBeans", "Fallow_melons": "Fallow_Melons"})
        frame = pd.DataFrame([
            _parcel("d1", "Jackson", "DryBeans", "Field Crops", 40.0), _parcel("d2", "Jackson", "DryBeans", "Field Crops", 30.0),
            _parcel("d3", "Jackson", "Dry Beans", "Field Crops", 3.0), _parcel("a1", "MiamiDade", "Avocados", "Fruit (Non-citrus)", 3.0),
        ])
        self.assertIsNone(agent._resolve_crop(frame, "DryBeans"))      # two spellings share one key: neither is found
        frame["Crop"] = frame["Crop"].replace(agent._spelling_variants(frame["Crop"]))
        for asked in ("DryBeans", "Dry Beans", "dry beans"):
            self.assertEqual(agent._resolve_crop(frame, asked), ("subclass", "DryBeans"))
        self.assertEqual(float(frame.loc[frame["Crop"] == "DryBeans", "ACRES2023"].sum()), 73.0)
        self.assertEqual(agent._resolve_crop(frame, "Avocados"), ("subclass", "Avocados"))

    def test_crop_resolution_is_exact_or_explicit_alias_only(self):
        self.assertEqual(agent._resolve_crop(self.frame, "Orange"), ("class", "Citrus"))
        self.assertEqual(agent._resolve_crop(self.frame, "Sugar Cane"), ("class", "Sugarcane"))
        self.assertEqual(agent._resolve_crop(self.frame, "Avocados"), ("subclass", "Avocados"))
        self.assertIsNone(agent._resolve_crop(self.frame, "Apples"))
        self.assertIsNone(agent._resolve_crop(self.frame, "Bananas"))

    def test_permit_id_is_agent_queryable_and_null_safe(self):
        frame = self.frame.copy()
        frame.loc[frame["ALG_ID"].eq("c1"), "PermitID"] = "SW_12345"

        self.assertIn("PermitID", agent.PARCEL_FIELD_REGISTRY)
        self.assertEqual(agent._explicit_requested_fields("show the water use permit"), ["PermitID"])
        with patch.object(agent, "_DF", frame):
            result = agent.query_parcels(
                filters=[{"col": "PermitID", "op": "notnull"}],
                select=["ALG_ID", "PermitID"],
            )

        self.assertEqual(result["matched_parcels"], 1)
        self.assertEqual(result["rows"], [{"ALG_ID": "c1", "PermitID": "SW_12345"}])

    def test_joined_dataframe_cache_reloads_when_artifact_signature_changes(self):
        old = self.frame.iloc[:1].copy()
        fresh = self.frame.copy()
        with patch.object(agent, "_DF", old), patch.object(
            agent, "_DF_SIGNATURE", ("old",)
        ), patch.object(
            agent, "_artifact_signature", return_value=("new",)
        ), patch.object(
            agent, "_build_df", return_value=fresh
        ) as build:
            result = agent._df()
            self.assertIs(result, fresh)
            self.assertEqual(agent._DF_SIGNATURE, ("new",))
            build.assert_called_once_with()

    def test_city_is_not_silently_coerced_to_county(self):
        with patch.object(agent, "_DF", self.frame), patch.object(
            agent, "_COUNTIES", ["Highlands", "PalmBeach", "MiamiDade"]
        ):
            self.assertEqual(agent._match_county("Highlands County"), "Highlands")
            self.assertEqual(agent._match_county("Miami-Dade"), "MiamiDade")
            self.assertIsNone(agent._match_county("Orlando"))
            self.assertIsNone(agent._match_county("Jacksonville"))

    def test_viewport_bbox_validation(self):
        self.assertEqual(
            agent._validated_bbox([-80.75, 26.62, -80.55, 26.78]),
            (-80.75, 26.62, -80.55, 26.78),
        )
        with self.assertRaises(ValueError):
            agent._validated_bbox([-80.0, 27.0, -81.0, 28.0])
        with self.assertRaises(ValueError):
            agent._validated_bbox([-88.0, 24.0, -80.0, 31.0])

    def test_place_registry_uses_exact_census_place(self):
        with patch.object(agent, "current_view_stats", return_value={"matched_parcels": 12}) as aggregate:
            result = agent.place_stats("Belle Glade city", "Sugarcane")
        self.assertEqual(result["place"], "Belle Glade")
        self.assertEqual(result["place_geoid"], "1205200")
        self.assertEqual(result["boundary_type"], "bbox envelope of Census legal/statistical place boundary")
        aggregate.assert_called_once()

        unknown = agent.place_stats("Belle Gardens")
        self.assertIn("error", unknown)
        self.assertNotIn("place", unknown)

    def test_epoch_composite_has_no_fake_1985_age_bound(self):
        row = canonicalize_row({
            "pid": "x", "cls": "mature_pre1985", "age_min": "41", "age_est": "",
            "age_display": ">=41 yr", "method": "mature >=41 from 1985-93 NDVI",
        })
        self.assertEqual(row["cls"], "green_epoch_1985_1993")
        self.assertIsNone(row["age_min"])
        self.assertIsNone(row["age_est"])
        self.assertEqual(row["age_kind"], "unknown")
        self.assertEqual(row["confidence"], "low")
        self.assertNotIn(">=41", row["age_display"])

    def test_modal_cdl_legacy_result_is_inconclusive(self):
        row = canonicalize_row({
            "pid": "x", "cls": "not_orchard_cdl", "age_min": 0,
            "method": "CDL polygon mode is non-woody",
        })
        self.assertEqual(row["cls"], "cdl_nonwoody_recent_inconclusive")
        self.assertEqual(row["standing_status"], "uncertain")
        self.assertIsNone(row["age_min"])


class MapHazardContextTests(unittest.TestCase):
    def setUp(self):
        self.map_state = {
            "context_version": "crop-map/v2",
            "date": "2024-10-10",
            "hazard_layers": ["hindex"],
            "selected": {
                "parcel_id": "ALG_123",
                "lat": 27.9123,
                "lon": -81.7432,
                "crop": "Citrus",
                "county": "Polk",
                "acres": "12.5",
            },
        }

    def test_hazard_intent_gate_uses_latest_user_turn(self):
        self.assertTrue(agent._requires_map_hazard_context(
            [{"role": "user", "content": "How strong was the wind at this parcel?"}],
            self.map_state,
        ))
        self.assertTrue(agent._requires_map_hazard_context(
            [{"role": "user", "content": "这个地块受灾和生产损失大概是多少？"}],
            self.map_state,
        ))
        self.assertFalse(agent._requires_map_hazard_context(
            [
                {"role": "user", "content": "How strong was Hurricane Milton?"},
                {"role": "assistant", "content": "It depends on location."},
                {"role": "user", "content": "How many citrus acres are in Polk?"},
            ],
            self.map_state,
        ))


    def test_retired_hurricane_v2_and_ufifas_tools_are_gone_and_ranking_tools_stay_conditional(self):
        retired = {"get_selected_hazard", "get_county_hazard", "rank_counties",
                   "estimate_ufifas_production_loss", "rank_ufifas_loss_rates"}
        self.assertTrue(retired.isdisjoint(agent._TOOL_DEFINITIONS))
        self.assertTrue(retired.isdisjoint(agent._QUESTION_TOOLS))

        def names(text):
            return {tool["function"]["name"] for tool in agent._tools_for_request([{"role": "user", "content": text}], self.map_state)}

        ordinary = names("How many citrus acres are in Polk?")
        self.assertTrue(agent._CONDITIONAL_TOOL_NAMES.isdisjoint(ordinary))
        self.assertIn("storm_assessment", ordinary)
        self.assertIn("get_weather", ordinary)
        self.assertEqual(agent._CONDITIONAL_TOOL_NAMES & names("Rank crops by acreage."), {"rank_crops"})
        self.assertTrue(agent._CONDITIONAL_TOOL_NAMES.isdisjoint(names("Which counties were most affected by Hurricane Milton?")))

    def test_ranking_adapter_is_selected_by_entity(self):
        def tool(text):
            return agent._required_domain_ranking_tool([{"role": "user", "content": text}])
        self.assertIsNone(tool("Rank the top counties by hurricane wind."))
        self.assertIsNone(tool("Rank counties by agricultural acreage."))
        self.assertEqual(tool("Rank crops by acreage."), "rank_crops")
        self.assertEqual(tool("Rank parcels by acreage."), "rank_parcels")
        self.assertIsNone(tool("Rank crops by loss rate."))


    def test_map_state_message_exposes_handles_but_not_bulk_map_data(self):
        message = agent._map_state_msg(self.map_state)
        self.assertIn("id=ALG_123", message)
        self.assertIn("(27.9123, -81.7432)", message)
        self.assertIn("Message-time browser snapshot", message)
        ordinary_message = agent._map_state_msg({**self.map_state, "context_version": None}, include_hazard=False)
        self.assertNotIn("Message-time browser snapshot", ordinary_message)
        self.assertIn("id=ALG_123", ordinary_message)






    def test_duplicate_tool_call_creates_fresh_observation(self):
        first_call = SimpleNamespace(
            id="taxonomy-1",
            function=SimpleNamespace(name="crop_taxonomy", arguments='{"coarse_class":"Citrus"}'),
        )
        second_call = SimpleNamespace(
            id="taxonomy-2",
            function=SimpleNamespace(name="crop_taxonomy", arguments='{"coarse_class":"Citrus"}'),
        )
        responses = iter([
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(content=None, tool_calls=[first_call]),
            )]),
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(content=None, tool_calls=[second_call]),
            )]),
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content="Done.", tool_calls=None),
            )]),
        ])
        fake_client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **_kwargs: next(responses))
        ))
        spec = {
            "required_tools": [], "requested_outputs": [], "enforce": False,
            "ambiguities": [], "answer_language": "English",
        }
        with patch("openai.OpenAI", return_value=fake_client), patch.object(
            agent, "_plan_question", return_value=spec
        ), patch.object(agent, "_taxonomy_block", return_value="taxonomy"), patch.object(
            agent, "_source_state_msg", return_value="source"
        ), patch.object(agent, "_runtime_data_meta", return_value={}), patch.object(
            agent, "_dispatch", return_value='{"coarse_class":"Citrus"}'
        ) as dispatch, patch(
            "pipeline_cost_guard.guarded_chat_completions_create",
            side_effect=lambda client, **kwargs: client.chat.completions.create(**kwargs),
        ):
            result = agent._run_chat_active(
                [{"role": "user", "content": "Explain the Citrus taxonomy."}], self.map_state,
            )

        dispatch.assert_called_once()
        self.assertEqual(result["meta"]["tool_calls_executed"], 1)
        self.assertEqual(result["meta"]["tool_calls_reused"], 1)
        self.assertEqual(result["meta"]["evidence_packets"], 2)

    def test_multi_county_reads_are_allowed_within_budget(self):
        county_calls = [
            SimpleNamespace(
                id=f"county-{index}",
                function=SimpleNamespace(
                    name="get_weather",
                    arguments=json.dumps({"layer": "wind", "date": "2024-10-10", "counties": [county]}),
                ),
            )
            for index, county in enumerate(["Polk", "Hillsborough"], 1)
        ]
        responses = iter([
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(content=None, tool_calls=county_calls),
            )]),
            SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content="Both counties read.", tool_calls=None),
            )]),
        ])
        fake_client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **_kwargs: next(responses))
        ))
        spec = {
            "required_tools": [], "requested_outputs": [], "enforce": False,
            "ambiguities": [], "answer_language": "English",
        }
        with patch("openai.OpenAI", return_value=fake_client), patch.object(
            agent, "_plan_question", return_value=spec
        ), patch.object(agent, "_taxonomy_block", return_value="taxonomy"), patch.object(
            agent, "_source_state_msg", return_value="source"
        ), patch.object(agent, "_runtime_data_meta", return_value={}), patch.object(
            agent, "_dispatch", return_value='{"unexpected":true}'
        ) as dispatch, patch(
            "pipeline_cost_guard.guarded_chat_completions_create",
            side_effect=lambda client, **kwargs: client.chat.completions.create(**kwargs),
        ):
            result = agent._run_chat_active([{
                "role": "user",
                "content": "Compare hurricane conditions in Polk and Hillsborough counties.",
            }], self.map_state)

        self.assertEqual(dispatch.call_count, 2)
        self.assertEqual(result["meta"]["tool_calls_blocked"], 0)

    def test_crop_chat_cost_environment_can_only_lower_default(self):
        with patch.dict(agent.os.environ, {"CROP_CHAT_COST_LIMIT_USD": "50"}):
            self.assertEqual(agent._crop_chat_cost_limit_usd(), 1.0)
        with patch.dict(agent.os.environ, {"CROP_CHAT_COST_LIMIT_USD": "0.25"}):
            self.assertEqual(agent._crop_chat_cost_limit_usd(), 0.25)


if __name__ == "__main__":
    unittest.main()
