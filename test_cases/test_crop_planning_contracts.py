import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jsonschema import validate, ValidationError
import pandas as pd

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Planning_Contracts as plan
from Agents import Crop_Query_Contracts as q
from test_cases.test_crop_query_contracts import aggregate, condition, ratio, SOURCE


class PlanningContractTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({'ALG_ID': ['a', 'b', 'c', 'd'], 'ACRES2023': [10., 20., 30., 40.],
            'Irrig2023': ['Y', 'N', 'Y', 'N'], 'COUNTY': ['North', 'North', 'South', 'South'],
            'CROP2023': ['Alpha', 'Alpha', 'Beta', 'Gamma'], 'Crop': ['A', 'B', 'C', 'D']})
        self.catalog = {k: sorted(self.frame[k].unique()) for k in ['COUNTY', 'Irrig2023', 'CROP2023']}

    def raw(self, expression=None, presentation=None, **kwargs):
        result = {'is_data_question': True, 'answer_language': 'en', 'scope_summary': 'Synthetic query',
            'filters': [], 'requested_outputs': [{'kind': 'query', 'scope': 'complete', 'id': 'result', 'description': 'Requested result',
                'expression': expression or aggregate()}],
            'context_tools': [], 'ambiguities': [], **kwargs}
        if presentation is not None:
            result['requested_outputs'][0]['presentation_constraints'] = presentation
        return result

    def normalize(self, raw, text='Return the requested result for North.'):
        with patch.object(crop, '_controlled_value_catalog', return_value=self.catalog):
            return crop._normalize_question_spec(raw, [{'role': 'user', 'content': text}])

    def fact(self, expression):
        return q.execute(self.frame, expression, SOURCE, self.frame.columns)

    def test_live_query_schema_has_one_semantic_representation(self):
        raw = self.raw(aggregate(group_by=['CROP2023']))
        schema = crop._QUESTION_SPEC_RESPONSE_FORMAT['json_schema']['schema']
        validate(raw, schema)
        invalid = copy.deepcopy(raw); invalid['requested_outputs'][0]['operation'] = 'other'
        with self.assertRaises(ValidationError): validate(invalid, schema)
        invalid = copy.deepcopy(raw); invalid['requested_outputs'][0]['expression'] = None
        with self.assertRaises(ValidationError): validate(invalid, schema)
        spec = self.normalize(raw)
        self.assertEqual(len(spec['requested_outputs']), 1)
        self.assertEqual(spec['requested_outputs'][0]['operation'], 'sum')
        self.assertTrue(spec['requested_outputs'][0]['requires_evidence'])
        self.assertFalse(spec['query_contract_errors'])

    def test_live_schema_cannot_request_duplicate_model_authored_metadata(self):
        schema = crop._QUESTION_SPEC_RESPONSE_FORMAT['json_schema']['schema']
        for expr in [aggregate(), aggregate(group_by=['CROP2023']), ratio()]:
            raw = self.raw(expr); validate(raw, schema)
            for metadata in ['presentation_constraints', 'resolved_entities']:
                bad = copy.deepcopy(raw)
                target = bad['requested_outputs'][0] if metadata == 'presentation_constraints' else bad
                target[metadata] = []
                with self.assertRaises(ValidationError): validate(bad, schema)

    def test_numeric_filter_types_match_planner_tools_and_runtime(self):
        schema = crop._QUESTION_SPEC_RESPONSE_FORMAT['json_schema']['schema']
        for field in sorted(q.NUMERIC_FIELDS):
            bad = condition(field, '12')
            with self.assertRaises(ValidationError): validate(bad, q.filter_schema(crop._PARCEL_FIELDS))
            raw = self.raw(); raw['filters'] = [{'field': field, 'op': 'eq', 'value': '12'}]
            with self.assertRaises(ValidationError): validate(raw, schema)
            validate(condition(field, 12), q.filter_schema(crop._PARCEL_FIELDS))
        for value in ['10', True, float('inf')]:
            with self.assertRaisesRegex(q.QueryContractError, 'numeric_filter_requires_number'):
                q.checked_filters(self.frame, [condition('ACRES2023', value)])
        with patch.object(crop, '_df', return_value=self.frame):
            with self.assertRaisesRegex(q.QueryContractError, 'numeric_filter_requires_number'):
                crop.query_parcels(filters=[condition('ACRES2023', '10')], aggregates=[{'col': 'ACRES2023', 'func': 'sum'}])
        self.assertEqual(q.checked_filters(self.frame, [condition('ACRES2023', 10)]), [condition('ACRES2023', 10)])

    def test_complete_ratio_scope_cannot_be_contaminated_by_legacy_filters(self):
        expr = ratio()
        spec = self.normalize(self.raw(expr, filters=[{'field': 'Irrig2023', 'op': 'eq', 'value': 'Y'}]))
        compiled = crop._compile_expression_queries(spec)[0]['expression']
        self.assertEqual(compiled['denominator']['filters'], [])
        fact = self.fact(compiled)
        self.assertEqual(fact['result']['rows'][0]['value'], 40.)
        ledger = [{'id': 'e1', 'tool': 'parcel_expression', 'result': {'fact': fact}}]
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
            self.assertIn('40%', crop._typed_result_delivery(spec, ledger)['reply'])

    def test_multiple_complete_outputs_keep_independent_scopes(self):
        raw = self.raw(aggregate(filters=[condition('COUNTY', 'North')]), filters=[{'field': 'COUNTY', 'op': 'eq', 'value': 'North'}])
        other = self.raw(aggregate(filters=[condition('COUNTY', 'South')]))['requested_outputs'][0]
        other['id'] = 'second'; raw['requested_outputs'].append(other)
        spec = self.normalize(raw)
        self.assertEqual([self.fact(c['expression'])['result']['rows'][0]['value'] for c in crop._compile_expression_queries(spec)], [30., 70.])

    def test_legacy_expression_scope_still_explicitly_inherits_filters(self):
        output = {'expression': ratio(), 'expression_scope': 'inherited'}
        compiled = crop._output_expression(output, [condition('Irrig2023', 'Y')])
        self.assertEqual(self.fact(compiled)['result']['rows'][0]['value'], 100.)

    def test_pre_scope_query_objects_preserve_legacy_meaning(self):
        raw = self.raw(ratio(), filters=[{'field': 'Irrig2023', 'op': 'eq', 'value': 'Y'}])
        del raw['requested_outputs'][0]['scope']
        spec = self.normalize(raw)
        self.assertEqual(spec['requested_outputs'][0]['expression_scope'], 'inherited')
        compiled = crop._compile_expression_queries(spec)[0]['expression']
        self.assertEqual(self.fact(compiled)['result']['rows'][0]['value'], 100.)

    def test_multiple_rankings_label_their_actual_statistics(self):
        mean = q.render(self.fact(aggregate('mean', group_by=['Crop'])))
        count = q.render(self.fact(aggregate('count', 'ALG_ID', group_by=['Crop'])))
        self.assertIn('Mean of mapped acreage by specific crop', mean)
        self.assertIn('Count of agricultural polygons by specific crop', count)

    def test_ratio_grouping_is_rejected_in_both_public_schemas(self):
        invalid = ratio(); invalid['numerator']['group_by'] = ['COUNTY']
        with self.assertRaises(ValidationError): validate(invalid, q.expression_schema(self.frame.columns))
        with self.assertRaises(ValidationError):
            validate(self.raw(invalid), crop._QUESTION_SPEC_RESPONSE_FORMAT['json_schema']['schema'])
        spec = self.normalize(self.raw(invalid))
        self.assertTrue(any('ratio_requires_scalar_operands' in e for e in spec['query_contract_errors']))
        self.assertEqual(crop._compile_expression_queries(spec), [])
        validate(aggregate(group_by=['COUNTY']), q.expression_schema(self.frame.columns))

    def test_presentation_constraints_are_checked_not_ignored(self):
        expr = aggregate(group_by=['CROP2023'], order='asc', limit=2)
        good = [{'property': 'rank_rule', 'value': 'competition'}, {'property': 'order', 'value': 'asc'},
                {'property': 'include_ties', 'value': True}, {'property': 'limit', 'value': 2}]
        self.assertEqual(plan.validate_presentation(expr, good), [])
        for bad in [[{'property': 'order', 'value': 'desc'}], [{'property': 'limit', 'value': 3}],
                    [{'property': 'tie_order', 'value': 'group_keys_descending'}], [{'property': 'limit', 'value': True}]]:
            spec = self.normalize(self.raw(expr, bad))
            self.assertTrue(spec['query_contract_errors'])
        self.assertTrue(plan.validate_presentation(aggregate(), good))

    def test_attached_ordering_does_not_create_a_second_deliverable(self):
        expr = aggregate(group_by=['CROP2023'], limit=2)
        spec = self.normalize(self.raw(expr, [{'property': 'tie_order', 'value': 'group_keys_ascending'}]))
        ledger = [{'id': 'e1', 'tool': 'parcel_expression', 'result': {'fact': self.fact(expr)}}]
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
            result = crop._typed_result_delivery(spec, ledger)
        self.assertEqual(result['meta']['answer_mode'], 'typed_result')
        self.assertEqual(len(result['meta']['typed_deliveries']), 1)
        self.assertLess(result['reply'].index('Alpha |'), result['reply'].index('Beta |'))

    def test_independent_unfulfilled_output_is_not_dropped(self):
        raw = self.raw(); raw['requested_outputs'].append({'id': 'explanation', 'operation': 'interpretation',
            'description': 'Independent scientific claim', 'field': 'age_min', 'requires_evidence': True})
        spec = self.normalize(raw)
        ledger = [{'id': 'e1', 'tool': 'parcel_expression', 'result': {'fact': self.fact(aggregate())}}]
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
            self.assertIsNone(crop._typed_result_delivery(spec, ledger))

    def test_unique_entity_resolution_is_verified_separately(self):
        expr = aggregate(filters=[condition('COUNTY', 'North')])
        raw = self.raw(expr, resolved_entities=[{'field': 'COUNTY', 'surface': 'North', 'canonical_value': 'North'}])
        spec = self.normalize(raw)
        self.assertFalse(spec['query_contract_errors']); self.assertFalse(spec['ambiguities'])
        ledger = [{'id': 'e1', 'tool': 'parcel_expression', 'result': {'fact': self.fact(expr)}}]
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
            self.assertIn('30 acres', crop._typed_result_delivery(spec, ledger)['reply'])

    def test_resolution_rejects_guess_collision_absent_mention_and_unused_value(self):
        entry = {'field': 'COUNTY', 'surface': 'North', 'canonical_value': 'North'}
        filters = [condition('COUNTY', 'North')]
        for item, catalog, text, fs in [
            (dict(entry, canonical_value='South'), self.catalog, 'North', filters),
            (entry, dict(self.catalog, COUNTY=['North', 'NORTH']), 'North', filters),
            (entry, self.catalog, 'Northeastern district', filters),
            (entry, self.catalog, 'North', [condition('COUNTY', 'South')]),
        ]:
            self.assertTrue(plan.validate_resolutions([item], catalog, text, fs, crop._normalize_entity))

    def test_real_ambiguity_and_legacy_ambiguity_remain_blocking(self):
        ledger = [{'id': 'e1', 'tool': 'parcel_expression', 'result': {'fact': self.fact(aggregate())}}]
        for ambiguity in [{'question': 'Which weight?', 'alternatives': ['polygon count', 'acreage']}, 'Unresolved measurement meaning']:
            spec = self.normalize(self.raw(ambiguities=[ambiguity]))
            with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
                self.assertIsNone(crop._typed_result_delivery(spec, ledger))
            packet = {'reply_markdown': '100 acres', 'items': [{'request_id': 'result', 'status': 'answered'}]}
            self.assertFalse(crop._validate_answer_packet(packet, spec, ledger)['valid'])
            self.assertIsNone(crop._verified_partial_answer(packet, spec, ledger))

    def test_ambiguity_cannot_be_a_single_resolved_choice(self):
        for options in [['North'], ['North', 'north']]:
            spec = self.normalize(self.raw(ambiguities=[{'question': 'Meaning?', 'alternatives': options}]))
            self.assertIn('ambiguity_requires_distinct_alternatives', spec['query_contract_errors'])

    def test_compose_ratio_preserves_operand_lineage_and_value(self):
        expr = ratio(); n = self.fact(expr['numerator']); d = self.fact(expr['denominator'])
        result = q.compose_ratio(expr, n, d, SOURCE)
        self.assertEqual(result['result']['rows'], [{'value': 40.}])
        self.assertEqual(result['result']['operand_fact_ids'], [n['fact_id'], d['fact_id']])
        self.assertTrue(q.verify_receipt(result, expr, SOURCE))

    def test_composition_rejects_source_scope_units_and_unproven_subset(self):
        expr = ratio(); n = self.fact(expr['numerator']); d = self.fact(expr['denominator'])
        wrong_source = q.receipt(expr['denominator'], d['result'], dict(SOURCE, fsaid_base_year=2012))
        wrong_unit = q.receipt(expr['denominator'], dict(d['result'], unit='years'), SOURCE)
        for denominator in [wrong_source, wrong_unit, self.fact(aggregate(filters=[condition('COUNTY', 'North')]))]:
            with self.assertRaises(q.QueryContractError): q.compose_ratio(expr, n, denominator, SOURCE)
        disjoint = ratio(n=aggregate(filters=[condition('COUNTY', 'North')]), d=aggregate(filters=[condition('COUNTY', 'South')]))
        with self.assertRaisesRegex(q.QueryContractError, 'subset_not_proven'):
            q.compose_ratio(disjoint, self.fact(disjoint['numerator']), self.fact(disjoint['denominator']), SOURCE)

    def test_composition_handles_zero_denominator_and_general_ratio(self):
        empty = aggregate(filters=[condition('COUNTY', 'North'), condition('CROP2023', 'Gamma')])
        expr = ratio(empty, empty)
        self.assertIsNone(q.compose_ratio(expr, self.fact(empty), self.fact(empty), SOURCE)['result']['rows'][0]['value'])
        expr = ratio(aggregate(), aggregate(filters=[condition('COUNTY', 'North')]), require_subset=False, scale=1)
        self.assertAlmostEqual(q.compose_ratio(expr, self.fact(expr['numerator']), self.fact(expr['denominator']), SOURCE)['result']['rows'][0]['value'], 10/3)

    def test_full_run_recovers_from_tool_failure_using_two_scalar_observations(self):
        from openai.types.chat import ChatCompletion
        expr = ratio(); spec = self.normalize(self.raw(expr))
        tool_calls = []
        for i, leaf in enumerate([expr['numerator'], expr['denominator']]):
            tool_calls.append({'id': f'call_{i}', 'type': 'function', 'function': {'name': 'query_parcels',
                'arguments': json.dumps({'filters': leaf['filters'], 'aggregates': [{'col': 'ACRES2023', 'func': 'sum', 'as': f'value_{i}'}]})}})
        response = ChatCompletion.model_validate({'id': 'fake', 'created': 0, 'object': 'chat.completion', 'model': 'fake',
            'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {'role': 'assistant', 'content': None, 'tool_calls': tool_calls}}]})
        dispatch = crop._dispatch_impl
        def temporary_error(name, *args, **kwargs):
            return json.dumps({'error': 'temporary_unavailable'}) if name == 'parcel_expression' else dispatch(name, *args, **kwargs)
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'CROP_TRACE_DIR': d, 'OPENAI_API_KEY': 'test-only',
                'CROP_CHAT_LLM_BACKEND': 'openai_api', 'CROP_SCHEMA_MODE': 'legacy_plan', 'PIPELINE_COST_LEDGER_PATH': d + '/cost.sqlite3'}), \
             patch.object(crop, '_df', return_value=self.frame), patch.object(crop, '_runtime_data_meta', return_value=SOURCE), \
             patch.object(crop, '_plan_question', return_value=spec), patch.object(crop, '_taxonomy_block', return_value=''), \
             patch.object(crop, '_source_state_msg', return_value=''), patch.object(crop, '_dispatch_impl', side_effect=temporary_error), \
             patch.object(crop, '_create_model_completion', return_value=response) as api:
            result = crop.run_chat([{'role': 'user', 'content': 'Return the requested proportion.'}], {})
            self.assertEqual(result['meta']['answer_mode'], 'typed_result')
            self.assertIn('40%', result['reply']); self.assertEqual(api.call_count, 1)
            delivery = result['meta']['typed_deliveries'][0]
            self.assertEqual(delivery['evidence_refs'], ['evidence_3', 'evidence_4'])
            events = [json.loads(x) for x in next(Path(d).glob('*.jsonl')).read_text().splitlines()]
            self.assertEqual(sum(e['kind'] == 'call' for e in events), 4)
            self.assertTrue(any(e['kind'] == 'derivation' and e['fact'] == delivery['fact'] for e in events))

    def test_conflicting_scalar_observations_cannot_be_composed(self):
        expr = ratio(); spec = self.normalize(self.raw(expr))
        n, d = self.fact(expr['numerator']), self.fact(expr['denominator'])
        altered = q.receipt(expr['numerator'], dict(n['result'], rows=[{'value': 20.}]), SOURCE)
        ledger = [{'id': f'e{i}', 'tool': 'parcel_expression', 'result': {'fact': f}} for i, f in enumerate([n, d, altered])]
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
            self.assertIsNone(crop._typed_result_delivery(spec, ledger))


if __name__ == '__main__':
    unittest.main()
