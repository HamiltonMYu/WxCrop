"""Connections plug-in: what is connected, what it switches on, and saving a key on a local install (connections.py, local_connections.py)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

import connections
import local_connections

SECRET = "carto-key-ABCDEFGH-0123456789"


class _Reply:
    def __init__(self, status_code, content):
        self.status_code, self.content = status_code, content


def _carto(real_key):
    """A stand-in for CARTO: the notice tile unless the right key is sent."""
    def get(url, params=None, timeout=None):
        return _Reply(200, b"map" if (params or {}).get("key") == real_key else b"notice")
    return get


class ReportTest(unittest.TestCase):
    def setUp(self):
        api = FastAPI()
        api.include_router(connections.router)
        self.client = TestClient(api)
        connections._CODEX_CACHE.update(at=0.0, value=None)

    def test_features_follow_the_environment_and_no_key_is_returned(self):
        with mock.patch.dict(os.environ, {"CARTO_API": SECRET, "OPENAI_API_KEY": "sk-test-secret", "CROP_CHAT_LLM_BACKEND": "openai_api"}, clear=False):
            reply = self.client.get("/v1/connections")
            self.assertEqual(reply.json()["features"], {"chat": True, "light_basemap": True})
            self.assertNotIn(SECRET, reply.text)
            self.assertNotIn("sk-test-secret", reply.text)
        with mock.patch.dict(os.environ, {"CROP_CHAT_LLM_BACKEND": "openai_api"}, clear=False):
            os.environ.pop("CARTO_API", None); os.environ.pop("OPENAI_API_KEY", None)
            body = self.client.get("/v1/connections").json()
            self.assertEqual(body["features"], {"chat": False, "light_basemap": False})
            carto = next(c for c in body["connections"] if c["id"] == "carto")
            self.assertTrue(carto["free"] and carto["steps"] and carto["url"].startswith("https://carto.com/"))
            self.assertTrue(body["no_account_needed"])

    def test_subscription_chat_follows_the_codex_login_and_a_refusal_is_rechecked(self):
        import local_app
        with mock.patch.dict(os.environ, {"CROP_CHAT_LLM_BACKEND": "codex_cli"}, clear=False):
            with mock.patch.object(local_app, "codex_login_status", return_value=(False, "Run: codex login")) as status:
                self.assertFalse(self.client.get("/v1/connections").json()["features"]["chat"])
                ready, how = connections.chat_ready()
                self.assertFalse(ready)
                self.assertIn("codex login", how)
                self.assertGreaterEqual(status.call_count, 2)          # the cached "not connected" was checked again
            with mock.patch.object(local_app, "codex_login_status", return_value=(True, "Logged in using ChatGPT")):
                self.assertEqual(connections.chat_ready(), (True, ""))   # logged in since: no restart, no wait for the cache

    def test_chat_endpoint_says_how_to_connect_instead_of_failing(self):
        import api
        with mock.patch.dict(os.environ, {"CROP_CHAT_LLM_BACKEND": "openai_api"}, clear=False), \
             mock.patch("Agents.Crop_Chat_Agent.run_chat") as run_chat:
            os.environ.pop("OPENAI_API_KEY", None)
            body = TestClient(api.app).post("/v1/crop/chat", json={"messages": [{"role": "user", "content": "hi"}]}).json()
            self.assertEqual(body["meta"]["answer_mode"], "not_connected")
            self.assertIn("OPENAI_API_KEY", body["reply"])
            run_chat.assert_not_called()

    def test_a_carto_key_is_good_only_if_its_tile_differs_from_the_keyless_tile(self):
        with mock.patch("requests.get", side_effect=_carto(SECRET)):
            self.assertEqual(connections.verify_carto({"CARTO_API": SECRET})[0], "ok")
            self.assertEqual(connections.verify_carto({"CARTO_API": "wrong-key-000000"})[0], "rejected")
        with mock.patch("requests.get", side_effect=OSError("offline")):
            self.assertEqual(connections.verify_carto({"CARTO_API": SECRET})[0], "unchecked")


class LocalSaveTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.env = Path(self.dir.name) / ".env"
        app = FastAPI()
        local_connections.register(app, self.env)
        self.client = TestClient(app, base_url="http://127.0.0.1:8200")
        self.patch = mock.patch.dict(os.environ, {}, clear=False)
        self.patch.start()
        os.environ.pop("CARTO_API", None)

    def tearDown(self):
        self.patch.stop()
        self.dir.cleanup()

    def test_save_checks_the_key_writes_env_and_switches_the_feature_on_without_restart(self):
        self.env.write_text("# my settings\nEARTHDATA_TOKEN=keep-me\nCARTO_API=old\n", encoding="utf-8")
        with mock.patch("requests.get", side_effect=_carto(SECRET)):
            reply = self.client.post("/api/local/connections/carto", json={"values": {"CARTO_API": f"  {SECRET}\n"}})
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()["check"], "ok")
        self.assertNotIn(SECRET, reply.text)                                  # the key is never sent back
        self.assertTrue(reply.json()["report"]["features"]["light_basemap"])
        self.assertEqual(os.environ["CARTO_API"], SECRET)
        self.assertEqual(self.env.read_text(encoding="utf-8"), f"# my settings\nEARTHDATA_TOKEN=keep-me\nCARTO_API={SECRET}\n")

    def test_a_rejected_key_is_not_saved_unless_forced(self):
        with mock.patch("requests.get", side_effect=_carto(SECRET)):
            reply = self.client.post("/api/local/connections/carto", json={"values": {"CARTO_API": "wrong-key-000000"}})
            self.assertEqual(reply.status_code, 400)
            self.assertTrue(reply.json()["detail"]["rejected"])
            self.assertFalse(self.env.exists())
            self.assertNotIn("CARTO_API", os.environ)
            forced = self.client.post("/api/local/connections/carto", json={"values": {"CARTO_API": "wrong-key-000000"}, "force": True})
            self.assertEqual(forced.status_code, 200)
            self.assertIn("CARTO_API=wrong-key-000000", self.env.read_text(encoding="utf-8"))

    def test_a_new_env_file_is_private_and_remove_deletes_the_key(self):
        with mock.patch("requests.get", side_effect=_carto(SECRET)):
            self.client.post("/api/local/connections/carto", json={"values": {"CARTO_API": SECRET}})
        if os.name != "nt":
            self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        reply = self.client.delete("/api/local/connections/carto")
        self.assertEqual(reply.status_code, 200)
        self.assertFalse(reply.json()["report"]["features"]["light_basemap"])
        self.assertNotIn("CARTO_API", os.environ)
        self.assertNotIn("CARTO_API", self.env.read_text(encoding="utf-8"))

    def test_values_that_could_break_the_env_file_are_refused(self):
        for bad in ("", "short", "has space in it", "line\nBREAK=1", 'quote"inside1', "hash#comment12"):
            reply = self.client.post("/api/local/connections/carto", json={"values": {"CARTO_API": bad}})
            self.assertEqual(reply.status_code, 400, bad)
        self.assertFalse(self.env.exists())

    def test_only_the_page_of_this_machine_may_change_keys(self):
        body = {"values": {"CARTO_API": SECRET}}
        with mock.patch("requests.get", side_effect=_carto(SECRET)):
            other_site = self.client.post("/api/local/connections/carto", json=body, headers={"Origin": "https://example.org"})
            other_port = self.client.post("/api/local/connections/carto", json=body, headers={"Origin": "http://127.0.0.1:9999"})
            rebound = self.client.post("/api/local/connections/carto", json=body, headers={"Host": "example.org:8200"})
            same_page = self.client.post("/api/local/connections/carto", json=body, headers={"Origin": "http://127.0.0.1:8200"})
            removal = self.client.delete("/api/local/connections/carto", headers={"Origin": "https://example.org"})
        self.assertEqual([other_site.status_code, other_port.status_code, rebound.status_code, removal.status_code], [403, 403, 403, 403])
        self.assertEqual(same_page.status_code, 200)

    def test_connections_without_a_key_and_unknown_ones_cannot_be_saved(self):
        self.assertEqual(self.client.post("/api/local/connections/chat_model", json={"values": {}}).status_code, 400)
        self.assertEqual(self.client.post("/api/local/connections/nope", json={"values": {}}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
