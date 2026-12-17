"""Paired, extractive RAG comparison. Gold labels never enter either retrieval path."""
import math
import re
from collections import Counter
from time import perf_counter_ns

from . import db
from .abstract import describe
from .agents import ExtractAgent, METRICS, sources
from .query import ALIASES, QueryAgent, plan, render, select


def tokenize(text):
    for key, pattern in ALIASES.items():
        text = re.sub(pattern, " " + key + " ", text, flags=re.I)
    tokens = re.findall(r"[a-z]+[a-z0-9_-]*|\d+(?:\.\d+)?|[\u4e00-\u9fff]+", text.lower())
    bag = Counter()
    for token in tokens:
        if "\u4e00" <= token[0] <= "\u9fff":
            bag.update(token[i:i+2] for i in range(len(token) - 1))
        else:
            bag[token] += 1
    return bag


class ExtractiveRAG:
    """BM25 over identical source packets, followed by single-pass slot filling."""
    def __init__(self, conn, version):
        # Build the index independently of scheduling and verification outcomes.
        papers, packets, _, digest = sources()
        row = conn.execute("SELECT digest FROM runs WHERE version=?", (version,)).fetchone()
        if row is None or row[0] != digest:
            raise ValueError("评测快照不存在或与冻结语料不匹配")
        self.docs, self.names = [], []
        for paper in papers:
            p = {**paper, **describe(paper["cues"])}
            self.docs.append((p["id"], tokenize(" ".join(p.get(k, "") for k in
                              ("id", "title", "process", "structure", "property", "method", "signal"))), None))
        # Keep the original tie break for equal BM25 scores, regardless of GLM's order.
        for src in sorted(packets, key=lambda s: (s["pmc"], s["sample"])):
            sid = src["pmc"] + "/" + src["sample"]
            self.names.append(src["sample"])
            body = " ".join([src[k] for k in ("pmc", "sample", "process", "structure", "condition")]
                            + src["row"]["headers"] + src["row"]["cells"]
                            + [e["quote"] for e in src["evidence"]])
            self.docs.append((sid, tokenize(body), src))
        self.avg = sum(sum(b.values()) for _, b, _ in self.docs) / len(self.docs)
        df = Counter(term for _, bag, _ in self.docs for term in bag)
        self.idf = {k: math.log(1 + (len(self.docs)-v+0.5)/(v+0.5)) for k, v in df.items()}

    def ask(self, q, k=4):
        terms = tokenize(q)
        spec = plan(q, set(self.names))

        def score(doc):
            bag = doc[1]
            norm = 1.2 * (0.25 + 0.75 * sum(bag.values()) / self.avg)
            return sum(self.idf[t] * 2.2 * bag[t] / (bag[t] + norm) for t in terms if t in bag)

        pool = [d for d in self.docs if not spec.papers or d[0].split("/")[0] in spec.papers]
        top = sorted(pool, key=score, reverse=True)[:k]
        rows = []
        for sid, _, src in top:
            if not src or spec.unsupported:
                continue
            packet = ExtractAgent.propose(sid, src)
            for c in packet["claims"]:
                rows.append({**c, **{k: src[k] for k in ("process", "structure", "condition", "sample", "composition")},
                             "paper": src["pmc"], "sid": sid, "id": sid + "/" + c["metric"],
                             "evidence": src["evidence"] + [{"location": src["row"]["location"],
                                                           "quote": c["raw"]}]})
        return render(select(spec, rows), [d[0] for d in top])


def gold_sources():
    """Score against frozen cell transcriptions independently of both answer paths."""
    _, packets, anchors, _ = sources()
    truth = {}
    for src in packets:
        sid = src["pmc"] + "/" + src["sample"]
        row = src["row"]
        for pos, (header, raw) in enumerate(zip(row["headers"], anchors[sid]["cells"], strict=True)):
            metric, unit = header.removesuffix(")").split(" (")
            truth[sid + "/" + metric] = dict(metric=metric, unit=unit, pos=pos, raw=raw,
                                            value=float(raw.lstrip("≈~ ").partition("±")[0]),
                                            location=row["location"])
    return truth


def judge(response, gold, anchors):
    actual = {}
    for row in response["facts"]:
        expected = anchors.get(row["id"])
        ok = (row["unit"] == METRICS[row["metric"]] and bool(row["evidence"])
              and expected and expected["location"] in row["evidence"][-1]["location"]
              and expected["raw"] == row["raw"] and expected["value"] == row["value"])
        actual[row["id"]] = row["raw"] if ok else "缺少有效定位或数值不符"
    missing = set(gold) - set(actual)
    extra = set(actual) - set(gold)
    wrong = sum(actual[k] != v for k, v in gold.items() if k in actual)
    if not (missing or extra or wrong):
        return True, "证据与报告值齐全" if gold else "证据不足，正确拒答"
    return False, "，".join(f"{k} {n} 条" for k, n in (
        ("漏答", len(missing)), ("多答", len(extra)), ("错误", wrong)) if n)


def benchmark(conn, v, repeats=7):
    kg, rag = QueryAgent(conn, v), ExtractiveRAG(conn, v)
    cases = db.load(db.DATA / "cases.json")
    truth = gold_sources()
    reports, timings = [], []
    for case in cases:
        q, gold = case["q"], case["gold"]
        left, right = kg.ask(q), rag.ask(q)
        ok1, r1 = judge(left, gold, truth)
        ok2, r2 = judge(right, gold, truth)
        winner = "平局" if ok1 == ok2 else "知识体" if ok1 else "RAG"
        reports.append(dict(question=q, kind=case["kind"], gold=gold, winner=winner,
                            kg=left["answer"], rag=right["answer"], kg_ok=ok1, rag_ok=ok2,
                            kg_refs=[(f["id"], f["evidence"][-1]["location"]) for f in left["facts"]],
                            rag_refs=[(f["id"], f["evidence"][-1]["location"]) for f in right["facts"]],
                            retrieved=right["steps"], reason=f"知识体{r1}。RAG {r2}。"))
    for _ in range(repeats):
        for c in cases:
            start = perf_counter_ns()
            kg.ask(c["q"])
            timings.append((perf_counter_ns() - start) / 1e6)
    fs = db.facts(conn, v)
    traced = [f for f in fs if f["paper"] and all(e["location"] and e["quote"] for e in f["evidence"])
              and f["agent"] and f["version"] and f["status"] == "verified"]
    events = db.records(conn, "SELECT status FROM events WHERE version=?", (v,))
    counts = Counter(e["status"] for e in events)
    reviewed = counts["quarantined"] + counts["written"]
    multi = [r for r in reports if r["kind"] == "多跳"]
    run = dict(conn.execute("SELECT * FROM runs WHERE version=?", (v,)).fetchone())
    count = len(reports)
    metrics = {
        "溯源覆盖率": f"{len(traced)}/{len(fs)}",
        "注入拦截率": f'{counts["blocked"]}/1' if run["injection"] else "未注入",
        "多跳成功率": f'{sum(r["kg_ok"] for r in multi)}/{len(multi)}',
        "知识体胜率": f'{sum(r["winner"]=="知识体" for r in reports)}/{count}',
        "知识体答对": f'{sum(r["kg_ok"] for r in reports)}/{count}',
        "RAG 答对": f'{sum(r["rag_ok"] for r in reports)}/{count}',
        "查询 p95": f"{sorted(timings)[math.ceil(len(timings)*.95)-1]:.3f} ms",
        "每篇模型 Token": f'{run["tokens"]/max(len(db.papers(conn,v)),1):g}',
        "自然隔离率": f'{counts["quarantined"]}/{reviewed}',
    }
    sensitivity = {str(k): sum(judge(rag.ask(c["q"], k), c["gold"], truth)[0] for c in cases)
                   for k in (1, 4, 8, len(rag.docs))}
    return {"run": run, "metrics": metrics, "bench": reports, "latency_n": len(timings),
            "baseline_correct_by_k": sensitivity}
