"""The live planner benchmark is separate from the local retrieval comparison."""
import json
from time import perf_counter
from . import db
from .benchmark import gold_sources, judge
from .glm import public_calls, usage
from .query import EXAMPLES

PARAPHRASES = ["PMC8911846 HT850FC 的极限抗拉应力是多少？",
               "PMC10648098 AF-V 的 yield strength 是多少？"]


def routes(rows):
    counts = {k: {"questions": 0, "correct": 0} for k in ("GLM 查询规划", "规则回退", "保守拒答")}
    for row in rows:
        first = row["steps"][0]
        route = ("保守拒答" if "保守拒答" in first else
                 "GLM 查询规划" if first.startswith("GLM 查询规划") else "规则回退")
        counts[route]["questions"] += 1
        counts[route]["correct"] += int(row["ok"])
    return counts


def evaluate(conn, v, client):
    from .planner import GLMQueryAgent
    qa = GLMQueryAgent(conn, v, client)
    truth = gold_sources()
    start = len(client.calls)
    cases = db.load(db.DATA / "cases.json")
    questions = list(dict.fromkeys([c["q"] for c in cases] + EXAMPLES + PARAPHRASES))
    results = []
    for i, q in enumerate(questions):
        before = perf_counter()
        out = qa.ask(q)
        elapsed = round(1000 * (perf_counter() - before))
        rec = dict(question=q, answer=out["answer"], steps=out["steps"],
                   ids=[f["id"] for f in out["facts"]], elapsed_ms=elapsed)
        if i < len(cases):
            rec["ok"], rec["reason"] = judge(out, cases[i]["gold"], truth)
        results.append(rec)
    rows = client.calls[start:]
    payload = {"planner_bench": results[:len(cases)], "planner_examples": results[len(cases):],
               "calls": public_calls(rows), "usage": usage(rows)}
    with conn:
        db.event(conn, v, "QueryPlanner", "*", "evaluated", f"{len(results)} 个问题", payload)
    return payload


def summary(conn, v):
    data = {"mode": "rule", "calls": [], "planner_bench": []}
    for e in db.records(conn, """SELECT status,payload FROM events WHERE version=? AND
                        ((agent='Supervisor' AND status='complete') OR
                        (agent='QueryPlanner' AND status='evaluated')) ORDER BY seq""", (v,)):
        info = json.loads(e["payload"])
        if "calls" not in info:
            continue
        data["calls"].extend(info["calls"])
        if e["status"] == "complete":
            data["mode"] = info["mode"]
            data["build_usage"] = info["usage"]
        else:
            data["planner_bench"] = info["planner_bench"]
            data["planner_examples"] = info["planner_examples"]
            data["planner_usage"] = info["usage"]
    data["planner_routes"] = routes(data["planner_bench"])
    data["total_usage"] = usage(data["calls"])
    return data
