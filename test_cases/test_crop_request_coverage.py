import copy
import unittest
import json
from unittest.mock import patch
from Agents import Crop_Request_Coverage as coverage


class RequestCoverageTests(unittest.TestCase):
    def reconcile(self, text, outputs=None):
        spec = {"requested_outputs": outputs or [], "enforce": False}
        return coverage.reconcile(spec, [{"role": "user", "content": text}], ["North", "South"], copy.deepcopy)

    def test_compound_command_survives_empty_planner_inventory(self):
        result = self.reconcile("Compare North and South. Also queue the map date to 2025-06-12; zoom to South County.")
        self.assertEqual([o["action"] for o in result["requested_outputs"]], [
            {"tool": "set_date", "arguments": {"date": "2025-06-12"}},
            {"tool": "zoom_to_county", "arguments": {"county": "South"}}])
        self.assertFalse(result["request_coverage"]["complete_nl_verification"])
        self.assertTrue(result["enforce"])

    def test_anchors_are_exact_substrings(self):
        text = "统计各类面积。设置地图日期为2025-07-01；定位到North县。"
        for a in self.reconcile(text)["request_coverage"]["anchors"]:
            self.assertEqual(text[slice(*a["span"])], a["text"])
        self.assertEqual(len(self.reconcile(text)["requested_outputs"]), 2)

    def test_no_command_from_negation_examples_conditions_or_unknown_place(self):
        for text in ["Do not zoom to North County.", "Never set date to 2025-06-12.",
                     "If useful, zoom to North County.", 'Example: "zoom to North County".',
                     "Show data as of 2025-06-12 for North.", "不要定位到North县。",
                     "zoom to Nowhere County", "Compare North and South and zoom there."]:
            with self.subTest(text=text):
                self.assertEqual(self.reconcile(text)["requested_outputs"], [])

    def test_latest_user_turn_only(self):
        result = coverage.explicit_actions([
            {"role": "user", "content": "zoom to North County"},
            {"role": "assistant", "content": "set date to 2025-01-01"},
            {"role": "user", "content": "Count the polygons."}], ["North"])
        self.assertEqual(result["anchors"], [])

    def test_idempotent_dedup_and_preserve_planned_optional_zoom(self):
        outputs = [{"id": "z", "action": {"tool": "zoom_to_county", "arguments": {"county": "North", "zoom": 8}},
                    "requires_evidence": True, "preferred_tool": "zoom_to_county"}]
        self.assertEqual(self.reconcile("zoom to North County", outputs)["requested_outputs"], outputs)
        self.assertEqual(len(self.reconcile("set date to 2025-01-01; set date to 2025-01-01")["requested_outputs"]), 1)

    def test_conflicting_planner_action_not_silently_accepted(self):
        old = self.reconcile("zoom to South County")
        result = self.reconcile("zoom to North County", old["requested_outputs"])
        self.assertIn("explicit_action_conflict:zoom_to_county", result["query_contract_errors"])
        self.assertEqual(len(result["requested_outputs"]), 1)

    def test_invalid_calendar_date_rejected(self):
        result = self.reconcile("set date to 2025-02-30")
        self.assertEqual(result["requested_outputs"], [])
        self.assertIn("invalid_explicit_date", result["query_contract_errors"])

    def test_full_entry_freezes_and_executes_action_omitted_by_planner(self):
        from test_cases.test_crop_task_contract import TaskContractTests
        from Agents import Crop_Chat_Agent as crop
        from test_cases.test_crop_task_contract import completion
        from test_cases.test_crop_llm_translation import review_reply
        fixture = TaskContractTests(); fixture.setUp()
        messages = [{"role": "user", "content": "Return area for North. Also set date to 2025-07-01."}]
        raw=fixture.raw(); corrected=copy.deepcopy(raw)
        corrected['requested_outputs'].append({'id':'map_date','kind':'action','description':'Requested date',
            'action':{'tool':'set_date','arguments':{'date':'2025-07-01'}}})
        with fixture.runtime() as directory, patch.object(crop, "_create_model_completion", side_effect=[
                completion(json.dumps(raw)),completion(json.dumps(review_reply(messages,'revise',corrected)))]) as api:
            result = crop.run_chat(messages, {})
            self.assertEqual(result["meta"]["answer_mode"], "typed_result")
            self.assertEqual(result["actions"], [{"type": "set_date", "date": "2025-07-01"}])
            self.assertIn("30 acres", result["reply"])
            self.assertEqual(api.call_count,2)
            events = [json.loads(line) for line in next(directory.glob("*.jsonl")).read_text().splitlines()]
            contract = next(e for e in events if e["kind"] == "task_contract")["contract"]["question_spec"]
            self.assertEqual(contract["semantic_audit"]["decision"], "revise")
            self.assertEqual(sum(o["kind"]=="action" for o in contract["requested_outputs"]),1)


if __name__ == "__main__": unittest.main()
