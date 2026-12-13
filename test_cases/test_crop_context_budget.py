import copy
import json
import unittest
from Agents.Crop_Context_Budget import compact_request, byte_size, ContextBudgetExceeded, DEFAULT_REQUEST_LIMIT_BYTES


class ContextBudgetTests(unittest.TestCase):
    def test_discovery_schema_present_once_and_tool_pairs_preserved(self):
        tool = {"type": "function", "function": {"name": "x", "description": "schema " * 3000, "parameters": {"type": "object"}}}
        receipt = {"tools": [tool], "scope": "public_catalogue"}
        messages = [{"role": "user", "content": "Keep all conditions."},
            {"role": "system", "content": "contract\nEvidence ledger:\n" + json.dumps([{"id": "e1", "result": receipt}])},
            {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "discover_tools", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "c1", "content": json.dumps(receipt)}]
        request = {"messages": messages, "tools": [tool]}; original = copy.deepcopy(request)
        packed = compact_request(request)
        self.assertEqual(request, original)
        self.assertEqual(packed["tools"], [tool])
        self.assertEqual(packed["messages"][0], messages[0])
        self.assertEqual(packed["messages"][2], messages[2])
        self.assertEqual(packed["messages"][3]["tool_call_id"], "c1")
        self.assertLess(byte_size(packed), byte_size(request) / 2)

    def test_repeated_observations_have_explicit_reference_no_value_loss(self):
        fact = {"rows": [{"value": i, "county": "North"} for i in range(100)], "source": "official"}
        ledger = [{"id": "e1", "result": fact}, {"id": "e2", "result": fact}]
        packed = compact_request({"messages": [{"role": "system", "content": "contract\nEvidence ledger:\n" + json.dumps(ledger)}]})
        result = json.loads(packed["messages"][0]["content"].split("\nEvidence ledger:\n")[1])
        self.assertEqual(result[0]["result"], fact)
        self.assertEqual(result[1]["result"]["context_reference"], "evidence:e1/result")

    def test_unexposed_or_changed_schemas_cannot_be_removed(self):
        tool = {"function": {"name": "unknown", "parameters": {}}}
        message = {"role": "tool", "tool_call_id": "c", "content": json.dumps({"tools": [tool]})}
        self.assertEqual(json.loads(compact_request({"messages": [message]})["messages"][0]["content"]), {"tools": [tool]})

    def test_unique_overflow_fails_locally_without_truncating_user(self):
        request = {"messages": [{"role": "user", "content": "distinct" * 40000}]}
        with self.assertRaises(ContextBudgetExceeded): compact_request(request)
        self.assertEqual(len(request["messages"][0]["content"]), 320000)

    def test_unique_request_above_old_limit_remains_complete(self):
        request = {"messages": [{"role": "user", "content": "distinct" * 15000}]}
        packed = compact_request(request)
        self.assertEqual(packed, request)
        self.assertGreater(byte_size(packed), 90000)
        self.assertLess(byte_size(packed), DEFAULT_REQUEST_LIMIT_BYTES)


if __name__ == "__main__": unittest.main()
