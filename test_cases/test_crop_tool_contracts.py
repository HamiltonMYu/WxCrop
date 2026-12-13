import copy
import json
import unittest
from unittest.mock import patch

from jsonschema import validate, ValidationError
from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Query_Contracts as q
from Agents import Crop_Tool_Contracts as tools
from test_cases import test_crop_task_contract as fixtures
from test_cases.test_crop_query_contracts import aggregate, condition, ratio, SOURCE


class ToolContractTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.TaskContractTests()
        self.fx.setUp()

    def raw(self, name="zoom_to_county", args=None, pure=False):
        raw = self.fx.raw()
        if pure:
            raw["requested_outputs"] = []
            raw["is_data_question"] = False
        raw["requested_outputs"].append({"kind": "action", "id": "ui", "description": "Requested UI effect",
            "action": {"tool": name, "arguments": args or {"county": "North", "zoom": None}}})
        return raw

    def normalize(self, raw=None):
        return crop._normalize_question_spec(raw or self.raw(), self.fx.messages)

    def receipt(self, action=None):
        action = action or {"tool": "zoom_to_county", "arguments": {"county": "North"}}
        effect = {"type": "zoom", "lat": 29., "lon": -81., "zoom": 9}
        return {"id": "e2", "tool": action["tool"], "args": action["arguments"],
                "result": {"status": "queued", "action_receipt": tools.issue_receipt(action, effect)}}

    def test_planner_registry_and_disjoint_action_shape(self):
        schema = crop._QUESTION_SPEC_RESPONSE_FORMAT["json_schema"]["schema"]
        with self.fx.runtime():
            validate(self.raw(), schema)
            spec = self.normalize()
        self.assertEqual(spec["requested_outputs"][1]["action"]["arguments"], {"county": "North"})
        self.assertEqual(crop._QUESTION_TOOLS, set(crop._TOOL_DEFINITIONS) | {"none"})
        for change in [{"expression": self.fx.expression}, {"action": {"tool": "query_parcels", "arguments": {}}}]:
            raw = self.raw(); raw["requested_outputs"][1].update(change)
            with self.assertRaises(ValidationError): validate(raw, schema)

    def test_host_composes_query_and_queued_action_without_answer_inference(self):
        with self.fx.runtime(), patch("Agents.Florida_Counties.find_county", return_value=("North", (29., -81., 9))):
            spec = self.normalize()
            with patch.object(crop, "_plan_question", return_value=spec), patch.object(crop, "_create_model_completion", side_effect=AssertionError("unexpected inference")):
                result = crop.run_chat(self.fx.messages, {})
        self.assertEqual(result["meta"]["answer_mode"], "typed_result")
        self.assertIn("30 acres", result["reply"])
        self.assertRegex(result["reply"], r"The map (?:date is being set|is being zoomed) to ")
        self.assertEqual(len(result["actions"]), 1)
        self.assertEqual(len(result["meta"]["action_deliveries"]), 1)

    def test_pure_date_action_and_calendar_validation(self):
        with self.fx.runtime():
            spec = self.normalize(self.raw("set_date", {"date": "2011-02-03"}, pure=True))
            self.assertTrue(spec["enforce"])
            with patch.object(crop, "_plan_question", return_value=spec), patch.object(crop, "_create_model_completion", side_effect=AssertionError("unexpected inference")):
                result = crop.run_chat(self.fx.messages, {})
            self.assertEqual(result["actions"], [{"type": "set_date", "date": "2011-02-03"}])
            for date in ["2011-02-30", "tomorrow"]:
                actions = []
                answer = json.loads(crop._dispatch_impl("set_date", {"date": date}, actions))
                self.assertEqual(answer["error"], "invalid_arguments"); self.assertFalse(actions)

    def test_wrong_and_mutated_receipts_are_not_evidence(self):
        with self.fx.runtime():
            spec = self.normalize(); output = spec["requested_outputs"][1]
            good = self.receipt()
            self.assertEqual(crop._available_evidence_refs(output, [good], spec), ["e2"])
            bad = []
            for key, value in [("status", "applied"), ("receipt_id", "wrong")]:
                packet = copy.deepcopy(good); packet["result"]["action_receipt"][key] = value; bad.append(packet)
            packet = copy.deepcopy(good); packet["args"] = {"county": "South"}; bad.append(packet)
            packet = copy.deepcopy(good); packet["result"]["action_receipt"]["queued_effect"]["zoom"] = 10; bad.append(packet)
            packet = copy.deepcopy(good); del packet["result"]["action_receipt"]; bad.append(packet)
            packet = copy.deepcopy(good); packet["tool"] = "query_parcels"; bad.append(packet)
            for packet in bad:
                self.assertEqual(crop._available_evidence_refs(output, [packet], spec), [])
                self.assertIsNone(crop._typed_result_delivery(spec, [self.fx.evidence(), packet]))

    def test_wrong_date_receipt_rejected_even_with_recomputed_digest(self):
        action = {"tool": "set_date", "arguments": {"date": "2011-02-03"}}
        packet = {"tool": "set_date", "args": action["arguments"], "result": {"status": "queued",
            "action_receipt": tools.issue_receipt(action, {"type": "set_date", "date": "2011-02-04"})}}
        self.assertFalse(tools.matches(action, packet, crop._TOOL_DEFINITIONS, lambda x: x))

    def test_repeated_actions_reuse_receipt_and_unplanned_actions_fail(self):
        with self.fx.runtime():
            spec = self.normalize()
            answer = crop._planned_action_result("zoom_to_county", {"county": "North"}, spec, [self.receipt()])
            self.assertEqual(json.loads(answer)["status"], "queued")
            for name, args in [("zoom_to_county", {"county": "South"}), ("set_date", {"date": "2011-02-03"})]:
                self.assertEqual(json.loads(crop._planned_action_result(name, args, spec, []))["error"], "action_outside_task_contract")

    def test_ambiguous_plan_and_failed_action_cannot_pass_delivery(self):
        with self.fx.runtime():
            spec = self.normalize()
            self.assertIsNone(crop._typed_result_delivery(spec, [self.fx.evidence()]))
            spec["ambiguities"] = ["unresolved"]
            self.assertIsNone(crop._typed_result_delivery(spec, [self.fx.evidence(), self.receipt()]))
            with patch.object(crop, "_plan_question", return_value=spec), patch.object(crop, "_create_model_completion", return_value=fixtures.completion("{}")):
                result = crop.run_chat(self.fx.messages, {})
            self.assertFalse(result["actions"])

    def test_duplicate_planned_actions_enqueue_once(self):
        with self.fx.runtime(), patch("Agents.Florida_Counties.find_county", return_value=("North", (29., -81., 9))):
            raw = self.raw(); raw["requested_outputs"].append(copy.deepcopy(raw["requested_outputs"][1]))
            spec = self.normalize(raw)
            with patch.object(crop, "_plan_question", return_value=spec):
                result = crop.run_chat(self.fx.messages, {})
        self.assertEqual(len(result["actions"]), 1)
        self.assertEqual(len(result["meta"]["action_deliveries"]), 2)

    def test_invalid_tool_arguments_fail_before_data_read(self):
        bad = [{"expression": self.fx.expression}, {"limit": "10"},
               {"filters": [{"col": "COUNTY", "op": "eq", "value": "North", "extra": 1}]},
               {"aggregates": [{"col": "ACRES2023", "func": "sum", "typo": "x"}]}]
        with patch.object(crop, "query_parcels", side_effect=AssertionError("unexpected read")):
            for args in bad:
                self.assertEqual(json.loads(crop._dispatch_impl("query_parcels", args, []))["error"], "invalid_arguments")
        with patch.object(crop, "query_parcels", return_value={"rows": []}) as read, patch.object(crop, "_runtime_data_meta", return_value=SOURCE):
            self.assertNotIn("error", json.loads(crop._dispatch_impl("query_parcels", {}, [])))
            read.assert_called_once()

    def test_action_null_unknown_keys_and_unresolved_target_fail(self):
        with self.fx.runtime():
            for args in [{"county": "North", "unknown": None}, {"county": "Unknown"}, {"county": None}]:
                spec = self.normalize(self.raw(args=args))
                self.assertTrue(spec["query_contract_errors"])

    def test_host_recovery_uses_facts_without_answer_inference(self):
        original = crop._dispatch_impl
        count = 0
        def fail_once(name, args, actions, state=None):
            nonlocal count
            if name == "parcel_expression":
                count += 1
                if count == 1: return json.dumps({"error": "temporary_unavailable"})
            return original(name, args, actions, state)
        with self.fx.runtime(), patch("Agents.Florida_Counties.find_county", return_value=("North", (29., -81., 9))):
            spec = self.normalize()
            retry = fixtures.completion(calls=[fixtures.tool_call("parcel_expression", {"expression": self.fx.expression})])
            with patch.object(crop, "_plan_question", return_value=spec), patch.object(crop, "_dispatch_impl", side_effect=fail_once), patch.object(crop, "_create_model_completion", return_value=retry) as model:
                result = crop.run_chat(self.fx.messages, {})
            self.assertEqual(model.call_count, 0)
        self.assertEqual(result["meta"]["answer_mode"], "typed_result")
        self.assertIn("30 acres", result["reply"])
        self.assertEqual(len(result["actions"]), 1)

    def test_null_scalar_names_its_metric_and_ratio_reason_is_specific(self):
        expr = aggregate("mean", filters=[condition("ALG_ID", "absent")])
        fact = self.fx.fact(expr)
        rendered = q.render(fact)
        self.assertIn("Mean of mapped acreage: **undefined**", rendered)
        self.assertNotIn("denominator", rendered)
        empty = aggregate(filters=[condition("ALG_ID", "absent")])
        self.assertIn("denominator is zero", q.render(self.fx.fact(ratio(n=empty, d=empty))))


if __name__ == "__main__":
    unittest.main()
