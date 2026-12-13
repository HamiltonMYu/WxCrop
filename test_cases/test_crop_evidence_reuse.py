"""Runtime evidence reuse contracts, independent of historical benchmark answers."""
import copy
import json
import unittest
from unittest.mock import patch

from Agents import Crop_Chat_Agent as crop, Crop_Query_Contracts as q
from Agents import Crop_Evidence_Readiness as readiness, Crop_Evidence_Adapters as adapters
from Agents.Crop_Trace import ACTIVE, TraceRecorder
from test_cases import test_crop_task_contract as fixture
from test_cases.test_crop_query_contracts import aggregate, condition, ratio, SOURCE


class EvidenceReuseTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixture.TaskContractTests()
        self.fx.setUp()

    def packet(self, expression, frame=None, ident='raw_1'):
        return {'id': ident, 'tool': 'parcel_expression', 'args': {'expression': expression},
                'result': {'fact': q.execute(self.fx.frame if frame is None else frame,
                                            expression, SOURCE, self.fx.frame.columns)}}

    def count(self, filters=None):
        return aggregate('count', 'ALG_ID', filters=self.fx.expression['filters'] if filters is None else filters)

    def execute(self, expression, ledger, source=None):
        return crop._execute_evidence_tool('parcel_expression', {'expression': expression},
                                          ledger, [], {}, source=source or SOURCE)

    def test_reuse_has_original_provenance_and_no_physical_call(self):
        with self.fx.runtime(), patch.object(crop, '_dispatch') as dispatch:
            ledger = [self.packet(self.fx.expression)]
            _, packet, executed = self.execute(self.count(), ledger)
            self.assertFalse(executed)
            dispatch.assert_not_called()
            self.assertEqual(packet['result']['fact']['result']['rows'], [{'value': 2}])
            self.assertEqual(packet['provenance']['evidence_refs'], ['raw_1'])
            _, again, executed = self.execute(self.count(), ledger)
            self.assertEqual(again['provenance']['evidence_refs'], ['raw_1'])
            self.assertFalse(executed)

    def test_derived_packet_cannot_justify_itself_or_hide_later_conflict(self):
        with self.fx.runtime():
            ledger = [self.packet(self.fx.expression)]
            _, derived, _ = self.execute(self.count(), ledger)
            self.assertNotEqual(crop._receipt_readiness(self.count(), [derived], SOURCE)['status'], 'ready')
            changed = self.fx.frame.copy()
            changed.loc[2, 'COUNTY'] = 'North'
            ledger.append(self.packet(self.count(), changed, 'raw_2'))
            self.assertEqual(crop._receipt_readiness(self.count(), ledger, SOURCE)['status'], 'conflicting_evidence')
            self.assertEqual(crop._matching_expression_facts(self.count(), ledger, SOURCE), [])
            with patch.object(crop, '_dispatch') as dispatch:
                result, _, executed = self.execute(self.count(), ledger)
                self.assertEqual(json.loads(result)['error'], 'conflicting_evidence')
                self.assertFalse(executed)
                dispatch.assert_not_called()

    def test_wrong_source_scope_failed_and_wrong_executed_args_query_normally(self):
        for kind in ['source', 'scope', 'failed', 'args']:
            with self.subTest(kind=kind), self.fx.runtime():
                p = self.packet(self.fx.expression)
                if kind == 'source':
                    f = p['result']['fact']
                    p['result']['fact'] = q.receipt(f['expression'], f['result'], dict(SOURCE, fsaid_base_year=1999))
                if kind == 'scope': p = self.packet(aggregate(filters=[condition('COUNTY', 'South')]))
                if kind == 'failed': p['error'] = 'temporary_unavailable'
                if kind == 'args': p['args']['expression'] = aggregate(filters=[condition('COUNTY', 'South')])
                with patch.object(crop, '_dispatch', wraps=crop._dispatch) as dispatch:
                    _, out, executed = self.execute(self.count(), [p])
                    self.assertTrue(executed)
                    self.assertEqual(dispatch.call_count, 1)
                    self.assertEqual(out['result']['fact']['result']['rows'], [{'value': 2}])

    def test_source_drift_blocks_query_and_reuse(self):
        with self.fx.runtime(), patch.object(crop, '_runtime_data_meta', return_value=dict(SOURCE, fsaid_base_year=1999)), patch.object(crop, '_dispatch') as dispatch:
            out, _, executed = self.execute(self.count(), [self.packet(self.fx.expression)])
            self.assertEqual(json.loads(out)['error'], 'active_source_changed')
            self.assertFalse(executed)
            dispatch.assert_not_called()

    def test_truncated_table_can_supply_metadata_count_but_not_rollup(self):
        e = aggregate('count', 'ALG_ID', group_by=['COUNTY', 'Crop'], limit=1, include_ties=False)
        p = self.packet(e)
        with self.fx.runtime():
            _, out, executed = self.execute(self.count([]), [p])
            self.assertFalse(executed)
            self.assertEqual(out['result']['fact']['result']['rows'], [{'value': 3}])
            _, _, executed = self.execute(aggregate('count', 'ALG_ID', group_by=['COUNTY']), [p])
            self.assertTrue(executed)

    def test_unavailable_subset_derivation_does_not_invalidate_direct_execution(self):
        numerator = self.count([condition('COUNTY', 'North')])
        denominator = self.count([{'col': 'COUNTY', 'op': 'in', 'value': ['North', 'South']}])
        e = ratio(numerator, denominator)
        p = self.packet(e)
        self.assertEqual(crop._receipt_readiness(e, [p], SOURCE)['status'], 'ready')
        operands = [self.packet(numerator), self.packet(denominator, ident='raw_2')]
        self.assertNotEqual(crop._receipt_readiness(e, operands, SOURCE)['status'], 'ready')
        raw = self.fx.raw(); raw['requested_outputs'][0]['expression'] = e
        with self.fx.runtime():
            spec = self.fx.frozen(crop._normalize_question_spec(raw, self.fx.messages))
            self.assertIsNotNone(crop._typed_result_delivery(spec, [p]))

    def test_large_adjacent_counts_are_conflicts_and_partition_is_exact(self):
        e = self.count([])
        def fact(expr, value, ident):
            return {'id': ident, 'tool': 'parcel_expression', 'args': {'expression': expr},
                    'result': {'fact': q.receipt(expr, {'rows': [{'value': value}], 'unit': 'polygons',
                        'group_by': [], 'matched_rows': value, 'total_groups': 1}, SOURCE)}}
        ps = [fact(e, 2**53, 'a'), fact(e, 2**53 + 1, 'b')]
        self.assertEqual(crop._receipt_readiness(e, ps, SOURCE)['status'], 'conflicting_evidence')
        goal = self.count([{'col': 'COUNTY', 'op': 'in', 'value': ['North', 'South']}])
        ps = [fact(self.count(), 2**53 + 1, 'a'), fact(self.count([condition('COUNTY', 'South')]), 2, 'b')]
        result = crop._receipt_readiness(goal, ps, SOURCE)
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['fact']['result']['rows'][0]['value'], 2**53 + 3)

    def test_mean_preserves_binary_division_of_observed_sum(self):
        import pandas as pd
        for values in [[0.1] * 7, [0.123, 0.234, 0.567], [1e16, 1., 1.]]:
            with self.subTest(values=values):
                frame = pd.DataFrame({'ALG_ID': range(len(values)), 'ACRES2023': values})
                p = self.packet(aggregate(), frame)
                e = aggregate('mean')
                state = crop._receipt_readiness(e, [p], SOURCE)
                actual = q.execute(frame, e, SOURCE, frame.columns)
                self.assertEqual(state['status'], 'ready')
                self.assertEqual(state['fact']['result']['rows'], actual['result']['rows'])

    def test_recovery_reuses_later_evidence_even_when_tool_budget_exhausted(self):
        raw = self.fx.raw(); raw['requested_outputs'][0]['expression'] = self.count()
        with self.fx.runtime():
            spec = self.fx.frozen(crop._normalize_question_spec(raw, self.fx.messages))
            ledger = [self.packet(self.fx.expression)]
            recorder = TraceRecorder(max_calls=1); recorder.attempts = 1
            token = ACTIVE.set(recorder)
            try:
                with patch.object(crop, '_dispatch') as dispatch:
                    crop._recover_contract_queries(spec, ledger, [], {})
                    dispatch.assert_not_called()
                self.assertEqual(recorder.attempts, 1)
                self.assertIsNotNone(crop._typed_result_delivery(spec, ledger))
            finally:
                ACTIVE.reset(token)

    def test_reactive_loop_uses_same_rules(self):
        with self.fx.runtime() as directory:
            spec = self.fx.spec(mixed=True)
            response = fixture.completion(calls=[fixture.tool_call('parcel_expression', {'expression': self.count()})])
            with patch.object(crop, '_plan_question', return_value=spec), \
                 patch.object(crop, '_create_model_completion', side_effect=[response, fixture.completion('{}'), fixture.completion('{}')]), \
                 patch.object(crop, '_dispatch_impl', wraps=crop._dispatch_impl) as dispatch:
                result = crop.run_chat(self.fx.messages, {})
                self.assertEqual(dispatch.call_count, 1)
                self.assertEqual(result['meta']['all_phase_tool_attempts'], 1)
            events = [json.loads(s) for s in next(directory.glob('*.jsonl')).read_text().splitlines()]
            self.assertEqual(sum(e['kind'] == 'evidence_reuse' for e in events), 1)

    def test_promoted_adapter_controls(self):
        try:
            from research.crop_answerability.evidence_readiness import adapter_controls
        except ImportError:
            self.skipTest('research/crop_answerability pilot tree is not part of WxCrop')
        with patch.object(adapter_controls, 'v', readiness), patch.object(adapter_controls, 'a', adapters):
            results = adapter_controls.run()
        for check in results['checks']:
            with self.subTest(name=check['name']): self.assertTrue(check['passed'])


if __name__ == '__main__':
    unittest.main()
