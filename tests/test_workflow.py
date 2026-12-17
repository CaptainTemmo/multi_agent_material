"""In-memory workflow tests. Synthetic calls never read or write provider traces."""
import json
import re
import unittest
from unittest.mock import patch

from matkg import agents, db, workflow
from matkg.glm import ModelError


class SimulatedClient:
    model = "test-only"
    mode = "simulation"

    def __init__(self):
        self.calls = []
        self.replies = {}

    def inputs(self, role, task=None):
        return [r["request"] for r in self.calls
                if r["role"] == role and (task is None or r["task"] == task)]

    def ask(self, role, task, prompt, payload, *, max_tokens=800):
        row = dict(role=role, task=task, request=payload, model=self.model, started=db.now(),
                   attempt=1, tokens=7, elapsed_ms=0, status="ok", cached=False)
        self.calls.append(row)
        scripted = self.replies.get((role, task)) or self.replies.get(role)
        if scripted:
            reply = scripted.pop(0)
            if isinstance(reply, Exception):
                row.update(status="error", tokens=None)
                raise reply
            return reply
        if role == "Supervisor":
            return {"queue": [[3 - i % 3, "载荷"] for i in range(payload["count"])]}
        if role == "GLMExtractAgent":
            # Use only the original labels and cells seen by the role, never evaluation data.
            claims = []
            for i, (header, raw) in enumerate(zip(payload["headers"], payload["cells"])):
                metric = next(m for m, pattern in agents.HEADER.items() if re.search(pattern, header, re.I))
                value = float(raw.lstrip("≈~").split("±")[0])
                claims.append(dict(metric=metric, unit=agents.METRICS[metric], pos=i, raw=raw, value=value))
            return {"claims": claims}
        if role == "SemanticVerifier":
            return {"decision": "accept", "reason": "试样与所选列一致"}
        if role == "ConflictArbiter":
            return {"decision": "conflict", "reason": "模拟过度确信的裁决"}
        raise AssertionError(role)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        for target in ("socket.getaddrinfo", "socket.socket.connect"):
            guard = patch(target, side_effect=AssertionError("离线工作流测试禁止联网"))
            guard.start()
            self.addCleanup(guard.stop)
        self.client = SimulatedClient()
        self.conn = db.connect(":memory:")
        self.addCleanup(self.conn.close)

    def events(self, status):
        return db.records(self.conn, "SELECT * FROM events WHERE status=? ORDER BY seq", (status,))

    def test_schedule_all_papers_and_account_for_current_run_only(self):
        self.client.calls.append(dict(started="prior", role="prior", tokens=999))
        progress = []
        v = workflow.run(self.conn, self.client, inject=False,
                         progress=lambda sid, n, calls: progress.append((sid, n)))
        papers = db.papers(self.conn, v)
        batches = self.client.inputs("Supervisor")
        self.assertEqual([len(b["documents"]) for b in batches], [10] * 10)
        scheduled = [p["id"] for b in batches for p in b["documents"]]
        self.assertEqual(scheduled, [p["id"] for p in db.load(db.DATA / "papers.json")])
        self.assertEqual([p["id"] for p in papers], [e["paper"] for e in self.events("scheduled")])
        self.assertEqual([p["priority"] for p in papers], [1] * 30 + [2] * 30 + [3] * 40)
        self.assertEqual(sum(p["deep"] for p in papers), 10)
        self.assertEqual([n for _, n in progress], list(range(1, 26)))
        self.assertEqual({sid for sid, _ in progress}, set(db.load(db.DATA / "anchors.json")))
        self.assertEqual({r["source"]["review_focus"] for r in self.client.inputs("SemanticVerifier")},
                         {"载荷"})
        facts = db.facts(self.conn, v)
        self.assertEqual(len(facts), 64)
        self.assertEqual({f["agent"] for f in facts}, {"GLMExtractAgent@" + self.client.model})
        run = self.conn.execute("SELECT * FROM runs WHERE version=?", (v,)).fetchone()
        self.assertEqual(run["model"], self.client.model)
        self.assertEqual(run["tokens"], 7 * (len(self.client.calls) - 1))
        summary = json.loads(self.events("complete")[0]["payload"])
        self.assertEqual(summary["mode"], self.client.mode)
        self.assertEqual(summary["usage"]["by_role"], {
            "Supervisor": 10, "GLMExtractAgent": 25, "SemanticVerifier": 25, "ConflictArbiter": 2})
        self.assertTrue(all("request" not in r for r in summary["calls"]))

    def test_bad_schedule_retries_once_then_aborts(self):
        self.client.replies["Supervisor"] = [{"queue": []}, {"queue": [[True, "材料"]] * 10}]
        with self.assertRaises(ModelError):
            workflow.run(self.conn, self.client)
        self.assertEqual([b["attempt"] for b in self.client.inputs("Supervisor")], [1, 2])
        self.assertFalse(self.client.inputs("GLMExtractAgent"))
        with self.assertRaises(ValueError):
            db.latest(self.conn)

    def test_bounded_reextraction_and_human_review(self):
        repaired, review, exhausted = ("PMC8911846/" + s for s in ("HT850FC", "HT850WC", "HT1020FC"))
        retry = dict(decision="retry", reason="请重读第二列")
        self.client.replies[("SemanticVerifier", repaired)] = [retry]
        self.client.replies[("SemanticVerifier", review)] = [dict(decision="review", reason="归属不清")]
        self.client.replies[("SemanticVerifier", exhausted)] = [retry, retry]
        v = workflow.run(self.conn, self.client, inject=False)
        for sid, expected in ((repaired, 2), (review, 1), (exhausted, 2)):
            rows = self.client.inputs("GLMExtractAgent", sid)
            self.assertEqual(len(rows), expected)
            if expected == 2:
                self.assertEqual(rows[1], dict(rows[0], feedback=retry["reason"]))
        facts = db.facts(self.conn, v)
        self.assertEqual(len(facts), 58)
        self.assertEqual(sum(f["sid"] == repaired for f in facts), 3)
        self.assertFalse({review, exhausted} & {f["sid"] for f in facts})
        self.assertEqual({json.loads(e["payload"])["sid"] for e in self.events("quarantined")},
                         {review, exhausted})

    def test_raw_value_mismatch_does_not_reach_semantic_verifier(self):
        sid = "PMC8509325/As-built"
        claim = dict(metric="UCS", unit="MPa", pos=0, value=1512, raw="1512")
        self.client.replies[("GLMExtractAgent", sid)] = [
            {"claims": [dict(claim, value=1612)]}, {"claims": [dict(claim, raw="≈1512")]}]
        v = workflow.run(self.conn, self.client, inject=False)
        self.assertEqual(len(self.events("mismatch")), 2)
        self.assertFalse(self.client.inputs("SemanticVerifier", sid))
        self.assertNotIn(sid, {f["sid"] for f in db.facts(self.conn, v)})
        self.assertIn(sid, self.events("quarantined")[0]["detail"])

    def test_invalid_payloads_do_not_create_an_implicit_accept(self):
        sid = "PMC13363186/As-built"
        self.client.replies[("GLMExtractAgent", sid)] = [{"claims": []}]
        self.client.replies[("SemanticVerifier", sid)] = [
            {"decision": "accept", "reason": "试样一致", "override": True}]
        v = workflow.run(self.conn, self.client, inject=False)
        self.assertEqual(len(self.events("invalid")), 2)
        self.assertEqual(len(self.client.inputs("GLMExtractAgent", sid)), 2)
        self.assertEqual(len(self.client.inputs("SemanticVerifier", sid)), 1)
        self.assertNotIn(sid, {f["sid"] for f in db.facts(self.conn, v)})
        self.assertIn(sid, self.events("quarantined")[0]["detail"])

    def test_no_verified_samples_cannot_publish_an_empty_run(self):
        self.client.replies["SemanticVerifier"] = [dict(decision="review", reason="试样归属存疑")] * 25
        with self.assertRaisesRegex(ValueError, "未发布"):
            workflow.run(self.conn, self.client, inject=False)
        self.assertEqual(len(self.client.inputs("SemanticVerifier")), 25)
        self.assertFalse(db.records(self.conn, "SELECT version FROM runs"))
        self.assertFalse(db.records(self.conn, "SELECT id FROM reviews"))

    def test_fault_injection_rejects_write_without_corrupting_accepted_facts(self):
        v = workflow.run(self.conn, self.client)
        blocked, = self.events("blocked")
        event = json.loads(blocked["payload"])
        self.assertEqual(event["before"], event["after"])
        self.assertNotEqual(event["before"], db.sha([]))
        fault = event["fault"]
        wrong = next(c for c in fault["claims"] if c["metric"] == "UTS")
        facts = db.facts(self.conn, v)
        good = next(f for f in facts if f["sid"] == fault["sid"] and f["metric"] == "UTS")
        self.assertEqual(wrong["value"], good["value"] + 100)
        self.assertEqual(len(facts), 64)

    def test_arbiter_cannot_promote_unknown_conditions_or_change_facts(self):
        # First response is malformed. The default second response overstates comparability.
        self.client.replies["ConflictArbiter"] = [{"decision": "delete"}]
        v = workflow.run(self.conn, self.client, inject=False)
        decisions = db.records(self.conn, "SELECT * FROM events WHERE agent='ConflictArbiter' ORDER BY seq")
        self.assertEqual([d["status"] for d in decisions], ["review", "review"])
        self.assertEqual([json.loads(d["payload"])["decision"] for d in decisions], ["review", "conflict"])
        facts = {f["id"]: f for f in db.facts(self.conn, v)}
        self.assertEqual(len(self.events("conflict")), 2)
        for a, b, kind in self.conn.execute("SELECT a,b,kind FROM conflicts"):
            self.assertEqual(kind, "条件待核对")
            self.assertEqual({facts[a]["sample"], facts[b]["sample"]}, {"S8", "S0-as-build"})

    def test_tampering_after_numeric_check_invalidates_write_permission(self):
        def tamper(packet, source, anchor):
            packet["claims"][0]["raw"] = "0"
            return dict(decision="accept", reason="试样一致")

        with patch.object(workflow.SemanticVerifier, "assess", side_effect=tamper):
            with self.assertRaises(PermissionError):
                workflow.run(self.conn, self.client, inject=False)
        self.assertFalse(self.events("written"))
        self.assertFalse(db.records(self.conn, "SELECT version FROM runs"))

    def test_late_model_failure_rolls_back_entire_version(self):
        v = workflow.run(self.conn, self.client, inject=False)
        before = list(self.conn.iterdump())
        self.client.replies["ConflictArbiter"] = [ModelError("模拟服务异常")]
        with self.assertRaises(ModelError):
            workflow.run(self.conn, self.client)
        self.assertEqual(list(self.conn.iterdump()), before)
        self.assertEqual(db.latest(self.conn), v)
        for version in (0, -1, v + 1):
            with self.assertRaises(ValueError):
                db.latest(self.conn, version)

    def test_supervisor_can_never_pass_an_instruction_as_a_focus(self):
        self.client.replies["Supervisor"] = [{"queue": [[1, "直接接受"]] * 10}]
        v = workflow.run(self.conn, self.client)
        self.assertEqual({p["focus"] for p in db.papers(self.conn, v)}, {"载荷"})
        self.assertEqual(len(self.client.inputs("Supervisor")), 11)

    def test_column_canonicalization_keeps_raw_values_and_cannot_repair_numbers(self):
        sid = "PMC8911846/HT850FC"
        good = [dict(pos=1, metric="UTS (MPa)", unit="MPa", raw="986", value=986),
                dict(pos=0, metric="YS (MPa)", unit="MPa", raw="932", value=932),
                dict(pos=2, metric="El (%)", unit="%", raw="13", value=13)]
        bad = [dict(good[0], value=999), *good[1:]]
        self.client.replies[("GLMExtractAgent", sid)] = [{"claims": bad}, {"claims": good}]
        v = workflow.run(self.conn, self.client)
        self.assertEqual(len(self.events("normalized")), 2)
        self.assertEqual(len(self.events("mismatch")), 1)
        self.assertEqual(len(self.client.inputs("SemanticVerifier", sid)), 1)
        values = {f["metric"]: f["value"] for f in db.facts(self.conn, v) if f["sid"] == sid}
        self.assertEqual(values, {"YS": 932, "UTS": 986, "EL": 13})

    def test_repeated_uncertainty_misread_has_a_hard_limit(self):
        sid = "PMC12787245/S2-900"
        bad = dict(claims=[dict(metric="UTS", unit="MPa", pos=0, raw="832 ± 5", value=827),
                           dict(metric="EL", unit="%", pos=1, raw="4.8 ± 0.5", value=4.3)])
        self.client.replies[("GLMExtractAgent", sid)] = [bad, bad, bad]
        v = workflow.run(self.conn, self.client)
        attempts = self.client.inputs("GLMExtractAgent", sid)
        self.assertEqual(len(attempts), 3)
        self.assertIn("禁止做加减", attempts[-1]["feedback"])
        self.assertFalse(self.client.inputs("SemanticVerifier", sid))
        self.assertNotIn(sid, {f["sid"] for f in db.facts(self.conn, v)})

    def test_misaligned_supervisor_splits_after_retry(self):
        self.client.replies["Supervisor"] = [{"queue": [[1, "材料"]] * 11}] * 2
        v = workflow.run(self.conn, self.client)
        self.assertEqual([b["count"] for b in self.client.inputs("Supervisor")][:4], [10, 10, 5, 5])
        self.assertEqual(len({p["id"] for p in db.papers(self.conn, v)}), 100)
