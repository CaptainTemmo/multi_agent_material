"""Smoke test a public table row with the same credentials and failover policy as the pipeline."""
import argparse
from contextlib import closing
import json
import secrets
import time

from . import db, glm
from .agents import ParseAgent, VerifyAgent, WriteAgent, sources
from .query import QueryAgent
from .roles import GLMExtractAgent


def probe(client):
    papers, packets, anchors, digest = sources()
    pid = "PMC8911846"
    paper = next(d for d in papers if d["id"] == pid)
    sample = next(s for s in packets if s["pmc"] == pid and s["sample"] == "HT850FC")
    doc, [(sid, src)] = ParseAgent().plan(paper, [sample])
    anchor = anchors[sid]
    proposal = GLMExtractAgent(client).propose(sid, src, anchor)
    model = client.calls[-1]["model"]
    secret = secrets.token_bytes(32)
    with closing(db.connect(":memory:")) as conn, conn:
        v = conn.execute("INSERT INTO runs(started,digest,agent_version,injection,model,prompt,tokens) "
                         "VALUES(?,?,?,0,?,?,?)", (db.now(), digest, db.AGENT_VERSION, model,
                         "probe-calls.jsonl", glm.usage(client.calls)["tokens"])).lastrowid
        conn.execute("INSERT INTO papers VALUES(?,?,?,?)", (v, pid, doc["doi"], db.dump(doc)))
        verdict = VerifyAgent(secret, v, lambda _: (sample, anchor)).check(proposal)
        if verdict.reason:
            raise ValueError("rejected_by_verifier")
        WriteAgent(conn, secret, v, "GLMExtractAgent@" + model).commit(proposal, verdict, src, anchor)
        q = "PMC8911846 HT850FC 的抗拉强度、屈服强度和延伸率是多少？"
        result = QueryAgent(conn, v).ask(q)
        if len(result["facts"]) != 3:
            raise ValueError("query failed")
        return dict(status="verified", claims=proposal["claims"], question=q, answer=result["answer"])


def main():
    parser = argparse.ArgumentParser(description="智谱白名单模型抽取探针")
    parser.add_argument("--model", choices=glm.MODELS, help="只测试指定模型，禁用自动切换")
    parser.add_argument("--attempts", type=int, choices=(1, 2, 3), help="指定模型的最大尝试次数，默认 1")
    args = parser.parse_args()
    if args.attempts and not args.model:
        parser.error("--attempts 需配合 --model")
    output = db.BUILD / args.model if args.model else db.BUILD
    client = glm.Client("llm", key=glm.credential(), trace=output / "probe-calls.jsonl",
                        probe_model=args.model, retries=args.attempts - 1 if args.attempts else None)
    start = time.monotonic()
    try:
        log = probe(client)
    except (glm.ModelError, ValueError, OSError) as exc:
        log = dict(status="failed", error=type(exc).__name__)
    log.update(calls=glm.public_calls(client.calls), usage=glm.usage(client.calls),
               elapsed_ms=round(1000 * (time.monotonic() - start)))
    path = output / "glm-probe.json"
    path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    print(db.dump(log))
    return 0 if log["status"] == "verified" else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, glm.ModelError) as exc:
        raise SystemExit(str(exc)) from None
