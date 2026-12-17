"""Exercise model contracts without credentials, HTTP calls or live model assumptions."""
import unittest
from copy import deepcopy
from unittest.mock import Mock

from matkg.agents import VerifyAgent, sources
from matkg.roles import ConflictArbiter, GLMExtractAgent, SemanticVerifier


class ModelRolesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, samples, anchors, _ = sources()
        cls.sid = "PMC13363186/As-built"
        cls.source = next(s for s in samples if s["pmc"] + "/" + s["sample"] == cls.sid)
        cls.anchor = anchors[cls.sid]

    def setUp(self):
        self.client = Mock(spec=["ask"])
        self.extract = GLMExtractAgent(self.client)
        self.claims = [
            dict(metric="Hardness", unit="HV", value=358, raw="358 ± 4", pos=0),
            dict(metric="UTS", unit="MPa", value=1134, raw="≈1134", pos=1),
            dict(metric="EL", unit="%", value=4.5, raw="≈4.5", pos=2),
        ]
        self.client.ask.return_value = {"claims": self.claims}

    def test_extract_uses_original_labels_and_preserves_reported_values(self):
        src = dict(self.source, row={"headers": ["forbidden"], "cells": ["wrong"]})
        packet = self.extract.propose(self.sid, src, self.anchor)
        self.client.ask.assert_called_once()
        role, task, _, data = self.client.ask.call_args.args
        self.assertEqual((role, task), ("GLMExtractAgent", self.sid))
        self.assertEqual(data, dict(self.anchor, sample=self.sid, feedback=""))
        self.assertEqual(packet["claims"], self.claims)
        self.assertNotIn("row", packet)
        gate = VerifyAgent(b"offline", 1, lambda _: (self.source, self.anchor))
        self.assertFalse(gate.check(packet).reason)

    def test_no_silent_correction_or_implicit_retry(self):
        wrong = deepcopy(self.claims)
        wrong[1]["value"] = 1000
        wrong[0]["raw"] = "358\u202f±\u202f4"
        self.client.ask.side_effect = [{"claims": wrong}, {"claims": self.claims}]
        packet = self.extract.propose(self.sid, self.source, self.anchor)
        self.assertEqual(packet["claims"], wrong)
        gate = VerifyAgent(b"offline", 1, lambda _: (self.source, self.anchor))
        self.assertTrue(gate.check(packet).reason)
        corrected = self.extract.propose(self.sid, self.source, self.anchor, "重读第二列")
        self.assertFalse(gate.check(corrected).reason)
        first, second = self.client.ask.call_args_list
        self.assertEqual(first.args[2], second.args[2])
        self.assertEqual(second.args[3], dict(first.args[3], feedback="重读第二列"))

    def test_bad_extractions_raise_value_error(self):
        invalid = [None, {}, {"claims": []}, {"claims": "error"}, {"claims": [None]},
                   {"claims": self.claims, "sid": "altered"}]
        for fields in ({"metric": []}, {"raw": ""}, {"unit": None}, {"pos": False},
                       {"value": "358"}, {"value": True}, {"value": 10**400},
                       {"value": float("nan")}, {"value": float("inf")}, {"extra": 1}):
            invalid.append({"claims": [dict(self.claims[0], **fields)]})
        for reply in invalid:
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                self.client.ask.return_value = reply
                self.extract.propose(self.sid, self.source, self.anchor)

    def test_verifier_gets_raw_evidence_and_can_request_retry_or_review(self):
        packet = self.extract.propose(self.sid, self.source, self.anchor)
        verifier = SemanticVerifier(self.client)
        for decision in ("accept", "retry", "review"):
            reply = {"decision": decision, "reason": "原文未核实取向。"}
            self.client.ask.return_value = reply
            self.assertEqual(verifier.assess(packet, self.source, self.anchor), reply)
            role, task, _, data = self.client.ask.call_args.args
            self.assertEqual((role, task), ("SemanticVerifier", self.sid))
            self.assertNotIn("row", data["source"])
            self.assertEqual(data["source"]["evidence"], self.source["evidence"])
            self.assertEqual(data["anchor"], self.anchor)
            self.assertEqual(data["candidate"], {"sid": self.sid, "claims": self.claims})

    def test_arbiter_receives_both_facts_without_prior_scores(self):
        left = dict(id="a", condition="平行", raw="805 ± 38", confidence=0.9)
        right = dict(id="b", condition="垂直", raw="914 ± 5", status="verified")
        arbiter = ConflictArbiter(self.client)
        for decision in ("incomparable", "review", "conflict"):
            reply = {"decision": decision, "reason": "两组试样取向不同。"}
            self.client.ask.return_value = reply
            self.assertEqual(arbiter.assess(left, right), reply)
            role, _, _, data = self.client.ask.call_args.args
            self.assertEqual(role, "ConflictArbiter")
            self.assertEqual(data["left"], {"id": "a", "condition": "平行", "raw": "805 ± 38"})
            self.assertEqual(data["right"], {"id": "b", "condition": "垂直", "raw": "914 ± 5"})

    def test_wrong_decision_schema_cannot_authorize_action(self):
        packet = self.extract.propose(self.sid, self.source, self.anchor)
        verifier = SemanticVerifier(self.client)
        for reply in ([], {}, {"decision": "conflict", "reason": "越权裁决"},
                      {"decision": "accept", "reason": "通过", "override": True},
                      {"decision": [], "reason": "异常"},
                      *({"decision": "accept", "reason": r} for r in (None, "", "ok", "长"*201))):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                self.client.ask.return_value = reply
                verifier.assess(packet, self.source, self.anchor)
        self.client.ask.return_value = {"decision": "accept", "reason": "越权裁决"}
        with self.assertRaises(ValueError):
            ConflictArbiter(self.client).assess({"id": "a"}, {"id": "b"})

    def test_model_failure_propagates_without_fallback(self):
        self.client.ask.side_effect = RuntimeError("模型不可用")
        with self.assertRaisesRegex(RuntimeError, "模型不可用"):
            self.extract.propose(self.sid, self.source, self.anchor)
        self.client.ask.assert_called_once()
