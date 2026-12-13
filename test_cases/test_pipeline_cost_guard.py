from __future__ import annotations

import os
import multiprocessing
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pipeline_cost_guard as guard


def _response(input_tokens: int, output_tokens: int, cached_tokens: int = 0):
    return SimpleNamespace(
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            input_tokens_details=SimpleNamespace(cached_tokens=cached_tokens),
        ),
        output=[],
    )


def _charge_shared_query_in_child(ledger: str, query_id: str, result_queue) -> None:
    os.environ["PIPELINE_COST_LEDGER_PATH"] = ledger
    os.environ["PIPELINE_COST_REGIONAL_UPLIFT"] = "1.0"
    with guard.query_cost_scope(query_id, label="child-test"):
        guard.guarded_openai_call(
            lambda **_kwargs: _response(1_000, 20_000),
            endpoint="responses",
            model="unknown-expensive-model",
            input="small",
            max_output_tokens=20_000,
        )
    result_queue.put(guard.budget_snapshot(query_id))


class PipelineCostGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.ledger = Path(self.temp_dir.name) / "cost-ledger.sqlite3"
        self.env = mock.patch.dict(
            os.environ,
            {
                "PIPELINE_COST_LEDGER_PATH": str(self.ledger),
                "PIPELINE_COST_REGIONAL_UPLIFT": "1.0",
            },
        )
        self.env.start()
        guard.reset_ledger_for_tests(self.ledger)

    def tearDown(self) -> None:
        self.env.stop()
        self.temp_dir.cleanup()

    def test_gpt56_short_and_long_context_pricing(self) -> None:
        short = guard.calculate_cost_usd(
            model="gpt-5.6-sol", input_tokens=100_000, output_tokens=10_000
        )
        long = guard.calculate_cost_usd(
            model="gpt-5.6-sol", input_tokens=300_000, output_tokens=10_000
        )
        self.assertAlmostEqual(short, 0.60)
        self.assertAlmostEqual(long, 2.70)

    def test_one_query_shares_limit_across_repeated_calls(self) -> None:
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            return _response(input_tokens=1_000, output_tokens=20_000)

        with guard.query_cost_scope("query-shared-limit", label="test"):
            for _ in range(2):
                guard.guarded_openai_call(
                    create,
                    endpoint="responses",
                    model="unknown-expensive-model",
                    input="small",
                    max_output_tokens=20_000,
                )
            with self.assertRaises(guard.PipelineCostLimitExceeded) as caught:
                guard.guarded_openai_call(
                    create,
                    endpoint="responses",
                    model="unknown-expensive-model",
                    input="small",
                    max_output_tokens=20_000,
                )

        self.assertEqual(len(calls), 2)
        self.assertEqual(caught.exception.query_id, "query-shared-limit")
        snapshot = guard.budget_snapshot("query-shared-limit")
        self.assertEqual(snapshot["status"], "tripped")
        self.assertLessEqual(snapshot["spent_usd"], 10.0)
        self.assertEqual(snapshot["reserved_usd"], 0)

    def test_agent_scope_can_only_lower_query_cost_limit(self) -> None:
        with guard.query_cost_scope("query-lower-limit", label="test"):
            with guard.query_cost_limit_scope(0.50) as effective:
                guard.guarded_openai_call(
                    lambda **_kwargs: _response(100, 20),
                    endpoint="responses",
                    model="gpt-5.4",
                    input="small",
                    max_output_tokens=100,
                )
        snapshot = guard.budget_snapshot("query-lower-limit")
        self.assertEqual(effective, 0.50)
        self.assertEqual(snapshot["limit_usd"], 0.50)

        with guard.query_cost_scope("query-cannot-raise", label="test"):
            with guard.query_cost_limit_scope(50.0) as capped:
                guard.guarded_openai_call(
                    lambda **_kwargs: _response(100, 20),
                    endpoint="responses",
                    model="gpt-5.4",
                    input="small",
                    max_output_tokens=100,
                )
        self.assertEqual(capped, guard.DEFAULT_QUERY_LIMIT_USD)
        self.assertEqual(
            guard.budget_snapshot("query-cannot-raise")["limit_usd"],
            guard.DEFAULT_QUERY_LIMIT_USD,
        )

    def test_one_query_ledger_is_shared_across_processes(self) -> None:
        with guard.query_cost_scope("query-cross-process", label="parent-test"):
            guard.guarded_openai_call(
                lambda **_kwargs: _response(1_000, 20_000),
                endpoint="responses",
                model="unknown-expensive-model",
                input="small",
                max_output_tokens=20_000,
            )

            context = multiprocessing.get_context("spawn")
            result_queue = context.Queue()
            process = context.Process(
                target=_charge_shared_query_in_child,
                args=(str(self.ledger), "query-cross-process", result_queue),
            )
            process.start()
            process.join(10)
            self.assertEqual(process.exitcode, 0)
            child_snapshot = result_queue.get(timeout=2)
            self.assertGreater(child_snapshot["spent_usd"], 7.0)

            with self.assertRaises(guard.PipelineCostLimitExceeded):
                guard.guarded_openai_call(
                    lambda **_kwargs: _response(1_000, 20_000),
                    endpoint="responses",
                    model="unknown-expensive-model",
                    input="small",
                    max_output_tokens=20_000,
                )

    def test_reservation_is_replaced_with_actual_usage(self) -> None:
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            return _response(10_000, 2_000, cached_tokens=4_000)

        with guard.query_cost_scope("query-actual", label="test"):
            result = guard.guarded_openai_call(
                create,
                endpoint="responses",
                model="gpt-5.6-sol",
                input="tiny",
            )
        self.assertEqual(result.usage.output_tokens, 2_000)
        self.assertEqual(calls[0]["max_output_tokens"], guard.DEFAULT_MAX_OUTPUT_TOKENS)
        snapshot = guard.budget_snapshot("query-actual")
        expected = ((6_000 * 4.0) + (4_000 * 0.4) + (2_000 * 20.0)) / 1_000_000
        self.assertAlmostEqual(snapshot["spent_usd"], expected)
        self.assertEqual(snapshot["reserved_usd"], 0)

    def test_failed_request_keeps_conservative_reservation_charged(self) -> None:
        def fail(**_kwargs):
            raise RuntimeError("transport failed after submission")

        with guard.query_cost_scope("query-failed", label="test"):
            with self.assertRaises(RuntimeError):
                guard.guarded_openai_call(
                    fail,
                    endpoint="responses",
                    model="gpt-5.6-sol",
                    input="payload",
                    max_output_tokens=10_000,
                )
        snapshot = guard.budget_snapshot("query-failed")
        self.assertGreater(snapshot["spent_usd"], 0)
        self.assertEqual(snapshot["reserved_usd"], 0)

    def test_web_search_request_is_guarded(self) -> None:
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            return _response(input_tokens=5_000, output_tokens=1_000)

        with guard.query_cost_scope("query-web", label="test"):
            guard.guarded_openai_call(
                create,
                endpoint="responses",
                model="gpt-5.6-sol",
                input="find evidence",
                tools=[{"type": "web_search"}],
                max_tool_calls=10,
                max_output_tokens=3_500,
            )
        self.assertEqual(len(calls), 1)
        snapshot = guard.budget_snapshot("query-web")
        self.assertGreater(snapshot["spent_usd"], 0)
        self.assertLess(snapshot["spent_usd"], 10)

    def test_web_search_gets_a_real_tool_call_ceiling(self) -> None:
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            return _response(input_tokens=5_000, output_tokens=1_000)

        with guard.query_cost_scope("query-web-default", label="test"):
            guard.guarded_openai_call(
                create,
                endpoint="responses",
                model="gpt-5.6-sol",
                input="find evidence",
                tools=[{"type": "web_search"}],
                max_output_tokens=3_500,
            )
        self.assertEqual(calls[0]["max_tool_calls"], 10)


if __name__ == "__main__":
    unittest.main()
