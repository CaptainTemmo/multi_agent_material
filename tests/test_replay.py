"""Real recorded rounds must replay without credentials, network calls or cache dependencies."""
import json
import unittest
from unittest.mock import patch

from matkg import db, experiment, glm, workflow
from matkg.benchmark import gold_sources
from tools.audit_glm import audit

REPORTS = db.ROOT / "reports"


class ReplayTests(unittest.TestCase):
    def test_frozen_experiment(self):
        reference = db.load(REPORTS / "glm-evaluation.json")
        conn = db.connect(":memory:")
        self.addCleanup(conn.close)
        with patch("matkg.glm._send", side_effect=AssertionError("offline")), \
                patch("matkg.glm.credential", side_effect=AssertionError("offline")):
            client = glm.Client("replay")
            v = workflow.run(conn, client)
            experiment.evaluate(conn, v, client)
            rows = db.facts(conn, v)
            summary = experiment.summary(conn, v)
        self.assertEqual(set(glm.ROLES), {r["role"] for r in client.calls})
        self.assertTrue(all(r["cached"] and r["tokens"] == 0 for r in client.calls))
        self.assertEqual(rows, db.load(REPORTS / "glm-facts.json"))
        self.assertEqual(len(db.papers(conn, v)), 100)
        self.assertEqual(len({r["paper"] for r in rows}), 10)
        self.assertEqual(summary["planner_routes"], reference["planner_routes"])
        for group in ("planner_bench", "planner_examples"):
            def stable(result):
                return [{k: val for k, val in r.items() if k != "elapsed_ms"} for r in result[group]]
            self.assertEqual(stable(summary), stable(reference))
        truth = gold_sources()
        for r in rows:
            expected = truth[r["id"]]
            for k in ("value", "unit", "raw"):
                self.assertEqual(r[k], expected[k])
        blocked, = db.records(conn, "SELECT payload FROM events WHERE status='blocked'")
        attempt = json.loads(blocked["payload"])
        self.assertEqual(attempt["before"], attempt["after"])

    def test_origin_and_usage_of_every_reused_reply(self):
        info = audit(REPORTS)
        self.assertEqual(info, db.load(REPORTS / "glm-attempts.json"))
        self.assertGreater(info["per_model"][glm.FALLBACKS[0]]["ok"], 0)
        self.assertIn("HTTP 429 / 1305", info["all_online"]["errors"])
        self.assertEqual(info["first_pass_audit"]["total"], 25)
        self.assertEqual(info["papers_published"], 10)
        self.assertEqual(set(info["per_model"]), set(glm.MODELS))

    def test_fallback_is_not_credited_to_the_model(self):
        rows = [dict(steps=[s], ok=True) for s in (
            "GLM 查询规划 · facts", "规则回退 · 完整", "GLM 查询规划 · 超出支持范围，保守拒答", "保守拒答")]
        self.assertEqual([s["correct"] for s in experiment.routes(rows).values()], [1, 1, 2])
