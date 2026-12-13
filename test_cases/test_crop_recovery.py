import copy
import json
import unittest
from unittest.mock import patch

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Query_Contracts as q
from Agents.Crop_Trace import ACTIVE, TraceRecorder
from test_cases import test_crop_task_contract as fixture
from test_cases.test_crop_query_contracts import aggregate, condition, ratio, SOURCE


class ContractRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixture.TaskContractTests(); self.fx.setUp()

    def run_case(self, raw=None, fault=None):
        raw = raw or self.fx.raw(); events = []
        with self.fx.runtime() as directory:
            spec = crop._normalize_question_spec(raw, self.fx.messages)
            original = crop._dispatch_impl
            calls = []
            def dispatch(name, args, actions, state=None):
                calls.append((name, copy.deepcopy(args)))
                result = fault(len(calls), name, copy.deepcopy(args)) if fault else None
                return result if result is not None else original(name, args, actions, state)
            with patch.object(crop, '_plan_question', return_value=spec), patch.object(crop, '_dispatch_impl', side_effect=dispatch), patch.object(crop, '_create_model_completion', return_value=fixture.completion('{}')) as api:
                result = crop.run_chat(self.fx.messages, {})
            for file in directory.glob('*.jsonl'):
                events.extend(json.loads(x) for x in file.read_text().splitlines())
        return result, calls, events, api.call_count

    def mixed_raw(self):
        raw = self.fx.raw()
        raw['requested_outputs'] += [
            {'kind': 'query', 'scope': 'complete', 'id': 'count', 'description': 'Requested count',
             'expression': aggregate('count', 'ALG_ID', filters=[condition('COUNTY', 'North')])},
            {'kind': 'action', 'id': 'date', 'description': 'Requested date change',
             'action': {'tool': 'set_date', 'arguments': {'date': '2012-04-03'}}}]
        return raw

    def test_transient_and_parameter_errors_retry_exact_contract_once(self):
        for error in ['temporary_unavailable', 'invalid_arguments']:
            result, calls, events, api = self.run_case(fault=lambda i, n, a: json.dumps({'error': error}) if i == 1 else None)
            self.assertEqual(result['meta']['answer_mode'], 'typed_result')
            self.assertEqual(calls[0], calls[1]); self.assertEqual(len(calls), 2); self.assertEqual(api, 0)
            recoveries = [e for e in events if e['kind'] == 'contract_recovery' and e['status'] == 'retrying']
            self.assertEqual(len(recoveries), 1)
            self.assertEqual(recoveries[0]['task_contract_id'], result['meta']['task_contract_id'])

    def test_wrong_scope_metric_and_source_do_not_satisfy_delivery_before_retry(self):
        for variant in ['scope', 'metric', 'source']:
            def fault(i, name, args):
                if i != 1: return None
                expr = args['expression']; source = dict(SOURCE)
                if variant == 'scope': expr['filters'] = []
                if variant == 'metric': expr['op'] = 'mean'
                if variant == 'source': source['fsaid_base_year'] += 1
                return json.dumps({'fact': self.fx.fact(expr, source)})
            result, calls, _, api = self.run_case(fault=fault)
            self.assertEqual(len(calls), 2); self.assertEqual(api, 0)
            self.assertIn('30 acres', result['reply'])
            self.assertEqual(result['meta']['typed_deliveries'][0]['evidence_ref'], 'evidence_2')

    def test_persistent_failure_preserves_other_statistic_and_action(self):
        def fault(i, name, args):
            if name == 'parcel_expression' and args['expression']['op'] == 'sum':
                return json.dumps({'error': 'unavailable'})
        result, calls, _, api = self.run_case(self.mixed_raw(), fault)
        self.assertEqual(result['meta']['answer_mode'], 'typed_partial')
        self.assertEqual(result['meta']['answered_output_ids'], ['count', 'date'])
        self.assertEqual(result['meta']['omitted_output_ids'], ['area'])
        self.assertIn('2 polygons', result['reply']); self.assertIn('Incomplete requested outputs', result['reply'])
        self.assertNotIn('Sum of mapped acreage:', result['reply'])
        self.assertEqual(len(result['actions']), 1); self.assertEqual(api, 0)
        self.assertEqual(sum(name == 'set_date' for name, _ in calls), 1)
        self.assertEqual(len(calls), 4)

    def test_no_requery_of_satisfied_output(self):
        result, calls, events, api = self.run_case(self.mixed_raw())
        self.assertEqual(result['meta']['answer_mode'], 'typed_result')
        self.assertEqual(len(calls), 2); self.assertEqual(api, 0)
        self.assertEqual([name for name, _ in calls], ['parcel_expression', 'set_date'])
        self.assertEqual(calls[0][1]['expression']['op'], 'sum')
        self.assertIn('2 polygons', result['reply'])
        reuse = [e for e in events if e['kind'] == 'evidence_reuse']
        self.assertEqual(len(reuse), 1)
        self.assertEqual(reuse[0]['evidence_refs'], ['evidence_1'])

    def test_duplicate_missing_queries_share_one_retry(self):
        raw = self.mixed_raw(); extra = copy.deepcopy(raw['requested_outputs'][0]); extra['id'] = 'again'
        raw['requested_outputs'].insert(1, extra)
        def fault(i, name, args):
            if name == 'parcel_expression' and args['expression']['op'] == 'sum': return json.dumps({'error': 'unavailable'})
        result, calls, _, _ = self.run_case(raw, fault)
        self.assertEqual(sum(name == 'parcel_expression' and args['expression']['op'] == 'sum' for name, args in calls), 3)
        self.assertEqual(result['meta']['omitted_output_ids'], ['area', 'again'])

    def test_budget_and_source_drift_block_recovery(self):
        with self.fx.runtime():
            spec = self.fx.frozen()
            recorder = TraceRecorder(max_calls=1); recorder.attempts = 1
            token = ACTIVE.set(recorder)
            try:
                with patch.object(crop, '_dispatch') as dispatch:
                    crop._recover_contract_queries(spec, [], [], {})
                    dispatch.assert_not_called()
            finally: ACTIVE.reset(token)
            self.assertEqual(recorder.events[-1]['reason'], 'turn_tool_budget')
            with patch.object(crop, '_runtime_data_meta', return_value=dict(SOURCE, fsaid_base_year=1999)), patch.object(crop, '_dispatch') as dispatch:
                crop._recover_contract_queries(spec, [], [], {})
                dispatch.assert_not_called()

    def test_ambiguous_contract_never_retried_or_partially_delivered(self):
        with self.fx.runtime():
            spec = self.fx.spec(); spec['ambiguities'] = ['Unresolved scope']
            spec = self.fx.frozen(spec)
            with patch.object(crop, '_dispatch') as dispatch:
                crop._recover_contract_queries(spec, [], [], {})
                dispatch.assert_not_called()
            self.assertIsNone(crop._typed_result_delivery(spec, [self.fx.evidence()], allow_partial=True))

    def test_conflicting_receipts_cannot_be_overruled_by_latest_retry(self):
        with self.fx.runtime():
            spec = self.fx.frozen(); fact = self.fx.fact(); bad = copy.deepcopy(fact['result']); bad['rows'][0]['value'] += 1
            conflict = q.receipt(fact['expression'], bad, SOURCE)
            ledger = [self.fx.evidence(fact), dict(self.fx.evidence(conflict), id='e2')]
            for packet in ledger:
                packet['args'] = {'expression': packet['result']['fact']['expression']}
            with patch.object(crop, '_dispatch') as dispatch:
                crop._recover_contract_queries(spec, ledger, [], {})
                dispatch.assert_not_called()
            self.assertEqual(len(ledger), 2)
            self.assertIsNone(crop._typed_result_delivery(spec, ledger, allow_partial=True))

    def test_grouped_and_ratio_recovery_use_original_structure(self):
        exprs = [aggregate(group_by=['Crop'], limit=2),
                 ratio(aggregate(filters=[condition('COUNTY', 'North')]), aggregate())]
        for expr in exprs:
            raw = self.fx.raw(); raw['requested_outputs'][0]['expression'] = expr
            result, calls, _, api = self.run_case(raw, lambda i,n,a: json.dumps({'error': 'unavailable'}) if i == 1 else None)
            self.assertEqual(result['meta']['answer_mode'], 'typed_result')
            self.assertEqual(calls[0][1], calls[1][1]); self.assertEqual(api, 0)
            fact = result['meta']['typed_deliveries'][0]['fact']
            self.assertTrue(q.verify_receipt(fact, expr, SOURCE))

    def test_partial_mixed_interpretation_keeps_unproven_output_missing(self):
        with self.fx.runtime():
            spec = self.fx.frozen(self.fx.spec(mixed=True))
            result = crop._typed_result_delivery(spec, [self.fx.evidence()], allow_partial=True)
            self.assertEqual(result['meta']['omitted_output_ids'], ['explanation'])
            self.assertIn('30 acres', result['reply'])


if __name__ == '__main__': unittest.main()
