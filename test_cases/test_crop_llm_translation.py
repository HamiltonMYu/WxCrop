"""Mechanism tests with supplied model replies; no claims about LLM accuracy."""
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_LLM_Translation as translation
from test_cases import test_crop_task_contract as fixtures
from test_cases.test_crop_task_contract import completion
from test_cases.test_crop_query_contracts import aggregate, condition, ratio


def review_reply(messages, decision='accept', revised_spec=None, groups=()):
    return {'decision': decision, 'reason': 'The cited user task determines the chosen executable plan.',
            'citations': [{'message_index': i, 'quote': m['content']} for i, m in enumerate(messages) if m.get('role') == 'user'],
            'revised_spec': revised_spec, 'complete_group_output_ids': list(groups)}


class LLMTranslationTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.TaskContractTests(); self.fx.setUp()
        self.messages = self.fx.messages

    def validate(self, decision, raw=None, messages=None):
        return translation.validate_review(raw or self.fx.raw(), messages or self.messages, decision, crop._QUESTION_SPEC_RESPONSE_FORMAT)

    def test_clear_schema_still_gets_one_full_review_before_execution(self):
        with self.fx.runtime() as directory, patch.object(crop, '_create_model_completion', side_effect=[
                completion(json.dumps(self.fx.raw())), completion(json.dumps(review_reply(self.messages)))]) as api:
            result = crop.run_chat(self.messages, {})
            self.assertEqual(api.call_count, 2)
            self.assertEqual(result['meta']['answer_mode'], 'typed_result')
            self.assertIn('30 acres', result['reply'])
            events = [json.loads(line) for line in next(directory.glob('*.jsonl')).read_text().splitlines()]
            kinds = [e['kind'] for e in events]
            self.assertLess(kinds.index('schema_translation_review'), kinds.index('task_contract'))
            self.assertLess(kinds.index('task_contract'), kinds.index('call'))

    def test_api_translation_and_review_models_are_independently_configurable(self):
        with self.fx.runtime(), patch.dict(os.environ, {'CROP_TRANSLATION_MODEL': 'translator-fixture', 'CROP_REVIEW_MODEL': 'reviewer-fixture'}), \
                patch.object(crop, '_create_model_completion', side_effect=[completion(json.dumps(self.fx.raw())),
                    completion(json.dumps(review_reply(self.messages)))]) as api:
            spec = crop._plan_question(None, 'answer-fixture', self.messages)
            self.assertEqual([c.kwargs['model'] for c in api.call_args_list], ['translator-fixture', 'reviewer-fixture'])
            self.assertEqual(spec['semantic_audit']['review_model'], 'reviewer-fixture')
            self.assertEqual(spec['semantic_audit']['translation_model'], 'translator-fixture')

    def test_empty_role_models_fall_back_to_the_existing_model(self):
        with self.fx.runtime(), patch.dict(os.environ, {'CROP_TRANSLATION_MODEL': ' ', 'CROP_REVIEW_MODEL': ''}), \
                patch.object(crop, '_create_model_completion', side_effect=[completion(json.dumps(self.fx.raw())),
                    completion(json.dumps(review_reply(self.messages)))]) as api:
            crop._plan_question(None, 'answer-fixture', self.messages)
            self.assertEqual([c.kwargs['model'] for c in api.call_args_list], ['answer-fixture', 'answer-fixture'])

    def test_planner_and_reviewer_receive_same_original_history(self):
        messages = [{'role': 'user', 'content': 'Use South County.'},
                    {'role': 'assistant', 'content': 'South is selected.'},
                    {'role': 'user', 'content': 'Replace South with North and return total acreage.'}]
        with self.fx.runtime(), patch.object(crop, '_create_model_completion', side_effect=[
                completion(json.dumps(self.fx.raw())), completion(json.dumps(review_reply(messages)))]) as api:
            spec = crop._plan_question(None, 'fake', messages)
            planner = api.call_args_list[0].kwargs['messages'][1:]
            payload = json.loads(api.call_args_list[1].kwargs['messages'][1]['content'])
            self.assertEqual(planner, messages)
            self.assertEqual(payload['conversation'], translation.conversation(messages))
            self.assertEqual(spec['semantic_audit']['context_message_indices'], [0, 1, 2])
            self.assertFalse(spec['query_contract_errors'])

    def test_model_revision_can_restore_history_scope(self):
        messages = [{'role': 'user', 'content': 'For the next question, use North County.'},
                    {'role': 'assistant', 'content': 'Understood.'}, {'role': 'user', 'content': 'Give total acreage.'}]
        wrong = self.fx.raw(); wrong['requested_outputs'][0]['expression'] = aggregate(filters=[condition('COUNTY', 'South')])
        with self.fx.runtime(), patch.object(crop, '_create_model_completion', side_effect=[
                completion(json.dumps(wrong)), completion(json.dumps(review_reply(messages, 'revise', self.fx.raw())))]) as api:
            result = crop.run_chat(messages, {})
            self.assertEqual(api.call_count, 2); self.assertIn('30 acres', result['reply'])
            self.assertNotIn('60 acres', result['reply'])

    def test_normalization_never_invokes_retired_natural_language_rules(self):
        with self.fx.runtime(), patch.object(crop.semantic_contract, 'extract', side_effect=AssertionError('legacy parser')), \
                patch.object(crop.intent_contracts, 'extract', side_effect=AssertionError('legacy intent')):
            spec = crop._normalize_question_spec(self.fx.raw(), self.messages)
            self.assertEqual(spec['requested_outputs'][0]['expression'], self.fx.expression)
            self.assertFalse(spec['user_constraints']['constraints'])

    def test_failed_or_malformed_review_blocks_before_queries(self):
        replies = [completion('{}'), completion('truncated', finish='length'), RuntimeError('offline')]
        for reply in replies:
            with self.subTest(reply=reply), self.fx.runtime(), patch.object(crop, '_create_model_completion', side_effect=[
                    completion(json.dumps(self.fx.raw())), reply]) as api, patch.object(crop, '_dispatch_impl') as dispatch:
                result = crop.run_chat(self.messages, {})
                self.assertEqual(api.call_count, 2); dispatch.assert_not_called()
                self.assertEqual(result['meta']['answer_mode'], 'task_schema_conflict')

    def test_review_does_not_waive_unit_and_source_checks(self):
        bad_units = self.fx.raw()
        bad_units['requested_outputs'][0]['expression'] = ratio(aggregate(), aggregate('count', 'ALG_ID'), scale=1, require_subset=False)
        bad_source = self.fx.raw()
        bad_source['requested_outputs'][0]['expression']['filters'].append(condition('FSAID_BASE_YEAR', 1900))
        for candidate in (bad_units, bad_source):
            with self.fx.runtime(), patch.object(crop, '_create_model_completion', side_effect=[
                    completion(json.dumps(candidate)), completion(json.dumps(review_reply(self.messages)))]) as api, \
                    patch.object(crop, '_dispatch_impl') as dispatch:
                result = crop.run_chat(self.messages, {})
                self.assertEqual(api.call_count, 2); dispatch.assert_not_called()
                self.assertEqual(result['meta']['answer_mode'], 'task_schema_conflict')

    def test_genuine_ambiguity_is_a_model_decision_and_stops_execution(self):
        raw = self.fx.raw(); raw['ambiguities'] = [{'question': 'Which population?', 'alternatives': ['All parcels', 'Irrigated parcels']}]
        with self.fx.runtime(), patch.object(crop, '_create_model_completion', side_effect=[
                completion(json.dumps(raw)), completion(json.dumps(review_reply(self.messages, 'clarify', raw)))]) as api, \
                patch.object(crop, '_dispatch_impl') as dispatch:
            result = crop.run_chat(self.messages, {})
            self.assertEqual(api.call_count, 2); dispatch.assert_not_called()
            self.assertEqual(result['meta']['answer_mode'], 'task_schema_clarification')
            self.assertIn('Which population?', result['reply'])

    def test_citations_reject_assistant_text_fabrication_and_missing_latest_turn(self):
        messages = [{'role': 'user', 'content': 'Use North.'}, {'role': 'assistant', 'content': 'Use South.'},
                    {'role': 'user', 'content': 'Give total acreage.'}]
        variants = [[{'message_index': 1, 'quote': 'Use South.'}], [{'message_index': 2, 'quote': 'Use South.'}],
                    [{'message_index': 0, 'quote': 'Use North.'}], [], [{'message_index': 2, 'quote': ''}]]
        for citations in variants:
            decision = review_reply(messages); decision['citations'] = citations
            with self.subTest(citations=citations), self.assertRaises(ValueError):
                self.validate(decision, messages=messages)

    def test_review_decision_and_plan_must_agree(self):
        variants = [review_reply(self.messages, 'accept', self.fx.raw()), review_reply(self.messages, 'revise'),
                    review_reply(self.messages, 'clarify', self.fx.raw())]
        ambiguous = self.fx.raw(); ambiguous['ambiguities'] = [{'question': 'Which county?', 'alternatives': ['North', 'South']}]
        variants.append(review_reply(self.messages, 'revise', ambiguous))
        for decision in variants:
            with self.assertRaises(ValueError): self.validate(decision)

    def test_full_group_coverage_is_model_declared_and_host_verified(self):
        raw = self.fx.raw(); raw['requested_outputs'][0]['expression'] = aggregate(group_by=['COUNTY'], limit=100)
        accepted = review_reply(self.messages, groups=['area'])
        with self.fx.runtime(), patch.object(crop, '_create_model_completion', side_effect=[
                completion(json.dumps(raw)), completion(json.dumps(accepted))]):
            spec = crop._plan_question(None, 'fake', self.messages)
            output = spec['requested_outputs'][0]
            self.assertTrue(output['require_complete_groups'])
            self.assertFalse(crop._output_table_complete(output, {'result': {'rows': [{}] * 100, 'total_groups': 101}}))
        for groups in (['missing'], ['area', 'area']):
            with self.assertRaises(ValueError): self.validate(review_reply(self.messages, groups=groups), raw=raw)
        raw['requested_outputs'][0]['expression']['limit'] = 2
        candidate, audit = self.validate(accepted, raw=raw)
        self.assertEqual(candidate, raw)
        self.assertEqual(audit['complete_group_output_ids'], ['area'])

    def test_group_completeness_uses_observed_cardinality_for_any_valid_limit(self):
        for limit in (1, 2, 7, 100):
            raw = self.fx.raw()
            raw['requested_outputs'][0]['expression'] = aggregate(group_by=['COUNTY'], limit=limit)
            with self.fx.runtime(), patch.object(crop, '_create_model_completion', side_effect=[
                    completion(json.dumps(raw)), completion(json.dumps(review_reply(self.messages, groups=['area']))) ]):
                spec = crop._plan_question(None, 'fake', self.messages)
            self.assertFalse(spec['query_contract_errors'])
            output = spec['requested_outputs'][0]
            self.assertTrue(crop._output_table_complete(output, {'result': {'rows': [{}] * limit, 'total_groups': limit}}))
            self.assertFalse(crop._output_table_complete(output, {'result': {'rows': [{}] * limit, 'total_groups': limit + 1}}))
            self.assertFalse(crop._output_table_complete(output, {'result': {'rows': [{}] * limit}}))

    def test_complete_group_obligation_rejects_a_scalar_output(self):
        with self.assertRaisesRegex(ValueError, 'invalid_complete_group_obligation'):
            self.validate(review_reply(self.messages, groups=['area']))

    def test_review_representation_contract_matches_row_count_execution(self):
        import pandas as pd
        from Agents import Crop_Query_Contracts as queries
        frame = pd.DataFrame({'ACRES2023': [None, 8., 13.]})
        self.assertEqual(queries._aggregate(frame, {'op': 'count', 'field': 'ACRES2023'}), 3)
        self.assertEqual(queries._aggregate(frame, {'op': 'count_nonnull', 'field': 'ACRES2023'}), 2)
        request = translation.request(self.fx.raw(), self.messages, public_contract={}, host_errors=[])
        contract = json.loads(request[1]['content'])['representation_contract']
        self.assertIn('full executable object', contract['query'])
        self.assertIn('including rows with a null field', contract['count'])

    def test_accepted_review_preserves_raw_and_is_not_a_formal_semantic_proof(self):
        raw = self.fx.raw(); original = deepcopy(raw)
        candidate, audit = self.validate(review_reply(self.messages), raw=raw)
        self.assertEqual(candidate, original); self.assertEqual(raw, original)
        self.assertFalse(audit['complete_nl_verification'])

    def test_context_is_never_silently_dropped_or_truncated(self):
        from Agents import Crop_Context_Budget as context
        with self.assertRaises(ValueError):
            translation.conversation([{'role': 'user', 'content': [{'text': 'Use North.'}]}])
        payload = translation.request(self.fx.raw(), [{'role': 'user', 'content': 'x' * (context.DEFAULT_REQUEST_LIMIT_BYTES + 1)}],
                                      public_contract={}, host_errors=[])
        with self.assertRaises(context.ContextBudgetExceeded):
            context.compact_request({'messages': payload})

    def test_duplicate_or_rewritten_identifiers_cannot_lose_review_obligations(self):
        for ids in (['area', 'area'], ['area with spaces']):
            raw = self.fx.raw()
            raw['requested_outputs'] = [{**deepcopy(raw['requested_outputs'][0]), 'id': value} for value in ids]
            with self.assertRaises(ValueError): self.validate(review_reply(self.messages), raw=raw)


if __name__ == '__main__':
    unittest.main()
