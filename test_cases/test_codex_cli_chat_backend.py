from __future__ import annotations

import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from Agents import Codex_CLI_Chat_Backend as backend


class CodexCLIBackendSafetyTests(unittest.TestCase):
    def setUp(self):
        backend._AUTH_BINARY = None

    def test_custom_answer_manifest_survives_tool_transport(self):
        from Agents import Crop_Answer_Audit as audit
        from Agents import Crop_Chat_Agent as crop
        from test_cases.test_crop_answer_audit import AnswerAuditTests
        fixture = AnswerAuditTests(); fixture.setUp()
        draft = fixture.draft()
        tools = [{'type': 'function', 'function': {'name': 'query', 'description': 'test', 'parameters': {'type': 'object'}}}]
        with patch.object(backend, '_run_structured', return_value={
                'kind': 'answer', 'tool_calls': [], 'structured_answer': draft}) as run:
            response = backend.create_chat_completion(model=backend.codex_model_name(), messages=[], tools=tools,
                                                       response_format=audit.answer_format(crop))
        self.assertEqual(json.loads(response.choices[0].message.content), draft)
        self.assertIn('structured_answer', run.call_args.args[1]['properties'])

    def test_custom_answer_protocol_is_validated(self):
        fmt = {'type': 'json_schema', 'json_schema': {'name': 'custom', 'schema': {
            'type': 'object', 'properties': {'ok': {'type': 'boolean'}}, 'required': ['ok'], 'additionalProperties': False}}}
        tools = [{'type': 'function', 'function': {'name': 'query', 'description': 'test', 'parameters': {'type': 'object'}}}]
        with patch.object(backend, '_run_structured', return_value={
                'kind': 'answer', 'tool_calls': [], 'structured_answer': {'wrong': True}}):
            with self.assertRaises(backend.CodexCLIBackendError):
                backend.create_chat_completion(model=backend.codex_model_name(), messages=[], tools=tools, response_format=fmt)

    def test_codex_backend_requires_explicit_test_mode(self):
        with patch.dict(os.environ, {
            backend.BACKEND_ENV: backend.CODEX_BACKEND,
            backend.TEST_MODE_ENV: "0",
            backend.USER_SUBSCRIPTION_ENV: "0",
        }, clear=False):
            with self.assertRaisesRegex(backend.CodexCLIBackendError, "test-only"):
                backend.backend_name()

    def test_codex_backend_is_allowed_in_single_user_local_mode(self):
        with patch.dict(os.environ, {
            backend.BACKEND_ENV: backend.CODEX_BACKEND,
            backend.TEST_MODE_ENV: "0",
            backend.USER_SUBSCRIPTION_ENV: "1",
        }, clear=False):
            self.assertEqual(backend.backend_name(), backend.CODEX_BACKEND)

    def test_chat_agent_does_not_pass_api_only_parameters_to_codex(self):
        from Agents import Crop_Chat_Agent as agent
        tools = [{'type': 'function', 'function': {'name': 'query', 'description': 'test', 'parameters': {'type': 'object'}}}]
        seen = {}
        def fake(**kwargs):
            seen.update(kwargs)
            return 'done'
        with patch.dict(os.environ, {backend.BACKEND_ENV: backend.CODEX_BACKEND, backend.USER_SUBSCRIPTION_ENV: "1"}, clear=False), \
             patch.object(backend, 'create_chat_completion', side_effect=fake):
            self.assertEqual(agent._create_model_completion(None, model='gpt-5.6-sol', messages=[{'role': 'user', 'content': 'hi'}], tools=tools), 'done')
        self.assertNotIn('reasoning_effort', seen)
        self.assertEqual(seen['model'], 'gpt-5.6-sol')

    def test_any_model_name_is_passed_through(self):
        with patch.dict(os.environ, {backend.CODEX_MODEL_ENV: "gpt-9-future"}, clear=False):
            self.assertEqual(backend.codex_model_name(), "gpt-9-future")
        with patch.dict(os.environ, {backend.CODEX_MODEL_ENV: "gpt-5.6-sol"}, clear=False):
            self.assertEqual(backend.codex_model_name(), "gpt-5.6-sol")
        env = {k: v for k, v in os.environ.items() if k != backend.CODEX_MODEL_ENV}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(backend.codex_model_name(), backend.CODEX_DEFAULT_MODEL)

    def test_authentication_rejects_non_chatgpt_login(self):
        result = SimpleNamespace(returncode=0, stdout="Logged in using an API key", stderr="")
        with patch.object(backend.shutil, "which", return_value="/usr/bin/codex"), patch.object(
            backend.subprocess, "run", return_value=result
        ):
            with self.assertRaisesRegex(backend.CodexCLIBackendError, "ChatGPT subscription"):
                backend.verify_chatgpt_authentication()

    def test_structured_run_is_ephemeral_read_only_and_drops_api_keys(self):
        result = SimpleNamespace(returncode=0, stdout='{"ok":true}', stderr="")
        with patch.object(
            backend, "verify_chatgpt_authentication", return_value="/usr/bin/codex"
        ), patch.object(backend.subprocess, "run", return_value=result) as run, patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "must-not-leak",
                "CODEX_API_KEY": "must-not-leak",
                backend.CODEX_REASONING_ENV: "low",
            },
            clear=False,
        ):
            parsed = backend._run_structured(
                "test prompt",
                {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
                "gpt-5.6-sol",
            )

        self.assertEqual(parsed, {"ok": True})
        command = run.call_args.args[0]
        self.assertIn("--ephemeral", command)
        self.assertIn("--ignore-user-config", command)
        self.assertIn("--ignore-rules", command)
        self.assertEqual(command[command.index("--sandbox") + 1], "read-only")
        self.assertEqual(command[command.index("--model") + 1], "gpt-5.6-sol")
        self.assertEqual(run.call_args.kwargs["input"], "test prompt")
        self.assertNotIn("OPENAI_API_KEY", run.call_args.kwargs["env"])
        self.assertNotIn("CODEX_API_KEY", run.call_args.kwargs["env"])

    def test_default_model_leaves_the_choice_to_the_cli(self):
        result = SimpleNamespace(returncode=0, stdout='{"ok":true}', stderr="")
        with patch.object(
            backend, "verify_chatgpt_authentication", return_value="/usr/bin/codex"
        ), patch.object(backend.subprocess, "run", return_value=result) as run:
            backend._run_structured(
                "test prompt",
                {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
                backend.CODEX_DEFAULT_MODEL,
            )
        self.assertNotIn("--model", run.call_args.args[0])

    def test_planner_output_maps_to_chat_completion_shape(self):
        planner_schema = {
            "type": "json_schema",
            "json_schema": {
                "name": "planner",
                "schema": {
                    "type": "object",
                    "properties": {"is_data_question": {"type": "boolean"}},
                    "required": ["is_data_question"],
                    "additionalProperties": False,
                },
            },
        }
        with patch.dict(os.environ, {backend.CODEX_MODEL_ENV: "gpt-5.6-sol"}, clear=False), patch.object(
            backend, "_run_structured", return_value={"is_data_question": True}
        ):
            response = backend.create_chat_completion(
                model="gpt-5.6-sol",
                messages=[{"role": "user", "content": "question"}],
                response_format=planner_schema,
            )
        self.assertEqual(response.choices[0].finish_reason, "stop")
        self.assertEqual(
            json.loads(response.choices[0].message.content), {"is_data_question": True}
        )

    def test_tool_request_maps_to_openai_compatible_shape(self):
        structured = {
            "kind": "tool_calls",
            "tool_calls": [{
                "id": "call-1", "name": "rank_crops",
                "arguments_json": '{"rankings":[{"metric":"acres"}]}',
            }],
            "reply_markdown": "",
            "items": [],
        }
        tools = [{"type": "function", "function": {
            "name": "rank_crops", "description": "rank", "parameters": {"type": "object"},
        }}]
        with patch.dict(os.environ, {backend.CODEX_MODEL_ENV: "gpt-5.6-sol"}, clear=False), patch.object(
            backend, "_run_structured", return_value=structured
        ):
            response = backend.create_chat_completion(
                model="gpt-5.6-sol",
                messages=[{"role": "user", "content": "rank crops"}],
                tools=tools,
                tool_choice="auto",
            )
        choice = response.choices[0]
        self.assertEqual(choice.finish_reason, "tool_calls")
        self.assertEqual(choice.message.tool_calls[0].function.name, "rank_crops")
        self.assertEqual(
            json.loads(choice.message.tool_calls[0].function.arguments),
            {"rankings": [{"metric": "acres"}]},
        )

    def test_tool_response_message_is_serializable_on_followup_round(self):
        tool_turn = {
            "kind": "tool_calls",
            "tool_calls": [{
                "id": "call-1", "name": "rank_crops", "arguments_json": "{}",
            }],
            "reply_markdown": "",
            "items": [],
        }
        answer_turn = {
            "kind": "answer",
            "tool_calls": [],
            "reply_markdown": "Grounded answer.",
            "items": [],
        }
        tools = [{"type": "function", "function": {
            "name": "rank_crops", "description": "rank", "parameters": {"type": "object"},
        }}]
        captured_prompts = []

        def fake_run(prompt, _schema, _model):
            captured_prompts.append(prompt)
            return tool_turn if len(captured_prompts) == 1 else answer_turn

        with patch.dict(os.environ, {backend.CODEX_MODEL_ENV: "gpt-5.6-sol"}, clear=False), patch.object(
            backend, "_run_structured", side_effect=fake_run
        ):
            first = backend.create_chat_completion(
                model="gpt-5.6-sol",
                messages=[{"role": "user", "content": "rank crops"}],
                tools=tools,
            )
            second = backend.create_chat_completion(
                model="gpt-5.6-sol",
                messages=[
                    {"role": "user", "content": "rank crops"},
                    first.choices[0].message,
                    {"role": "tool", "tool_call_id": "call-1", "content": "{}"},
                ],
                tools=tools,
            )

        serialized_input = json.loads(captured_prompts[1].split("INPUT:\n", 1)[1])
        assistant = serialized_input["messages"][1]
        self.assertEqual(assistant["role"], "assistant")
        self.assertEqual(assistant["tool_calls"][0]["type"], "function")
        self.assertEqual(second.choices[0].message.content, "Grounded answer.")


if __name__ == "__main__":
    unittest.main()
