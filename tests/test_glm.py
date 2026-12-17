"""Local contract tests. No real credentials and no service calls."""
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from matkg import glm

REQUEST = ("Supervisor", "test", "return JSON", {"x": [1, 2]})
SECRET = "not-a-real-credential"


def reply(content='{"test":true}', model=glm.MODEL):
    return {"model": model, "usage": {"total_tokens": 22, "completion_tokens": 10, "prompt_tokens": 12},
            "choices": [{"finish_reason": "stop", "message": {"content": content}}]}


def failure(code):
    return urllib.error.HTTPError(glm.URL, code, "error", {},
                                  io.BytesIO(b'{"error":{"code":"1305","message":"not-a-real-credential"}}'))


class ClientTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "trace.jsonl"
        self.client = glm.Client("llm", key=SECRET, trace=self.path, retries=2)
        for target in ("matkg.glm._send", "matkg.glm.time.sleep"):
            m = patch(target)
            setattr(self, target.split(".")[-1], m.start())
            self.addCleanup(m.stop)

    def test_backoff_and_private_record(self):
        self._send.side_effect = [failure(429), reply("not json", glm.FALLBACKS[0]), reply(model=glm.FALLBACKS[0])]
        self.assertTrue(self.client.ask(*REQUEST)["test"])
        self.assertNotIn(SECRET, self.path.read_text(encoding="utf-8"))
        self.assertEqual([c["status"] for c in self.client.calls], ["error", "error", "ok"])
        stats = glm.usage(self.client.calls)
        self.assertEqual((stats["retries"], stats["tokens"], stats["usage_missing"]), (2, 44, 1))
        self.assertEqual(self.sleep.call_count, 2)

    def test_reject_credential_in_payload_and_response(self):
        with self.assertRaises(glm.ModelError):
            self.client.ask(*REQUEST[:3], {"q": SECRET})
        self._send.assert_not_called()
        self._send.return_value = reply(json.dumps({"message": SECRET}))
        with self.assertRaises(glm.ModelError):
            self.client.ask(*REQUEST)
        self.assertFalse(self.path.exists())

    def test_no_fallback_to_other_models(self):
        self._send.return_value = reply(model="different")
        with self.assertRaises(glm.ModelError):
            self.client.ask(*REQUEST)
        self.assertEqual(self._send.call_count, 1)
        self._send.side_effect = failure(401)
        with self.assertRaises(glm.ModelError):
            self.client.ask(*REQUEST)
        self.assertEqual(self._send.call_count, 2)

    def test_resume_and_strict_local_replay(self):
        self._send.return_value = reply()
        expected = self.client.ask(*REQUEST)
        replay = glm.Client("replay", fixture=self.path)
        self.assertEqual(replay.ask(*REQUEST), expected)
        self.assertEqual(glm.usage(replay.calls)["tokens"], 0)
        with self.assertRaises(glm.ModelError):
            replay.ask(*REQUEST, max_tokens=555)
        resume = glm.Client("llm", key=SECRET, resume=self.path)
        self.assertEqual(resume.ask(*REQUEST), expected)
        self.assertEqual(self._send.call_count, 1)
        resume.ask(*REQUEST, max_tokens=555)
        self.assertEqual(self._send.call_count, 2)
        rec = json.loads(self.path.read_text(encoding="utf-8"))
        rec["response"]["test"] = False
        self.path.write_text(json.dumps(rec), encoding="utf-8")
        with self.assertRaises(ValueError):
            glm.Client("replay", fixture=self.path)


    def test_busy_chain_same_key_with_replay(self):
        self._send.side_effect = [failure(429), failure(429), reply(model=glm.FALLBACKS[1])]
        result = self.client.ask(*REQUEST)
        requests = self._send.call_args_list
        self.assertEqual([args.args[0] for args in requests], [SECRET] * 3)
        self.assertEqual(tuple(args.args[1]["model"] for args in requests), glm.MODELS)
        self.assertEqual([r["attempt"] for r in self.client.calls], [1, 2, 3])
        self.assertEqual(self.client.calls[-1]["returned_model"], glm.FALLBACKS[1])
        replay = glm.Client("replay", fixture=self.path)
        self.assertEqual(replay.ask(*REQUEST), result)
        self.assertEqual(replay.calls[-1]["model"], glm.FALLBACKS[1])
        self.assertEqual(self._send.call_count, 3)

    def test_quota_or_auth_failure_does_not_change_models(self):
        for code, business in ((401, "1000"), (403, "1220"), (429, "1113"), (429, "1308")):
            self._send.reset_mock()
            self._send.side_effect = urllib.error.HTTPError(
                glm.URL, code, "error", {}, io.BytesIO(json.dumps({"error":{"code": business}}).encode()))
            with self.assertRaises(glm.ModelError):
                self.client.ask(*REQUEST)
            self.assertEqual(self._send.call_count, 1)

    def test_tampered_top_level_model_rejected(self):
        self._send.return_value = reply()
        self.client.ask(*REQUEST)
        row = json.loads(self.path.read_text(encoding="utf-8"))
        row["model"] = glm.FALLBACKS[0]
        self.path.write_text(json.dumps(row), encoding="utf-8")
        with self.assertRaises(ValueError):
            glm.Client("replay", fixture=self.path)

    def test_interactive_logs_have_no_request_or_response(self):
        self._send.return_value = reply('{"test":"client-specific-term"}')
        client = glm.Client("llm", key=SECRET, trace=self.path, private=True)
        result = client.ask("QueryPlanner", "q-abc", "role", {"question": "client-specific-term"})
        self.assertEqual(result["test"], "client-specific-term")
        self.assertNotIn("client-specific-term", str(client.calls) + self.path.read_text(encoding="utf-8"))
        self.assertEqual(client.calls[-1]["tokens"], 22)

    def test_rate_limit_keeps_primary_and_resets_after_failover(self):
        limit = urllib.error.HTTPError(glm.URL, 429, "error", {}, io.BytesIO(b'{"error":{"code":1302}}'))
        self._send.side_effect = [limit, failure(503), reply(model=glm.FALLBACKS[0]), reply()]
        self.client.ask(*REQUEST)
        self.client.ask(*REQUEST)
        self.assertEqual([r["model"] for r in self.client.calls],
                         [glm.MODEL, glm.MODEL, glm.FALLBACKS[0], glm.MODEL])

    def test_standalone_probe_is_one_call_and_whitelisted(self):
        with self.assertRaises(ValueError):
            glm.Client("llm", key=SECRET, probe_model="other-model")
        client = glm.Client("llm", key=SECRET, probe_model=glm.FALLBACKS[1])
        with self.assertRaises(ValueError):
            client.ask(*REQUEST)
        self._send.side_effect = failure(429)
        with self.assertRaises(glm.ModelError):
            client.ask("GLMExtractAgent", *REQUEST[1:])
        self._send.assert_called_once()
        self.assertEqual(client.calls[0]["model"], glm.FALLBACKS[1])

    def test_targeted_probe_retries_only_selected_model(self):
        backup = glm.FALLBACKS[1]
        client = glm.Client("llm", key=SECRET, probe_model=backup, retries=2)
        self._send.side_effect = [failure(429), reply(model=backup)]
        client.ask("GLMExtractAgent", *REQUEST[1:])
        self.assertEqual([r["model"] for r in client.calls], [backup, backup])
