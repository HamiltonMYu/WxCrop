"""Provider-response boundary tests, independent of benchmark questions and values."""
import copy
import json
import unittest
from unittest.mock import patch

from Agents import Crop_Chat_Agent as crop
from test_cases import test_crop_task_contract as fixtures


class CompletionProtocolTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.TaskContractTests(); self.fx.setUp()

    def exercise(self, first):
        requests = []
        def model(*args, **kwargs):
            requests.append(copy.deepcopy(kwargs))
            return first if len(requests) == 1 else fixtures.completion('No action was queued.')
        with self.fx.runtime(), patch.object(crop, '_plan_question', return_value=crop._fallback_question_spec(self.fx.messages)), patch.object(crop, '_create_model_completion', side_effect=model):
            result = crop.run_chat(self.fx.messages, {})
        self.assertEqual(len(requests), 2)
        self.assertFalse(result['actions'])
        self.assertEqual(result['reply'], 'No action was queued.')
        return requests[1]['messages']

    def assert_paired(self, messages, ids):
        replies = {m['tool_call_id']: json.loads(m['content']) for m in messages if isinstance(m, dict) and m.get('role') == 'tool'}
        self.assertEqual(set(replies), set(ids))
        for reply in replies.values():
            self.assertEqual(reply['error'], 'incomplete_model_response')
            self.assertFalse(reply['executed'])

    def test_length_limited_valid_json_call_is_not_executed_and_is_paired(self):
        call = fixtures.tool_call('set_date', {'date': '2010-06-02'})
        messages = self.exercise(fixtures.completion(calls=[call], finish='length'))
        self.assert_paired(messages, [call['id']])

    def test_length_limited_broken_arguments_and_multiple_calls_are_all_paired(self):
        calls = [fixtures.tool_call('set_date', {'date': '2010-06-02'}), fixtures.tool_call('set_date', {})]
        calls[0]['id'] = 'first'; calls[1]['id'] = 'second'; calls[1]['function']['arguments'] = '{'
        messages = self.exercise(fixtures.completion(calls=calls, finish='length'))
        self.assert_paired(messages, ['first', 'second'])

    def test_stop_with_tool_calls_is_not_treated_as_an_answer(self):
        call = fixtures.tool_call('set_date', {'date': '2010-06-02'})
        messages = self.exercise(fixtures.completion(calls=[call], finish='stop'))
        self.assert_paired(messages, [call['id']])

    def test_incomplete_text_is_not_promoted_to_a_final_answer(self):
        self.exercise(fixtures.completion('An unsupported answer.', finish='length'))

    def test_empty_incomplete_response_does_not_append_invalid_assistant_message(self):
        for reason in ['length', 'content_filter', 'tool_calls']:
            with self.subTest(reason=reason):
                messages = self.exercise(fixtures.completion(finish=reason))
                self.assertFalse(any(getattr(m, 'role', None) == 'assistant' for m in messages))


class ChatCompletionCompatibilityTests(unittest.TestCase):
    def call(self, *, model='gpt-5.6-sol', tools=None):
        from Agents.Codex_CLI_Chat_Backend import OPENAI_BACKEND
        response = object()
        with patch('Agents.Codex_CLI_Chat_Backend.backend_name', return_value=OPENAI_BACKEND), \
             patch('Agents.Crop_Trace.record_event', return_value='event'), \
             patch('pipeline_cost_guard.guarded_chat_completions_create', return_value=response) as create:
            result = crop._create_model_completion(
                object(), model=model, messages=[{'role': 'user', 'content': 'hi'}],
                **({'tools': tools} if tools is not None else {}),
            )
        self.assertIs(result, response)
        return create.call_args.kwargs

    def test_gpt_5_4_plus_chat_tools_force_none_reasoning(self):
        kwargs = self.call(tools=[{'type': 'function', 'function': {'name': 'noop'}}])
        self.assertEqual(kwargs['reasoning_effort'], 'none')

    def test_plain_chat_does_not_inject_reasoning_setting(self):
        kwargs = self.call(tools=None)
        self.assertNotIn('reasoning_effort', kwargs)


if __name__ == '__main__':
    unittest.main()
