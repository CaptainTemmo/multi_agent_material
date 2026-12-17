"""Reconcile the public historical calls with the final experiment and its cached replies."""
import json
from collections import Counter

from matkg import db, glm
from matkg.agents import VerifyAgent, sources
from matkg.roles import _claims
from matkg.workflow import normalize_columns


def read(path):
    # This checks both payload hashes and the provider identity of every success.
    glm.Client("replay", fixture=path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def identity(row):
    return row["fingerprint"], row["response_sha256"]


def totals(rows):
    return {
        "attempts": len(rows),
        "ok": sum(r["status"] == "ok" for r in rows),
        "retries": sum(r["attempt"] > 1 for r in rows),
        "errors": dict(Counter(r["error"] for r in rows if r["status"] == "error")),
        "usage_missing": sum(r["tokens"] is None for r in rows),
        "prompt_tokens": sum(r.get("usage", {}).get("prompt_tokens", 0) for r in rows),
        "completion_tokens": sum(r.get("usage", {}).get("completion_tokens", 0) for r in rows),
        "reported_tokens": sum(r["tokens"] or 0 for r in rows),
        "request_ms": sum(r["elapsed_ms"] for r in rows),
    }


def gates(rows, facts):
    """Replay first well-formed HTTP replies without either re-extraction or semantic review."""
    _, packets, anchors, _ = sources()
    lookup = {p["pmc"] + "/" + p["sample"]: p for p in packets}
    gate = VerifyAgent(b"offline-analysis", 1, lambda sid: (lookup[sid], anchors[sid]))
    first = {}
    for r in rows:
        if r["role"] == "GLMExtractAgent":
            first.setdefault(r["task"], r)
    if set(first) != set(lookup):
        raise ValueError("Missing first-pass extraction")
    direct, normalized, problems = [], [], {}
    for sid, row in first.items():
        try:
            proposal = dict(lookup[sid], sid=sid, claims=_claims(row["response"]))
        except ValueError:
            problems[sid] = "schema"
            continue
        reason = gate.check(proposal).reason
        if not reason:
            direct.append(sid)
        else:
            problems[sid] = reason
        if not gate.check(normalize_columns(proposal)).reason:
            normalized.append(sid)
    accepted = {f["sid"] for f in facts}
    return dict(total=len(first), raw_valid=len(direct), canonical_valid=len(normalized),
                first_problem=problems, published=len(accepted),
                recovered_by_retry=sorted(accepted - set(normalized)),
                quarantined=sorted(set(first) - accepted), first_call_cost=totals(list(first.values())))


def audit(path):
    history = read(path / "glm-history.jsonl")
    final = read(path / "glm-calls.jsonl")
    if any(r["cached"] for r in history):
        raise ValueError("Historical records must contain network attempts only")
    online = history + [r for r in final if not r["cached"]]
    origins = {identity(r): r for r in history if r["status"] == "ok"}
    # Match cached replies to the actual historical HTTP response, never bill them twice.
    used = [origins[identity(r)] if r["cached"] else r for r in final if r["status"] == "ok"]
    build = [r for r in used if r["role"] != "QueryPlanner"]
    by_source = {}
    for row in online:
        by_source.setdefault(row.get("experiment", "final"), []).append(row)
    queries = [row for row in used if row["role"] == "QueryPlanner"]
    actual_queries = [row for row in online if row["role"] == "QueryPlanner"]
    facts = db.load(path / "glm-facts.json")
    return {
        "all_online": totals(online),
        "per_experiment": {k: totals(v) for k, v in by_source.items()},
        "per_model": {k: totals([r for r in online if r["model"] == k]) for k in glm.MODELS},
        "per_role": {k: totals([r for r in online if r["role"] == k]) for k in sorted(glm.ROLES)},
        "successful_responses_used": {
            "by_model": dict(Counter(r["model"] for r in used)),
            "by_role": {k: totals([r for r in used if r["role"] == k]) for k in sorted(glm.ROLES)},
            "build": totals(build), "queries": totals(queries),
            "build_tokens_per_paper": totals(build)["reported_tokens"] / len(sources()[0]),
        },
        "online_query_attempts": totals(actual_queries),
        "first_pass_audit": gates(used, facts),
        "papers_published": len({f["paper"] for f in facts}),
        "facts_published": len(facts),
        "extraction_model_per_fact": dict(Counter(f["agent"] for f in facts)),
    }


if __name__ == "__main__":
    print(json.dumps(audit(db.ROOT / "reports"), ensure_ascii=False, indent=2))
