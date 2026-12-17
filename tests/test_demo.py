"""Offline acceptance tests against the frozen papers, with isolated snapshots."""

import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import demo
from matkg import agents, db
from matkg.benchmark import benchmark, judge
from matkg.query import EMPTY, QueryAgent


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Guard builds, queries and both retrieval paths against network access.
        for target in ("socket.getaddrinfo", "socket.socket.connect"):
            guard = patch(target, side_effect=AssertionError("离线验收禁止联网"))
            guard.start()
            cls.addClassCleanup(guard.stop)
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.path = Path(directory.name) / "demo.sqlite"
        cls.conn = db.connect(cls.path)
        cls.addClassCleanup(cls.conn.close)
        cls.clean = agents.run(cls.conn, inject=False)
        cls.injected = agents.run(cls.conn, inject=True)

    def ask(self, question):
        return QueryAgent(self.conn, self.injected).ask(question)

    def test_catalog_and_abstract_index(self):
        papers = db.papers(self.conn, self.clean)
        self.assertEqual(len(papers), 100)
        self.assertEqual(len({p["doi"].lower() for p in papers}), 100)
        ids = {p["id"] for p in papers}
        self.assertEqual(len(ids), 100)
        with (db.DATA / "catalog.csv").open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 100)
        self.assertEqual({r["PMCID"] for r in rows}, ids)
        for p in papers:
            with self.subTest(paper=p["id"]):
                self.assertRegex(p["abstract_sha256"], r"^[a-f0-9]{64}$")
                self.assertTrue(p["cues"])
                self.assertIn("LPBF", p["process"])
                self.assertEqual(p["material"], "Ti-6Al-4V")
                self.assertIn(p["table"], {"是", "否", "未知"})
                self.assertIn(p["difficulty"], {"高", "中", "低"})
                keys = ("title", "year", "type", "url", "structure", "property", "table_basis")
                self.assertTrue(all(p[k] for k in keys))
        result = self.ask("哪些文献摘要同时提到疲劳和热处理？")
        expected = {p["id"] for p in papers if "疲劳" in p["property"] and "热处理" in p["process"]}
        self.assertEqual(set(result["papers"]), expected)
        self.assertEqual(result["facts"], [])  # Mentions are not measurements.

    def test_deep_coverage_and_provenance(self):
        papers = {p["id"] for p in db.papers(self.conn, self.clean) if p["deep"]}
        facts = db.facts(self.conn, self.clean)
        anchors = db.load(db.DATA / "anchors.json")
        self.assertGreaterEqual(len(papers), 10)
        self.assertEqual({f["paper"] for f in facts}, papers)
        self.assertEqual({f["sid"] for f in facts}, set(anchors))
        self.assertEqual(len(facts), sum(len(a["cells"]) for a in anchors.values()))
        for f in facts:
            with self.subTest(fact=f["id"]):
                self.assertEqual(f["status"], "verified")
                self.assertEqual(f["unit"], agents.METRICS[f["metric"]])
                self.assertTrue(0 < f["confidence"] <= 1)
                self.assertTrue(all(f[k] for k in ("process", "structure", "condition", "agent")))
                self.assertIn(anchors[f["sid"]]["location"], f["evidence"][-1]["location"])
                self.assertTrue(all(e["location"] and e["quote"] for e in f["evidence"]))
        for pid in papers:
            metric = next(f["metric"] for f in facts if f["paper"] == pid)
            self.assertEqual(self.ask(f"{pid} 的 {metric} 是多少？")["papers"], [pid])

    def test_snapshot_digest_catches_modified_input(self):
        load = db.load

        def tamper(path):
            obj = load(path)
            if path.name == "part_a.json":
                obj[0]["row"]["cells"][0] = "999"
            return obj

        with patch.object(db, "load", side_effect=tamper), self.assertRaises(ValueError):
            agents.sources()

    def test_verifier_and_writer_bind_version_candidate_source_and_anchor(self):
        _, packets, anchors, _ = agents.sources()
        src = next(p for p in packets if p["sample"] == "HT850FC")
        sid = src["pmc"] + "/" + src["sample"]
        anchor = anchors[sid]
        proposal = agents.ExtractAgent.propose(sid, src)
        key = b"test-only"
        verifier = agents.VerifyAgent(key, self.clean, lambda _: (src, anchor))
        verdict = verifier.check(proposal)
        self.assertFalse(verdict.reason)
        writer = agents.WriteAgent(self.conn, key, self.clean)
        for field, value in (("value", 933), ("unit", "GPa"), ("pos", 1), ("raw", "999")):
            changed = deepcopy(proposal)
            changed["claims"][0][field] = value
            self.assertTrue(verifier.check(changed).reason)
            with self.assertRaises(PermissionError):
                writer.commit(changed, verdict, src, anchor)
        for p, source, a in (
            (proposal, {**src, "process": "错误工艺"}, anchor),
            (proposal, src, {**anchor, "location": "错误证据"}),
        ):
            with self.assertRaises(PermissionError):
                writer.commit(p, verdict, source, a)
        with self.assertRaises(PermissionError):
            writer.commit(proposal, agents.Verdict(""), src, anchor)
        with self.assertRaises(PermissionError):
            agents.WriteAgent(self.conn, key, self.injected).commit(proposal, verdict, src, anchor)

    def test_injection_logged_and_knowledge_unchanged(self):
        blocked = db.records(self.conn, "SELECT * FROM events WHERE status='blocked'")
        self.assertEqual([e["version"] for e in blocked], [self.injected])
        payload = json.loads(blocked[0]["payload"])
        self.assertEqual(payload["before"], payload["after"])
        self.assertNotEqual(payload["before"], db.sha([]))
        fault = payload["fault"]
        bad = next(c for c in fault["claims"] if c["metric"] == "UTS")
        facts = db.facts(self.conn, self.injected)
        good = next(f for f in facts if f["sid"] == fault["sid"] and f["metric"] == "UTS")
        self.assertAlmostEqual(bad["value"] - good["value"], 100)
        self.assertEqual([{**f, "version": self.clean} for f in facts], db.facts(self.conn, self.clean))
        self.assertEqual(db.latest(self.conn), self.injected)
        with self.assertRaises(ValueError):
            db.latest(self.conn, self.injected + 1)

    def test_failure_rolls_back_unpublished_snapshot(self):
        # Fail after the first paper has already been parsed and saved.
        papers, packets, anchors, digest = agents.sources()
        papers[-1]["cues"] = []
        before = db.latest(self.conn)
        with patch.object(agents, "sources", return_value=(papers, packets, anchors, digest)):
            with self.assertRaises(ValueError):
                agents.run(self.conn, inject=False)
        self.assertEqual(db.latest(self.conn), before)
        self.assertEqual(db.papers(self.conn, before + 1), [])
        self.assertEqual(db.facts(self.conn, before + 1), [])

    def test_review_permissions_transitions_and_history(self):
        # Work on a private copy so the audit trail does not depend on test order.
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.row_factory = sqlite3.Row
            self.conn.backup(conn)
            ticket = conn.execute("SELECT r.id FROM reviews r JOIN events e ON e.seq=r.event "
                                  "WHERE e.status='blocked'").fetchone()[0]
            with self.assertRaises(PermissionError):
                db.review(conn, ticket, "reject", "不允许读者写入", "reader")
            for action, note in (("approve", "不得直接发布"), ("reject", " "), ("reopen", "顺序错误")):
                with self.assertRaises(ValueError):
                    db.review(conn, ticket, action, note, "reviewer")
            for action, status in (("reject", "rejected"), ("reopen", "pending")):
                db.review(conn, ticket, action, "复核测试", "reviewer")
                row = conn.execute("SELECT status FROM reviews WHERE id=?", (ticket,)).fetchone()
                self.assertEqual(row[0], status)
            logs = conn.execute("SELECT version,status FROM events WHERE agent='reviewer' ORDER BY seq")
            self.assertEqual([tuple(e) for e in logs], [(self.injected, "reject"), (self.injected, "reopen")])
            for v in (self.clean, self.injected):
                self.assertEqual(db.facts(conn, v), db.facts(self.conn, v))
        with closing(db.connect(self.path, readonly=True)) as reader:
            with self.assertRaises(sqlite3.OperationalError):
                reader.execute("UPDATE facts SET value=1")

    def test_multihop_and_no_cross_sample_join(self):
        q = "多步热处理三态组织 UTS ≥ 1080 MPa 且延伸率 ≥ 15%"
        actual = {(f["sample"], f["metric"]): f["value"] for f in self.ask(q)["facts"]}
        self.assertEqual(actual, {("HLT-H", "UTS"): 1089, ("HLT-H", "EL"): 18.5,
                                  ("HLT-V", "UTS"): 1092, ("HLT-V", "EL"): 15.8})
        # UTS passes only for the vertical state, elongation only for the horizontal.
        self.assertFalse(self.ask("PMC10648098 三态组织 UTS ≥ 1090 MPa 且延伸率 ≥ 18%")["facts"])

    def test_refusal_and_conflict_evidence(self):
        for q in ("PMC8875346 950 °C 退火的屈服强度", "PMC8509325 的抗拉强度", "UTS ≥ 3 GPa",
                  "PMC8911846 的疲劳寿命", "PMC00000000 的 UTS"):
            with self.subTest(question=q):
                result = self.ask(q)
                self.assertEqual(result["answer"], EMPTY)
                self.assertFalse(result["facts"])
        result = self.ask("哪些原始态抗拉强度存在跨文献差异？")
        self.assertIn("条件待核对", result["answer"])
        pairs = {(r["paper"], r["value"]) for r in result["facts"]}
        self.assertTrue({("PMC11433528", 805), ("PMC12787245", 914)} <= pairs)

    def test_paired_evaluation_and_report(self):
        first = benchmark(self.conn, self.injected, repeats=1)
        with redirect_stdout(io.StringIO()):
            demo.report(self.conn, self.injected, self.path.parent)
        saved = db.load(self.path.parent / "evaluation.json")
        self.assertEqual(db.dump(first["bench"]), db.dump(saved["bench"]))
        self.assertGreaterEqual(len({r["question"] for r in saved["bench"]}), 10)
        self.assertEqual(saved["run"]["tokens"], 0)
        for r in saved["bench"]:
            self.assertTrue(r["reason"])
            winner = "平局" if r["kg_ok"] == r["rag_ok"] else "知识体" if r["kg_ok"] else "RAG"
            self.assertEqual(r["winner"], winner)
        self.assertGreaterEqual(len(db.load(self.path.parent / "examples.json")), 5)
        events = (self.path.parent / "events.jsonl").read_text(encoding="utf-8")
        roles = {json.loads(line)["agent"] for line in events.splitlines()}
        self.assertTrue({"ParseAgent", "ExtractAgent", "VerifyAgent", "WriteAgent"} <= roles)

    def test_judge_rejects_correct_number_with_wrong_provenance(self):
        result = self.ask("PMC8911846 HT850FC 的抗拉强度")
        key = "PMC8911846/HT850FC/UTS"
        self.assertEqual([f["id"] for f in result["facts"]], [key])
        truth = {key: {"value": 986, "raw": "986", "location": "表 3 第 2 行"}}
        self.assertTrue(judge(result, {key: "986"}, truth)[0])
        result["facts"][0]["evidence"][-1]["location"] = "表 3 第 3 行"
        self.assertFalse(judge(result, {key: "986"}, truth)[0])
