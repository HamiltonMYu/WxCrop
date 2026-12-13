"""Single-user local app (local_app.py): one process serves the page and the API, and the subscription backend never sees an API key."""
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import local_app


class LocalAppTest(unittest.TestCase):
    def test_codex_mode_drops_api_keys_and_selects_the_subscription_backend(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test", "CODEX_API_KEY": "x"}, clear=False):
            local_app.configure_environment("codex")
            self.assertNotIn("OPENAI_API_KEY", os.environ)
            self.assertNotIn("CODEX_API_KEY", os.environ)
            self.assertEqual(os.environ["CROP_CHAT_LLM_BACKEND"], "codex_cli")
            self.assertEqual(os.environ["CROP_CHAT_USER_SUBSCRIPTION"], "1")
            from Agents import Codex_CLI_Chat_Backend as backend
            self.assertEqual(backend.backend_name(), backend.CODEX_BACKEND)

    def test_api_mode_keeps_the_key_and_the_production_backend(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test", "CROP_CHAT_USER_SUBSCRIPTION": "1"}, clear=False):
            local_app.configure_environment("api")
            self.assertEqual(os.environ.get("OPENAI_API_KEY"), "sk-test")
            self.assertEqual(os.environ["CROP_CHAT_LLM_BACKEND"], "openai_api")
            self.assertNotIn("CROP_CHAT_USER_SUBSCRIPTION", os.environ)

    def test_there_is_no_way_to_listen_beyond_this_machine(self):
        self.assertEqual(local_app.HOST, "127.0.0.1")
        with self.assertRaises(SystemExit):
            local_app.main(["--host", "0.0.0.0"])

    def test_the_app_starts_without_a_chat_login_because_the_maps_need_no_model(self):
        with mock.patch.dict(os.environ, {}, clear=False), \
             mock.patch.object(local_app, "codex_login_status", return_value=(False, "Run: codex login")), \
             mock.patch.object(local_app, "build_app", return_value=object()), \
             mock.patch("uvicorn.run") as run:
            self.assertEqual(local_app.main(["--port", "8299"]), 0)
            run.assert_called_once()
            self.assertEqual(run.call_args.kwargs["host"], "127.0.0.1")

    def test_port_choice_keeps_a_named_port_and_moves_only_the_default(self):
        import socket
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0)); busy.listen(1)
            taken = busy.getsockname()[1]
            with mock.patch.object(local_app, "wxcrop_is_running", return_value=False):
                port, note = local_app.choose_port(taken)              # the user named it: never replaced
                self.assertIsNone(port); self.assertIn("--port", note)
                with mock.patch.object(local_app, "DEFAULT_PORT", taken), mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("WXCROP_LOCAL_PORT", None)
                    port, note = local_app.choose_port(None)           # the default is taken by another program: next free one
                    self.assertTrue(port and port != taken and local_app.port_is_free(port))
                    self.assertIn(str(port), note)
            with mock.patch.object(local_app, "wxcrop_is_running", return_value=True):
                port, note = local_app.choose_port(taken)
                self.assertIsNone(port); self.assertIn("already running", note)

    def test_a_second_start_opens_the_running_page_instead_of_a_second_server(self):
        with mock.patch.object(local_app, "choose_port", return_value=(None, "WxCrop is already running at http://127.0.0.1:8299")), \
             mock.patch.object(local_app, "open_browser") as opened, mock.patch("uvicorn.run") as run:
            self.assertEqual(local_app.main(["--port", "8299", "--open"]), 0)
            opened.assert_called_once_with(8299)
            run.assert_not_called()
        with mock.patch.object(local_app, "choose_port", return_value=(None, "Port 8299 is used by another program. Choose another one with --port.")), \
             mock.patch("uvicorn.run") as run:
            self.assertEqual(local_app.main(["--port", "8299"]), 2)
            run.assert_not_called()

    def test_open_flag_opens_the_browser_only_after_the_server_listens(self):
        import socket, time
        with socket.socket() as server, mock.patch.object(local_app, "open_browser") as opened:
            server.bind(("127.0.0.1", 0)); port = server.getsockname()[1]
            local_app.open_browser_when_ready(port, wait_seconds=5)
            time.sleep(0.6)
            opened.assert_not_called()                                 # bound but not listening yet
            server.listen(1)
            for _ in range(30):
                if opened.called: break
                time.sleep(0.1)
            opened.assert_called_once_with(port)

    def test_utf8_restart_only_where_the_default_encoding_is_not_utf8(self):
        import sys
        with mock.patch("locale.getpreferredencoding", return_value="cp936"), mock.patch.dict(os.environ, {"WXCROP_UTF8_RESTARTED": ""}, clear=False):
            self.assertEqual(local_app.needs_utf8_restart(), not sys.flags.utf8_mode)
            with mock.patch.dict(os.environ, {"WXCROP_UTF8_RESTARTED": "1"}, clear=False):
                self.assertFalse(local_app.needs_utf8_restart())
        with mock.patch("locale.getpreferredencoding", return_value="UTF-8"):
            self.assertFalse(local_app.needs_utf8_restart())

    def test_page_api_and_status_are_served_by_one_app(self):
        with mock.patch.dict(os.environ, {"CROP_CHAT_LLM_BACKEND": "codex_cli", "CROP_CHAT_USER_SUBSCRIPTION": "1"}, clear=False), \
             mock.patch.object(local_app, "codex_login_status", return_value=(True, "Logged in using ChatGPT")):
            client = TestClient(local_app.build_app())
            page = client.get("/")
            self.assertEqual(page.status_code, 200)
            self.assertIn("crop_chat.js", page.text)
            self.assertEqual(client.get("/crop_chat.js").status_code, 200)
            self.assertEqual(client.get("/api/").json().get("service"), "wxcrop")
            st = client.get("/api/local/status").json()
            self.assertEqual((st["mode"], st["llm_backend"], st["ready"]), ("local", "codex_cli", True))
            self.assertTrue(client.get("/api/v1/connections").json()["features"]["chat"])
            # the local save route exists; the test client's Host is "testserver", not this machine, so it is refused
            self.assertEqual(client.post("/api/local/connections/carto", json={"values": {}}).status_code, 403)
            self.assertEqual(client.post("/api/local/connections/nope", json={"values": {}}, headers={"Host": "127.0.0.1:8200"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
