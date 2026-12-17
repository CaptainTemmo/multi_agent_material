"""Retrieval and scoring must not benefit from, or lose, samples accepted by the KG."""
import json
import unittest
from unittest.mock import patch

from matkg import agents, db, workflow, query
from matkg.benchmark import ExtractiveRAG, benchmark, gold_sources
from tests.test_workflow import SimulatedClient


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        for target in ("socket.getaddrinfo", "socket.socket.connect"):
            guard = patch(target, side_effect=AssertionError("离线评测禁止联网"))
            guard.start()
            self.addCleanup(guard.stop)
        self.conn = db.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.reference = db.load(db.ROOT / "reports" / "evaluation.json")

    def test_complete_rule_run_matches_all_published_cases(self):
        v = agents.run(self.conn)
        result = benchmark(self.conn, v, repeats=1)
        self.assertEqual(len(db.facts(self.conn, v)), 64)
        self.assertEqual(json.loads(db.dump(result["bench"])), self.reference["bench"])
        self.assertEqual(result["baseline_correct_by_k"], self.reference["baseline_correct_by_k"])
        for key, value in self.reference["metrics"].items():
            if key != "查询 p95":
                self.assertEqual(result["metrics"][key], value)

    def test_quarantine_does_not_change_corpus_gold_or_baseline_answers(self):
        client = SimulatedClient()
        sid = "PMC8911846/HT850FC"
        client.replies[("SemanticVerifier", sid)] = [
            {"decision": "review", "reason": "模拟试样归属待核查"}]
        v = workflow.run(self.conn, client, inject=False)
        facts = db.facts(self.conn, v)
        self.assertEqual(len(facts), 61)
        self.assertNotIn(sid, {f["sid"] for f in facts})
        self.assertFalse(query.QueryAgent(self.conn, v).ask("PMC8911846 HT850FC 的抗拉强度是多少？")["facts"])
        docs = ExtractiveRAG(self.conn, v).docs
        self.assertEqual(len(docs), 125)
        self.assertIn(sid, {key for key, _, _ in docs})
        result = benchmark(self.conn, v, repeats=1)
        self.assertEqual(result["baseline_correct_by_k"], self.reference["baseline_correct_by_k"])
        for actual, expected in zip(json.loads(db.dump(result["bench"])), self.reference["bench"], strict=True):
            with self.subTest(question=expected["question"]):
                for key in ("question", "gold", "rag", "rag_ok", "rag_refs", "retrieved"):
                    self.assertEqual(actual[key], expected[key])
                if sid + "/UTS" in expected["gold"]:
                    self.assertFalse(actual["kg_ok"])
                    self.assertEqual(actual["winner"], "RAG")

    def test_gold_uses_independent_cells_even_when_extraction_is_unavailable(self):
        with patch.object(agents.ExtractAgent, "propose", side_effect=AssertionError("评分不得依赖答题器")):
            truth = gold_sources()
        self.assertEqual(len(truth), 64)
        self.assertEqual(truth["PMC8911846/HT850FC/UTS"]["value"], 986)
        self.assertEqual(truth["PMC13363186/As-built/EL"]["raw"], "≈4.5")
        self.assertEqual(truth["PMC10648098/AF-V/YS"]["raw"], "1400 ± 8")
        self.assertIn("表 3 第 2 行", truth["PMC8911846/HT850FC/UTS"]["location"])

    def test_rejects_comparison_with_different_corpus(self):
        v = agents.run(self.conn, inject=False)
        self.conn.execute("UPDATE runs SET digest='other' WHERE version=?", (v,))
        with self.assertRaisesRegex(ValueError, "冻结语料"):
            benchmark(self.conn, v, repeats=1)
