"""Actual entry tests using supplied model responses and real local tools; no API."""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Answer_Audit as audit
from test_cases import test_crop_task_contract as fixtures
from test_cases.test_crop_task_contract import completion, tool_call
from test_cases.test_crop_query_contracts import aggregate, condition, SOURCE


class AnswerAuditTests(unittest.TestCase):
    def setUp(self):
        protocol = patch.dict(os.environ, {'CROP_ANSWER_PROTOCOL': 'structured_manifest'})
        protocol.start()
        self.addCleanup(protocol.stop)
        self.fx = fixtures.TaskContractTests(); self.fx.setUp()
        self.messages = [{'role': 'user', 'content': 'For North, return total acreage.'}]
        self.correct = self.fx.raw()
        self.initial = deepcopy(self.correct)
        self.initial['scope_summary'] = 'PRIVATE_SCHEMA_MARKER'
        self.initial['requested_outputs'][0]['id'] = 'private_id'
        self.requests = []

    @contextmanager
    def runtime(self, responses):
        iterator = iter(responses)
        def reply(client, **kwargs):
            self.requests.append(deepcopy(kwargs))
            value = next(iterator)
            if isinstance(value, Exception):
                raise value
            return value
        with self.fx.runtime() as path, patch.dict(os.environ, {'CROP_SCHEMA_MODE': 'answer_audit',
                'CROP_ANSWER_PROTOCOL': 'structured_manifest', 'CROP_CHAT_MODEL': 'gpt-5.6-sol', 'CROP_TRANSLATION_MODEL': '', 'CROP_REVIEW_MODEL': ''}), \
                patch.object(crop, '_create_model_completion', side_effect=reply), \
                patch.object(crop, '_compile_expression_queries', side_effect=AssertionError('schema must not execute')), \
                patch.object(crop, '_compile_question_spec_queries', side_effect=AssertionError('schema must not route')), \
                patch.object(crop, '_recover_contract_queries', side_effect=AssertionError('schema must not repair')), \
                patch.object(crop, '_answer_packet_instructions', side_effect=AssertionError('schema must not enter answer prompt')):
            yield path

    def draft(self, raw=None, value=30, ref='evidence_1'):
        raw = deepcopy(raw or self.correct)
        raw['requested_outputs'][0]['id'] = 'answer_id'
        packet = self.fx.packet(ref)
        packet['reply_markdown'] = f'The requested area is {value} acres.'
        packet['items'][0]['request_id'] = 'answer_id'
        packet['numeric_claims'][0].update(request_id='answer_id', value=value, surface=str(value))
        return {'answer_manifest': raw, 'answer': packet}

    def query(self, expression=None):
        return completion(calls=[tool_call('parcel_expression', {'expression': expression or self.fx.expression})])

    def decision(self, fault, schema=None, answer=None, feedback=''):
        return {'fault': fault, 'reason': 'Interpret the active request from its original wording.',
            'citations': [{'message_index': i, 'quote': m['content']} for i, m in enumerate(self.messages) if m['role'] == 'user'],
            'revised_schema': schema, 'revised_answer': answer, 'answer_feedback': feedback}

    def response(self, obj):
        return completion(json.dumps(obj))

    def assert_private(self):
        answers = [r for r in self.requests if r.get('response_format', {}).get('json_schema', {}).get('name') == 'crop_independent_answer_v1']
        self.assertTrue(answers)
        for request in answers:
            encoded = json.dumps(request, default=lambda o: o.model_dump())
            self.assertNotIn('PRIVATE_SCHEMA_MARKER', encoded)
            self.assertNotIn('private_id', encoded)

    def test_match_uses_one_translation_no_review_and_no_schema_execution(self):
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft())]) as path:
            result = crop.run_chat(self.messages, {})
            events = [json.loads(x) for x in next(path.glob('*.jsonl')).read_text().splitlines()]
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_verified')
        self.assertEqual(result['meta']['review_model_calls'], 0)
        self.assertEqual(result['meta']['tool_calls_executed'], 1)
        self.assertEqual(len(self.requests), 3)
        self.assertFalse(result['meta']['schema_used_for_execution'])
        self.assertFalse(any(e['kind'] == 'conditional_answer_review' for e in events))
        self.assert_private()

    def test_wrong_schema_does_not_change_answer_or_tool_arguments(self):
        self.initial['requested_outputs'][0]['expression'] = aggregate(filters=[condition('COUNTY', 'South')])
        review = self.decision('schema_wrong', schema=self.correct)
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft()), self.response(review)]) as path:
            result = crop.run_chat(self.messages, {})
            events = [json.loads(x) for x in next(path.glob('*.jsonl')).read_text().splitlines()]
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_reviewed')
        self.assertIn('30 acres', result['reply'])
        self.assertNotEqual(result['meta']['initial_schema_id'], result['meta']['comparison_schema_id'])
        self.assertEqual(result['meta']['tool_calls_executed'], 1)
        self.assertTrue(any(e['kind'] == 'comparison_schema_revision' for e in events))
        self.assert_private()

    def test_wrong_answer_rereads_question_and_fetches_evidence_without_schema_feedback(self):
        wrong = deepcopy(self.correct)
        wrong['requested_outputs'][0]['expression'] = aggregate(filters=[condition('COUNTY', 'South')])
        review = self.decision('answer_wrong', feedback='PRIVATE_SCHEMA_MARKER private_id must never enter answer context')
        with self.runtime([self.response(self.initial), self.query(wrong['requested_outputs'][0]['expression']),
                self.response(self.draft(wrong, 60)), self.response(review), self.query(), self.response(self.draft(ref='evidence_2'))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_verified')
        self.assertEqual(result['meta']['review_model_calls'], 1)
        self.assertEqual(result['meta']['answer_model_calls'], 4)
        self.assertEqual(result['meta']['initial_schema_id'], result['meta']['comparison_schema_id'])
        self.assert_private()

    def test_review_can_correct_answer_using_existing_receipt(self):
        review = self.decision('answer_wrong', answer=self.draft())
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft(value=999)), self.response(review)]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_reviewed')
        self.assertIn('30 acres', result['reply'])

    def test_equivalence_verdict_cannot_waive_wrong_numeric_evidence(self):
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft(value=999)),
                           self.response(self.decision('equivalent'))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_unresolved')
        self.assertNotIn('999', result['reply'])
        self.assertEqual(result['actions'], [])

    def test_both_wrong_requires_schema_and_answer_corrections(self):
        self.initial['requested_outputs'][0]['expression'] = aggregate(filters=[condition('COUNTY', 'South')])
        review = self.decision('both_wrong', schema=self.correct, answer=self.draft())
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft(value=999)), self.response(review)]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_reviewed')
        self.assertEqual(result['meta']['conditional_review']['fault'], 'both_wrong')

    def test_failed_translation_is_not_used_to_block_answer_tool_selection(self):
        review = self.decision('schema_wrong', schema=self.correct)
        with self.runtime([completion('{}'), self.query(), self.response(self.draft()), self.response(review)]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_reviewed')
        self.assertEqual(result['meta']['tool_calls_executed'], 1)

    def test_only_one_review_even_if_retry_is_still_wrong(self):
        review = self.decision('answer_wrong', feedback='Reread the question.')
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft(value=999)),
                self.response(review), self.response(self.draft(value=999))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['reason'], 'mismatch_after_one_review')
        self.assertEqual(result['meta']['review_model_calls'], 1)
        self.assertEqual(len(self.requests), 5)

    def test_full_history_reaches_translator_answerer_and_conditional_reviewer(self):
        self.messages = [{'role': 'user', 'content': 'Use South.'}, {'role': 'assistant', 'content': 'South selected.'},
                         {'role': 'user', 'content': 'Replace South with North and return total acreage.'}]
        review = self.decision('answer_wrong', answer=self.draft())
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft(value=999)), self.response(review)]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_reviewed')
        for request in self.requests:
            text = json.dumps(request['messages'], default=lambda o: o.model_dump())
            for m in self.messages:
                self.assertIn(m['content'], text)
        self.assert_private()

    def test_invalid_citation_or_review_decision_does_not_deliver(self):
        bad = self.decision('schema_wrong')
        fake = self.decision('answer_wrong', answer=self.draft())
        fake['citations'][0]['quote'] = 'Invented user instruction'
        for decision in [bad, fake]:
            with self.subTest(decision=decision), self.runtime([self.response(self.initial), self.query(),
                    self.response(self.draft(value=999)), self.response(decision)]):
                result = crop.run_chat(self.messages, {})
            self.assertEqual(result['meta']['answer_mode'], 'answer_audit_unresolved')

    def test_incomplete_tool_call_never_executes(self):
        truncated = completion(calls=[tool_call('set_date', {'date': '2023-03-04'})], finish='length')
        with self.runtime([self.response(self.initial), truncated, self.query(), self.response(self.draft())]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_verified')
        self.assertEqual(result['actions'], [])
        self.assertEqual(result['meta']['tool_calls_executed'], 1)

    def test_source_corruption_remains_blocking(self):
        with self.fx.runtime():
            wrong_fact = self.fx.fact(source=dict(SOURCE, fsaid_base_year=1900))
            ledger = [self.fx.evidence(wrong_fact)]
            ledger[0]['id'] = 'evidence_1'
            checked = audit.inspect(crop, self.fx.spec(), self.draft(), self.messages, SOURCE, ledger, [])
        self.assertFalse(checked['matched'])
        self.assertTrue(checked['grounding_errors'])

    def test_same_number_wrong_population_still_mismatches(self):
        with self.fx.runtime():
            wanted = self.fx.spec()
            actual = deepcopy(wanted)
            actual['requested_outputs'][0]['expression']['filters'] = [condition('COUNTY', 'South')]
            self.assertIn('answer_output_scope_or_inventory_mismatch', audit.compare(crop, wanted, actual))

    def test_different_output_ids_do_not_create_false_mismatch(self):
        with self.fx.runtime():
            wanted = self.fx.spec(); actual = deepcopy(wanted)
            actual['requested_outputs'][0]['id'] = 'independent_name'
            self.assertEqual(audit.compare(crop, wanted, actual), [])

    def test_default_entry_is_the_independent_audit_path(self):
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft())]):
            os.environ.pop('CROP_SCHEMA_MODE', None)
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['schema_role'], 'answer_check_only')
        self.assertEqual(result['meta']['review_model_calls'], 0)

    def action_spec(self, day):
        raw = deepcopy(self.correct)
        raw['requested_outputs'] = [{'kind': 'action', 'id': 'date', 'description': 'Set map date',
                                    'action': {'tool': 'set_date', 'arguments': {'date': day}}}]
        return raw

    def action_draft(self, day, ref='evidence_1'):
        return {'answer_manifest': self.action_spec(day), 'answer': {
            'reply_markdown': 'The requested date change is queued.',
            'items': [{'request_id': 'date', 'status': 'answered', 'fields_used': [], 'evidence_refs': [ref]}],
            'numeric_claims': []}}

    def test_matching_action_is_called_by_answer_model_and_released_after_check(self):
        day = '2023-04-05'; raw = self.action_spec(day)
        with self.runtime([self.response(raw), completion(calls=[tool_call('set_date', {'date': day})]),
                           self.response(self.action_draft(day))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_verified')
        self.assertEqual(result['actions'], [{'type': 'set_date', 'date': day}])

    def test_wrong_action_is_discarded_before_independent_retry(self):
        wanted, wrong = '2023-04-05', '2024-05-06'
        self.messages = [{'role': 'user', 'content': 'Set the map date to ' + wanted}]
        with self.runtime([self.response(self.action_spec(wanted)), completion(calls=[tool_call('set_date', {'date': wrong})]),
                self.response(self.action_draft(wrong)), self.response(self.decision('answer_wrong', feedback='Reread the date.')),
                completion(calls=[tool_call('set_date', {'date': wanted})]), self.response(self.action_draft(wanted, 'evidence_2'))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_verified')
        self.assertEqual(result['actions'], [{'type': 'set_date', 'date': wanted}])

    def test_uncertain_review_does_not_release_staged_actions(self):
        wanted, wrong = '2023-04-05', '2024-05-06'
        with self.runtime([self.response(self.action_spec(wanted)), completion(calls=[tool_call('set_date', {'date': wrong})]),
                self.response(self.action_draft(wrong)), self.response(self.decision('uncertain'))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_unresolved')
        self.assertEqual(result['actions'], [])

    def test_unreported_group_rows_cannot_pass_as_complete_answer(self):
        grouped = deepcopy(self.correct)
        grouped['requested_outputs'][0]['expression'] = aggregate(group_by=['COUNTY'], limit=100)
        draft = self.draft(grouped, value=60)
        draft['answer']['items'][0]['fields_used'].append('COUNTY')
        with self.runtime([self.response(grouped), self.query(grouped['requested_outputs'][0]['expression']),
                           self.response(draft), self.response(self.decision('uncertain'))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['review_model_calls'], 1)
        self.assertIn('answer_omits_result_row:answer_id', result['meta']['answer_check']['grounding_errors'])

    def test_equivalent_expression_needs_conditional_semantic_adjudication(self):
        self.initial['requested_outputs'][0]['expression']['filters'] = [condition('COUNTY', ['North'], 'in')]
        with self.runtime([self.response(self.initial), self.query(), self.response(self.draft()),
                           self.response(self.decision('equivalent'))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_semantically_reviewed')
        self.assertFalse(result['meta']['complete_nl_verification'])

    def test_unknown_tool_and_invalid_arguments_are_not_dispatched(self):
        calls = [tool_call('made_up_tool', {}), tool_call('parcel_expression', {'wrong': 1})]
        calls[1]['id'] = 'second_call'
        with self.runtime([self.response(self.initial), completion(calls=calls), self.query(), self.response(self.draft())]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_verified')
        self.assertEqual(result['meta']['tool_calls_executed'], 1)

    def test_unavailable_item_is_not_mistaken_for_fulfilled_request(self):
        draft = self.draft()
        draft['answer'] = {'reply_markdown': 'The requested result is unavailable.',
            'items': [{'request_id': 'answer_id', 'status': 'unavailable', 'fields_used': [], 'evidence_refs': []}],
            'numeric_claims': []}
        with self.runtime([self.response(self.initial), self.response(draft), self.response(self.decision('equivalent'))]):
            result = crop.run_chat(self.messages, {})
        self.assertEqual(result['meta']['review_model_calls'], 1)
        self.assertEqual(result['meta']['answer_mode'], 'answer_audit_unresolved')
        self.assertIn('unfulfilled_answer_output', result['meta']['answer_check']['comparison_errors'])


if __name__ == '__main__':
    unittest.main()
