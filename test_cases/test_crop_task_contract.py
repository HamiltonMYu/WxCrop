import copy
from contextlib import ExitStack, contextmanager
from dataclasses import FrozenInstanceError
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
from openai.types.chat import ChatCompletion

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Query_Contracts as q
from Agents.Crop_Task_Contract import FrozenTaskContract
from test_cases.test_crop_query_contracts import aggregate, condition, SOURCE


def completion(content=None, calls=None, finish=None):
    return ChatCompletion.model_validate({"id": "fake", "created": 0, "object": "chat.completion", "model": "fake",
        "choices": [{"index": 0, "finish_reason": finish or ("tool_calls" if calls else "stop"),
                     "message": {"role": "assistant", "content": content, "tool_calls": calls}}]})


def tool_call(name, args):
    return {"id": "call_local", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class TaskContractTests(unittest.TestCase):
    def setUp(self):
        self.messages = [{"role": "user", "content": "Return the requested result for North."}]
        self.frame = pd.DataFrame({"ALG_ID": ["a", "b", "c"], "COUNTY": ["North", "North", "South"],
                                   "ACRES2023": [10., 20., 60.], "Crop": ["Alpha", "Beta", "Alpha"]})
        self.expression = aggregate(filters=[condition("COUNTY", "North")])

    def raw(self):
        return {"is_data_question": True, "answer_language": "en", "scope_summary": "Synthetic task",
                "filters": [], "context_tools": [], "ambiguities": [], "requested_outputs": [
                    {"kind": "query", "scope": "complete", "id": "area", "description": "Requested area",
                     "expression": self.expression}]}

    def spec(self, mixed=False):
        with patch.object(crop, "_controlled_value_catalog", return_value={"COUNTY": ["North", "South"]}):
            spec = crop._normalize_question_spec(self.raw(), self.messages)
        if mixed:
            spec["requested_outputs"].append({"id": "explanation", "description": "Independent interpretation",
                "operation": "interpretation", "required_fields": ["age_min"], "requires_evidence": True,
                "preferred_tool": "get_calendar", "entity_ref": None, "expression": None})
        return spec

    def frozen(self, spec=None):
        return FrozenTaskContract.freeze(spec or self.spec(), self.messages, SOURCE, {})

    def fact(self, expr=None, source=None):
        return q.execute(self.frame, expr or self.expression, source or SOURCE, self.frame.columns)

    def evidence(self, fact=None):
        return {"id": "e1", "tool": "parcel_expression", "result": {"fact": fact or self.fact()},
                "covered_fields": ["ACRES2023"], "covered_output_ids": ["area"]}

    def packet(self, ref="e1", path="/fact/result/rows/0/value", metric="value"):
        return {"reply_markdown": "The requested area is 30 acres.", "items": [
            {"request_id": "area", "status": "answered", "fields_used": ["ACRES2023"], "evidence_refs": [ref]}],
            "numeric_claims": [{"claim_id": "c1", "request_id": "area", "surface": "30", "value": 30.,
                "unit": "acres", "metric": metric, "evidence_ref": ref, "value_path": path}]}

    @contextmanager
    def runtime(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {"CROP_TRACE_DIR": directory, "OPENAI_API_KEY": "test-only",
                "CROP_CHAT_LLM_BACKEND": "openai_api", "PIPELINE_COST_LEDGER_PATH": directory + "/cost.sqlite3",
                "CROP_SCHEMA_MODE": "legacy_plan",
                "CROP_CHAT_MAX_ANSWER_ROUNDS": "3"}))
            for name, value in [("_runtime_data_meta", SOURCE), ("_df", self.frame), ("_taxonomy_block", ""),
                                ("_source_state_msg", ""), ("_controlled_value_catalog", {"COUNTY": ["North", "South"]})]:
                stack.enter_context(patch.object(crop, name, return_value=value))
            yield Path(directory)

    def test_snapshot_cannot_be_changed_through_inputs_or_nested_reads(self):
        spec = self.spec(); messages = copy.deepcopy(self.messages); source = dict(SOURCE)
        contract = FrozenTaskContract.freeze(spec, messages, source, {})
        original = contract.snapshot(); digest = contract.contract_id
        spec["requested_outputs"].clear(); messages[0]["content"] = "new"; source.clear()
        contract["requested_outputs"].clear(); contract.snapshot()["source"].clear()
        self.assertEqual(contract.snapshot(), original); self.assertEqual(contract.contract_id, digest)
        with self.assertRaises(FrozenInstanceError): contract._document = "{}"
        with self.assertRaises(TypeError): contract["requested_outputs"] = []

    def test_identity_binds_task_conversation_source_and_initial_context(self):
        spec = self.spec(); original = self.frozen(spec)
        self.assertEqual(original.contract_id, self.frozen(copy.deepcopy(spec)).contract_id)
        variants = [(dict(spec, filters=[condition("COUNTY", "South")]), self.messages, SOURCE, {}),
                    (spec, [{"role": "user", "content": "Now use South."}], SOURCE, {}),
                    (spec, self.messages, dict(SOURCE, fsaid_base_year=2012), {}),
                    (spec, self.messages, SOURCE, {"date": "2012-01-01"})]
        for args in variants:
            self.assertNotEqual(original.contract_id, FrozenTaskContract.freeze(*args).contract_id)

    def test_typed_gate_uses_frozen_source_even_if_runtime_source_changes(self):
        contract = self.frozen()
        with patch.object(crop, "_runtime_data_meta", return_value=dict(SOURCE, fsaid_base_year=2012)):
            result = crop._typed_result_delivery(contract, [self.evidence()])
            self.assertEqual(result["meta"]["task_contract_id"], contract.contract_id)
            wrong = self.evidence(self.fact(source=dict(SOURCE, fsaid_base_year=2012)))
            self.assertIsNone(crop._typed_result_delivery(contract, [wrong]))

    def test_fallback_does_not_accept_same_field_with_wrong_expression_or_source(self):
        contract = self.frozen()
        variants = [aggregate(filters=[condition("COUNTY", "South")]),
                    dict(self.expression, op="mean"), dict(self.expression, group_by=["Crop"])]
        facts = [self.fact(expr) for expr in variants] + [self.fact(source=dict(SOURCE, fsaid_base_year=2012))]
        for fact in facts:
            with self.subTest(expression=fact["expression"], source=fact["source"]):
                ledger = [self.evidence(fact)]
                self.assertFalse(crop._validate_answer_packet(self.packet(), contract, ledger)["valid"])
                self.assertIsNone(crop._verified_partial_answer(self.packet(), contract, ledger))
                self.assertEqual(crop._task_progress(contract, ledger)[0]["status"], "missing_evidence")
        # Scalar queries canonicalize irrelevant ordering/limit. Test these on actual rankings.
        self.expression = dict(self.expression, group_by=["Crop"])
        contract = self.frozen()
        for expr in [dict(self.expression, order="asc"), dict(self.expression, limit=1)]:
            ledger = [self.evidence(self.fact(expr))]
            self.assertEqual(crop._available_evidence_refs(contract["requested_outputs"][0], ledger, contract), [])

    def test_correct_evidence_passes_full_and_partial_gates(self):
        contract = self.frozen(); ledger = [self.evidence()]
        self.assertTrue(crop._validate_answer_packet(self.packet(), contract, ledger)["valid"])
        partial = crop._verified_partial_answer(self.packet(), self.frozen(self.spec(mixed=True)), ledger)
        self.assertEqual(partial["omitted_output_ids"], ["explanation"])
        self.assertIn("Coverage note", partial["reply"])

    def test_extra_duplicate_and_missing_output_items_cannot_pass_full_gate(self):
        spec = self.frozen(); ledger = [self.evidence()]
        for kind in ["extra", "duplicate", "missing"]:
            packet = self.packet()
            if kind == "missing": packet["items"] = []
            else:
                extra = copy.deepcopy(packet["items"][0])
                if kind == "extra": extra["request_id"] = "unsolicited"
                packet["items"].append(extra)
            self.assertFalse(crop._validate_answer_packet(packet, spec, ledger)["valid"])
            self.assertIsNone(crop._verified_partial_answer(packet, spec, ledger))

    def test_numeric_claim_cannot_borrow_another_metric_or_unit_from_matching_packet(self):
        args = {"filters": self.expression["filters"], "aggregates": [
            {"col": "ACRES2023", "func": "sum", "as": "total"}, {"col": "ACRES2023", "func": "mean", "as": "average"}]}
        ledger = [{"id": "e1", "tool": "query_parcels", "args": args,
                   "result": {"aggregate": {"total": 30., "average": 15.}, "data_version": SOURCE}}]
        spec = self.frozen(); good = self.packet(path="/aggregate/total", metric="total")
        self.assertTrue(crop._validate_answer_packet(good, spec, ledger)["valid"])
        bad = copy.deepcopy(good); bad["reply_markdown"] = "The requested area is 15 acres."
        bad["numeric_claims"][0].update(surface="15", value=15., metric="average", value_path="/aggregate/average")
        bad_unit = copy.deepcopy(good); bad_unit["numeric_claims"][0]["unit"] = "years"
        for packet in [bad, bad_unit]:
            self.assertFalse(crop._validate_answer_packet(packet, spec, ledger)["valid"])
            self.assertIsNone(crop._verified_partial_answer(packet, spec, ledger))

    def test_conflicting_observations_change_supported_progress_back_to_missing(self):
        first = self.evidence(); altered = self.fact()
        second = self.evidence(q.receipt(self.expression, dict(altered["result"], rows=[{"value": 40.}]), SOURCE))
        second["id"] = "e2"; spec = self.frozen()
        self.assertEqual(crop._task_progress(spec, [first])[0]["status"], "supported")
        self.assertEqual(crop._task_progress(spec, [first, second])[0]["status"], "missing_evidence")
        self.assertFalse(crop._validate_answer_packet(self.packet(), spec, [first, second])["valid"])

    def test_invalid_or_truncated_planner_output_is_explicit_failure(self):
        responses = [completion("{}"), completion("not json"), completion(None),
                     completion(json.dumps(self.raw()), finish="length")]
        with self.runtime():
            for response in responses:
                with patch.object(crop, "_create_model_completion", return_value=response):
                    self.assertEqual(crop._plan_question(None, "fake", self.messages)["planning_status"], "failed")

    def test_full_entry_planner_failure_stops_before_unstructured_answer_or_queries(self):
        with self.runtime() as directory, patch.object(crop, "_create_model_completion", return_value=completion("{}")) as api, \
             patch.object(crop, "_dispatch_impl") as dispatch:
            result = crop.run_chat(self.messages, {})
            self.assertEqual(result["meta"]["answer_mode"], "task_schema_unavailable")
            self.assertEqual(api.call_count, 1); dispatch.assert_not_called()
            events = [json.loads(line) for line in next(directory.glob("*.jsonl")).read_text().splitlines()]
            contract = next(e for e in events if e["kind"] == "task_contract")
            self.assertEqual(result["meta"]["task_contract_id"], contract["task_contract_id"])

    def test_full_entry_valid_planner_still_delivers_typed_result(self):
        from test_cases.test_crop_llm_translation import review_reply
        with self.runtime(), patch.object(crop, "_create_model_completion", side_effect=[
                completion(json.dumps(self.raw())), completion(json.dumps(review_reply(self.messages)))]) as api:
            result = crop.run_chat(self.messages, {})
            self.assertEqual(result["meta"]["answer_mode"], "typed_result")
            self.assertIn("30 acres", result["reply"]); self.assertEqual(api.call_count, 2)
            self.assertEqual(result["meta"]["planning_status"], "ready")

    def test_same_memory_survives_tool_round_and_rejected_draft_without_accumulation(self):
        spec = self.spec(mixed=True); original_outputs = copy.deepcopy(spec["requested_outputs"])
        args = {"filters": self.expression["filters"], "aggregates": [{"col": "ACRES2023", "func": "sum", "as": "total"}]}
        # Initial read and the bounded host retry precede this alternative query.
        partial = self.packet("evidence_3", "/aggregate/total", "total")
        final = copy.deepcopy(partial)
        final["items"].append({"request_id": "explanation", "status": "unavailable", "fields_used": [], "evidence_refs": []})
        final["reply_markdown"] += " Independent interpretation is unavailable."
        responses = iter([completion(calls=[tool_call("query_parcels", args)]), completion(json.dumps(partial)), completion(json.dumps(final))])
        requests = []
        def respond(_client, **kwargs):
            requests.append(copy.deepcopy(kwargs["messages"]))
            spec["requested_outputs"].clear()  # Caller mutation cannot rewrite the frozen interpretation.
            return next(responses)
        original_dispatch = crop._dispatch_impl
        def dispatch(name, *args, **kwargs):
            return json.dumps({"error": "temporary_unavailable"}) if name == "parcel_expression" else original_dispatch(name, *args, **kwargs)
        with self.runtime() as directory, patch.object(crop, "_plan_question", return_value=spec), \
             patch.object(crop, "_dispatch_impl", side_effect=dispatch), patch.object(crop, "_create_model_completion", side_effect=respond):
            result = crop.run_chat(self.messages, {})
            self.assertEqual(result["reply"], final["reply_markdown"])
            blocks = []
            for request in requests:
                memory = [m["content"] for m in request if isinstance(m, dict) and m.get("role") == "system"
                          and m.get("content", "").startswith("## Machine-checkable answer contract")]
                self.assertEqual(len(memory), 1); blocks.append(memory[0])
                parsed = json.loads(memory[0].split("\nQuestionSpec:\n")[1].split("\nHost-computed progress:\n")[0])
                self.assertEqual(parsed["requested_outputs"], original_outputs)
                self.assertIn(result["meta"]["task_contract_id"], memory[0])
            progress = [json.loads(b.split("\nHost-computed progress:\n")[1].split("\nEvidence ledger:\n")[0]) for b in blocks]
            self.assertEqual([p[0]["status"] for p in progress], ["missing_evidence", "supported", "supported"])
            self.assertTrue(all(p[1]["status"] == "missing_evidence" for p in progress))
            events = [json.loads(line) for line in next(directory.glob("*.jsonl")).read_text().splitlines()]
            contracts = [e for e in events if e["kind"] == "task_contract"]
            self.assertEqual(len(contracts), 1)
            self.assertEqual(contracts[0]["contract"]["question_spec"]["requested_outputs"], original_outputs)
            states = [e for e in events if e["kind"] in {"task_progress", "delivery_gate"}]
            self.assertTrue(all(e["task_contract_id"] == contracts[0]["task_contract_id"] for e in states))
            self.assertTrue(any(e.get("status") == "rejected" for e in states))

    def test_saved_partial_is_rechecked_after_later_conflicting_evidence(self):
        spec = self.spec(mixed=True); first = self.fact()
        # A second observation through another tool can still conflict. An exact
        # duplicate typed request now reuses evidence and cannot inject a new read.
        args = {"filters": self.expression["filters"], "aggregates": [
            {"col": "ACRES2023", "func": "sum", "as": "area"},
            {"col": "ACRES2023", "func": "count_nonnull", "as": "n"}]}
        conflict = {"aggregate": {"area": 40., "n": 2}, "matched_parcels": 2, "data_version": SOURCE}
        packet = self.packet("evidence_1")
        responses = [completion(json.dumps(packet)), completion(calls=[tool_call("query_parcels", args)]),
                     completion(json.dumps({"reply_markdown": "Unavailable.", "items": [], "numeric_claims": []}))]
        with self.runtime(), patch.object(crop, "_plan_question", return_value=spec), \
             patch.object(crop, "_dispatch_impl", side_effect=[json.dumps({"fact": first}), json.dumps(conflict)]), \
             patch.object(crop, "_create_model_completion", side_effect=responses):
            result = crop.run_chat(self.messages, {})
            self.assertEqual(result["meta"]["answer_mode"], "coverage_fallback")


if __name__ == "__main__":
    unittest.main()
