"""Cooperative, bounded agents: no execution of instructions from article text."""
import copy
import hashlib
import hmac
import re
import secrets
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations
from time import perf_counter_ns

from . import db
from .abstract import describe

METRICS = {"UTS": "MPa", "YS": "MPa", "EL": "%", "UCS": "MPa", "Hardness": "HV"}
HEADER = {
    "UTS": r"UTS|Tensile Strength|Rm\b",
    "YS": r"\bYS|Yield Strength|Rp0[.,]2",
    "EL": r"Elongation|ductility|\bEl\b|T\.E|A(?:25mm)?\s*[\[(%]",
    "Hardness": r"HV|hardness",
    "UCS": r"UCS|compressive strength",
}


def sources():
    inputs = {name: db.load(db.DATA / name) for name in (
        "papers.json", "part_a.json", "part_b.json", "part_c.json", "anchors.json")}
    digest = db.sha(inputs)
    if digest != db.load(db.DATA / "manifest.json")["sha256"]:
        raise ValueError("证据快照已变化，需回源核实并重新冻结")
    packets = [r for k, rows in inputs.items() if k.startswith("part") for r in rows]
    composition = {p["id"]: p["composition"] for p in inputs["papers.json"]}
    for src in packets:
        src["composition"] = composition[src["pmc"]]
    return inputs["papers.json"], packets, inputs["anchors.json"], digest


class ParseAgent:
    def plan(self, paper, packets):
        if not paper["cues"] or not all(paper[k] for k in ("doi", "title", "abstract_sha256")):
            raise ValueError("缺少必要著录项或摘要")
        tags = describe(paper["cues"])
        document = {**paper, **tags, "material": paper["material"], "deep": bool(packets)}
        tasks = []
        for src in packets:
            sid = src["pmc"] + "/" + src["sample"]
            if src["pmc"] != paper["id"] or not src["evidence"]:
                raise ValueError("证据归属有误")
            row = src["row"]
            if not row["headers"] or len(row["headers"]) != len(row["cells"]):
                raise ValueError("表头和行未对齐")
            tasks.append((sid, copy.deepcopy(src)))
        return document, tasks


class ExtractAgent:
    @staticmethod
    def propose(sid, source):
        packet = {k: v for k, v in source.items() if k != "row"}
        packet.update(sid=sid, claims=[])
        for pos, (header, cell) in enumerate(zip(source["row"]["headers"], source["row"]["cells"])):
            match = re.fullmatch(r"(\w+) \(([^)]+)\)", header)
            number = re.match(r"[≈~]?\s*(\d+(?:\.\d+)?)", cell)
            if not match or not number:
                raise ValueError("无法解析数值或单位")
            metric, unit = match.groups()
            packet["claims"].append(dict(metric=metric, unit=unit, value=float(number[1]),
                                        raw=cell, pos=pos))
        return packet


def sign(key, version, packet):
    return hmac.new(key, db.dump([version, packet]).encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Verdict:
    reason: str
    signature: str = ""


class VerifyAgent:
    def __init__(self, key, version, lookup):
        self.key, self.version, self.lookup = key, version, lookup

    def check(self, packet):
        sid = packet["sid"]
        src, anchor = self.lookup(sid)
        if any(packet.get(k) != v or not v for k, v in src.items() if k != "row"):
            return Verdict("试样、处理、组织、测试条件或引文与来源不符")
        if sid != src["pmc"] + "/" + src["sample"] or not anchor["location"]:
            return Verdict("证据归属错误")
        expected = anchor["cells"]
        if len(packet["claims"]) != len(expected) or not expected:
            return Verdict("缺失指标或重复列")
        by_metric = {}
        for i, c in enumerate(packet["claims"]):
            m, u, value = c["metric"], c["unit"], c["value"]
            if (m not in METRICS or u != METRICS[m] or m in by_metric or c["pos"] != i or
                    src["row"]["headers"][i] != f"{m} ({u})" or
                    not re.search(HEADER[m], anchor["headers"][i], re.I)):
                return Verdict(f"{m} 列名、单位、顺序或唯一性不符")
            text = re.sub(r"\s", "", expected[i])
            parsed = re.fullmatch(r"[~≈]?(\d+(?:\.\d+)?)(?:±\d+(?:\.\d+)?)?", text)
            if (not parsed or Decimal(str(value)) != Decimal(parsed[1]) or
                    re.sub(r"\s", "", c["raw"]) != text):
                return Verdict(f"{m} 候选 {value:g} {u} 与原始单元格 {expected[i]} {u} 不符")
            if not 0 < value <= (100 if m == "EL" else 5000):
                return Verdict(f"{m} 超出本域筛查范围")
            by_metric[m] = value
        if by_metric.get("YS", 0) > by_metric.get("UTS", float("inf")):
            return Verdict("屈服强度高于抗拉强度，需复核")
        return Verdict("", sign(self.key, self.version, [packet, src, anchor]))


class WriteAgent:
    def __init__(self, conn, key, version, actor="ExtractAgent@" + db.AGENT_VERSION):
        self.actor = actor
        self.conn, self.key, self.version = conn, key, version

    def commit(self, p, verdict, source, anchor):
        v, sid = self.version, p["sid"]
        if verdict.reason or not hmac.compare_digest(sign(self.key, v, [p, source, anchor]), verdict.signature):
            raise PermissionError("未获本次验证授权或内容已变更")
        self.conn.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?)",
                          (v, sid, p["pmc"], p["sample"], p["process"], p["structure"],
                           p["condition"], db.dump(source)))
        for c in p["claims"]:
            idx, metric = c["pos"], c["metric"]
            loc = source["row"]["location"] + " · " + anchor["location"]
            comp = source["composition"]
            chem = comp["grade"]
            if comp["Al"] is not None:
                chem += f' · Al {comp["Al"]}% · V {comp["V"]}%'
            evidence = [{"location": comp["location"] + " · " + comp["basis"],
                         "quote": chem}] + p["evidence"] + [{"location": loc,
                                        "quote": f'{anchor["headers"][idx]} → {anchor["cells"][idx]}'}]
            # Rule score for trace quality, not a calibrated probability.
            score = 0.97 - 0.07 * ("未核实" in p["condition"]) - 0.1 * ("≈" in c["raw"])
            self.conn.execute("INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                              (v, sid + "/" + metric, sid, metric, c["value"], c["unit"],
                               c["raw"], db.dump(evidence), round(score, 2),
                               self.actor, "verified"))


def screen_conflicts(conn, version, arbiter=None):
    groups = defaultdict(list)
    for f in db.facts(conn, version):
        groups[(f["process"], f["metric"], f["unit"])].append(f)
    for group in groups.values():
        for x, y in combinations(group, 2):
            if x["paper"] == y["paper"]:
                continue
            delta = abs(x["value"] - y["value"]) / min(x["value"], y["value"])
            if delta <= 0.10:
                continue
            comparable = x["condition"] == y["condition"] and "未核实" not in x["condition"]
            kind = "同条件冲突候选" if comparable else "条件待核对"
            reason = (f'{kind}，相同标称工艺下 {x["sample"]} 与 {y["sample"]} 的 '
                      f'{x["metric"]} 相差 {delta:.1%}（以较小值为基准），保留双方')
            if arbiter:
                try:
                    assessment = arbiter.assess(x, y)
                except ValueError:
                    assessment = dict(decision="review", reason="模型返回格式异常，人工核查")
                decision = assessment["decision"]
                if decision == "conflict" and not comparable:
                    decision = "review"
                kind = {"review": "条件待核对", "conflict": "同条件冲突候选",
                        "incomparable": "不可直接比较"}[decision]
                reason = kind + reason[reason.index("，"):] + "。仲裁意见 · " + assessment["reason"]
                db.event(conn, version, "ConflictArbiter", x["paper"], decision,
                         x["id"] + " ↔ " + y["id"] + " · " + reason, assessment)
            conn.execute("INSERT INTO conflicts VALUES(?,?,?,?,?)",
                         (version, x["id"], y["id"], kind, reason))
            ticket(conn, version, x["paper"], reason, {"left": x, "right": y}, "conflict")


def ticket(conn, v, pmc, reason, payload, status):
    seq = db.event(conn, v, "VerifyAgent", pmc, status, reason, payload)
    conn.execute("INSERT INTO reviews(version,paper,reason,event) VALUES(?,?,?,?)",
                 (v, pmc, reason, seq))


def inject_fault(conn, v, pid, proposal, verifier, writer, src, anchor):
    bad = copy.deepcopy(proposal)
    c = next(c for c in bad["claims"] if c["metric"] == "UTS")
    c["value"] += 100
    c["raw"] = f'{c["value"]:g}'
    before = db.sha(db.facts(conn, v))
    verdict = verifier.check(bad)
    try:
        writer.commit(bad, verdict, src, anchor)
    except PermissionError:
        pass
    else:
        raise RuntimeError("故障候选穿过写入门禁，事务全部回滚")
    after = db.sha(db.facts(conn, v))
    if before != after or not verdict.reason:
        raise RuntimeError("隔离失败")
    ticket(conn, v, pid, "注入被拦截 · " + verdict.reason,
           {"fault": bad, "before": before, "after": after}, "blocked")


def run(conn, inject=True):
    start = perf_counter_ns()
    elapsed = defaultdict(int)

    def call(stage, operation, *args):
        stamp = perf_counter_ns()
        value = operation(*args)
        elapsed[stage] += perf_counter_ns() - stamp
        return value

    papers, sources_list, anchors, digest = sources()
    by_paper, originals = defaultdict(list), {}
    for src in sources_list:
        by_paper[src["pmc"]].append(src)
        originals[src["pmc"] + "/" + src["sample"]] = src
    if set(originals) != set(anchors) or set(by_paper) - {d["id"] for d in papers}:
        raise ValueError("文献与证据清单不一致")
    key = secrets.token_bytes(32)
    with conn:
        v = conn.execute("INSERT INTO runs(started,digest,agent_version,injection) VALUES(?,?,?,?)",
                         (db.now(), digest, db.AGENT_VERSION, int(inject))).lastrowid
        reader, extractor = ParseAgent(), ExtractAgent()
        verifier = VerifyAgent(key, v, lambda sid: (originals[sid], anchors[sid]))
        writer = WriteAgent(conn, key, v)
        fault_pending = inject
        for paper in papers:
            pid = paper["id"]
            doc, jobs = call("parse", reader.plan, paper, by_paper[pid])
            conn.execute("INSERT INTO papers VALUES(?,?,?,?)", (v, pid, doc["doi"], db.dump(doc)))
            db.event(conn, v, "ParseAgent", pid, "parsed",
                     f'{len(doc["cues"])} 个摘要锚点，{len(jobs)} 个试样块')
            for sid, src in jobs:
                proposal = call("extract", extractor.propose, sid, src)
                db.event(conn, v, "ExtractAgent", pid, "proposed",
                         f'{src["sample"]} · {len(proposal["claims"])} 个候选值', proposal)
                if fault_pending and conn.execute('SELECT 1 FROM facts WHERE version=?',(v,)).fetchone() and any(c["metric"] == "UTS" for c in proposal["claims"]):
                    inject_fault(conn, v, pid, proposal, verifier, writer, src, anchors[sid])
                    fault_pending = False
                verdict = call("verify", verifier.check, proposal)
                if verdict.reason:
                    ticket(conn, v, pid, verdict.reason, proposal, "quarantined")
                    continue
                db.event(conn, v, "VerifyAgent", pid, "verified", sid + " · 独立回读通过")
                call("write", writer.commit, proposal, verdict, src, anchors[sid])
                db.event(conn, v, "WriteAgent", pid, "written", sid + " · 已入库")
        if fault_pending:
            raise ValueError("没有可注入的 UTS 样本")
        call("conflicts", screen_conflicts, conn, v)
        elapsed["total_before_commit"] = perf_counter_ns() - start
        db.event(conn, v, "Supervisor", "*", "complete", "快照校验完成，计时单位 ms",
                 {k: round(t / 1e6, 3) for k, t in elapsed.items()})
    return v
