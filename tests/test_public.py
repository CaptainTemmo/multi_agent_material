"""Offline publication checks using synthetic credentials only."""
import getpass
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from matkg import db, glm
from matkg.privacy import contains_credential
from tools.check_public import private_path
from tools.package import ALLOW, PUBLIC_REPORTS, public_files


class PublicationTests(unittest.TestCase):
    def test_default_paths_outside_source_tree(self):
        self.assertFalse(db.BUILD.resolve().is_relative_to(db.ROOT))
        self.assertTrue(db.DB.is_relative_to(db.BUILD))

    def test_release_includes_ignore_rules_and_public_traces(self):
        files = public_files(db.ROOT)
        self.assertIn(db.ROOT / ".gitignore", files)
        for name in ("glm-calls.jsonl", "events.jsonl"):
            self.assertIn(db.ROOT / "reports" / name, files)

    def test_secret_patterns(self):
        token = "b" * 32 + "." + "C" * 16
        for value in [token, "密钥" + token, "Bearer " + "a" * 24,
                      "ZHIPUAI_API_KEY=" + "a" * 24]:
            self.assertTrue(contains_credential(value))
            self.assertTrue(contains_credential(value.encode()))
        self.assertFalse(contains_credential("a" * 64))
        self.assertTrue(private_path(Path("reports/glm-queries.jsonl")))
        self.assertTrue(private_path(Path("subdir/.env.local")))

    def test_credentials_are_read_only_when_needed_and_never_echoed(self):
        with patch.dict(os.environ, {"ZHIPUAI_API_KEY": "provided"}), patch("getpass.getpass") as prompt:
            prompt.side_effect = ["first", "second"]
            self.assertEqual(glm.credential(), "first")
            self.assertEqual(glm.credential(), "second")
            self.assertEqual(prompt.call_count, 2)
            prompt.side_effect = getpass.GetPassWarning("unsafe")
            with self.assertRaisesRegex(ValueError, "无法隐藏输入"):
                glm.credential()

    def test_unlisted_reports_hidden_files_and_keys_stay_out(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in (*ALLOW, "reports"):
                (root / folder).mkdir()
            for name in ("README.md", "demo.py", ".gitignore"):
                (root / name).touch()
            for name in PUBLIC_REPORTS | {"personal.json", "glm-queries.jsonl"}:
                (root / "reports" / name).touch()
            (root / "data" / ".env.json").touch()
            files = public_files(root)
            self.assertEqual(len(files), len(PUBLIC_REPORTS) + 3)
            (root / "reports" / "glm-history.jsonl").write_text("a"*32 + "." + "X"*16)
            with self.assertRaises(ValueError):
                public_files(root)

    def test_unrelated_provider_key_in_response_is_blocked_before_logging(self):
        candidate = "c" * 32 + "." + "X" * 16
        client = glm.Client("llm", key="synthetic-secret")
        with self.assertRaises(glm.ModelError):
            client._record({"response": {"quote": candidate}})
        self.assertEqual(client.calls, [])
