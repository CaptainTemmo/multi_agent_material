"""Rule, GLM and recorded-replay modes. Python 3.10+, standard library."""
import argparse
import json
import sys
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True

from matkg import agents, db, glm, workflow, experiment
from matkg.benchmark import benchmark
from matkg.query import EXAMPLES, QueryAgent


def overview(conn, v, evaluation):
    return {"papers": db.papers(conn, v), "facts": db.facts(conn, v), "examples": EXAMPLES,
            "events": db.records(conn, "SELECT agent,paper,status,detail FROM events WHERE version=? ORDER BY seq", (v,)),
            "reviews": db.records(conn, "SELECT * FROM reviews WHERE version=? ORDER BY id", (v,)),
            **evaluation}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def report(conn, v, directory):
    directory.mkdir(parents=True, exist_ok=True)
    evaluation = benchmark(conn, v)
    info = experiment.summary(conn, v)
    if info["mode"] != "rule":
        evaluation.update(info)
        print(info["total_usage"])
        print("混合规划评测", sum(row["ok"] for row in info["planner_bench"]), "/", len(info["planner_bench"]),
              info["planner_routes"])
    save(directory / "evaluation.json", evaluation)
    logs = db.records(conn, "SELECT * FROM events WHERE version=? ORDER BY seq", (v,))
    for log in logs:
        log["payload"] = json.loads(log["payload"])
    (directory / "events.jsonl").write_text(
        "".join(db.dump(log) + "\n" for log in logs), encoding="utf-8")
    save(directory / "checks.json", [log for log in logs if log["status"] in ("blocked", "conflict", "quarantined")])
    save(directory / "facts.json", db.facts(conn, v))
    qa = QueryAgent(conn, v)
    results = [{"q": q, **qa.ask(q)} for q in EXAMPLES]
    save(directory / "examples.json", results)
    print(f"v{v} · {len(db.papers(conn, v))} 篇 · {len(db.facts(conn, v))} 条性能事实")
    for row in results:
        print(row["q"], "\n ", row["answer"])
    for log in logs:
        if log["status"] in ("blocked", "quarantined", "conflict"):
            print(log["status"], log["detail"])
    print(" · ".join(f"{k} {value}" for k, value in evaluation["metrics"].items()))
    print("输出目录", directory)


def answer(conn, v, question, client=None):
    if client is None:
        return QueryAgent(conn, v).ask(question)
    from matkg.planner import GLMQueryAgent
    return GLMQueryAgent(conn, v, client).ask(question)


def server(path, v, port, client=None):
    with closing(db.connect(path, readonly=True)) as conn:
        evaluation = benchmark(conn, v)
        evaluation.update(experiment.summary(conn, v))
        evaluation["query_mode"] = client.mode if client else "rule"
        try:
            if path.is_relative_to(db.LOCAL):
                db_name = str(Path("..") / db.LOCAL.name / path.relative_to(db.LOCAL))
            else:
                db_name = str(path.relative_to(db.ROOT) if path.is_absolute() else path)
        except ValueError:
            db_name = ""
        if db_name and all(ch.isalnum() or ch in "-_./\\ " for ch in db_name):
            evaluation["review_db"] = db_name
        published = db.ROOT / "reports" / "glm-attempts.json"
        if evaluation["mode"] != "rule" and published.is_file():
            evaluation["experiment_archive"] = db.load(published)

    class Handler(BaseHTTPRequestHandler):
        def send(self, mime, data, status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):
            # Questions may contain confidential information. Omit access logs.
            pass

        def do_POST(self):
            if self.path != "/api/query" or not client or client.mode != "llm":
                self.send_error(501)
                return
            try:
                n = int(self.headers.get("Content-Length", 0))
                if not 0 < n <= 4096:
                    raise ValueError()
                self.connection.settimeout(5)
                body = self.rfile.read(n)
            except (ValueError, OSError):
                self.send_error(400)
                return
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host
                    or self.headers.get_content_type() != "application/json"):
                self.send_error(403)
                return
            try:
                data = json.loads(body)
                q = data.get("q") if isinstance(data, dict) else None
                if not isinstance(q, str) or not 0 < len(q.strip()) <= 300:
                    raise ValueError()
            except (ValueError, TypeError):
                self.send("application/json", db.dump({"error": "需要 1–300 字的查询"}).encode(), 400)
                return
            with closing(db.connect(path, readonly=True)) as conn:
                output = answer(conn, v, q.strip(), client)
            self.send("application/json", db.dump(output).encode())

        def do_GET(self):
            url = urlsplit(self.path)
            static = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                      "/style.css": ("style.css", "text/css")}
            if url.path in static:
                filename, mime = static[url.path]
                self.send(mime, (db.ROOT / "web" / filename).read_bytes())
                return
            if url.path not in ("/api/overview", "/api/query"):
                self.send("text/plain", b"Not found", 404)
                return
            with closing(db.connect(path, readonly=True)) as conn:
                if url.path == "/api/overview":
                    output = overview(conn, v, evaluation)
                    if client:
                        output["calls"] = evaluation["calls"] + glm.public_calls(client.calls)
                else:
                    q = parse_qs(url.query).get("q", [""])[0].strip()
                    if not 0 < len(q) <= 300:
                        self.send("application/json", db.dump({"error": "请输入 1–300 字的问题"}).encode(), 400)
                        return
                    if client and client.mode == "llm":
                        self.send_error(405)
                        return
                    output = answer(conn, v, q, client)
            self.send("application/json", db.dump(output).encode())

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description="LPBF Ti-6Al-4V 证据查询")
    parser.add_argument("--db", type=Path, default=db.DB)
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="构建新快照、拦截错误并评测")
    run.add_argument("--no-inject", action="store_true")
    run.add_argument("--out", type=Path)
    query = sub.add_parser("query", help="查询已验证记录")
    query.add_argument("question")
    review = sub.add_parser("review", help="处理复核单，仅允许驳回或重开")
    review.add_argument("--id", type=int, required=True)
    review.add_argument("--decision", choices=["reject", "reopen"], required=True)
    review.add_argument("--note", required=True)
    review.add_argument("--actor", default="reader")
    serve = sub.add_parser("serve", help="启动本地只读界面，首次自动构建")
    serve.add_argument("--port", type=int, default=8765)
    for command in (serve, query):
        command.add_argument("--version", type=int)
    for command in (run, query, serve):
        command.add_argument("--mode", choices=("rule", "llm", "replay"), default="rule",
                             help="llm 每次启动都需在终端手动输入密钥。rule 和 replay 离线运行")
    run.add_argument("--resume", type=Path, help="从自己的已成功请求记录续跑，按完整输入匹配")
    args = parser.parse_args()
    client = None
    if args.cmd in ("serve", "query") and args.mode != "rule":
        client = glm.Client(args.mode, key=glm.credential() if args.mode == "llm" else None, private=True,
                            retries=2, trace=db.BUILD / "glm-queries.jsonl" if args.mode == "llm" else None)
    if args.cmd == "query" and not args.db.exists():
        parser.error("请先运行 python demo.py run")
    with closing(db.connect(args.db, readonly=args.cmd == "query")) as conn:
        if args.cmd == "review":
            db.review(conn, args.id, args.decision, args.note, args.actor)
            print(f"复核单 #{args.id} 已记录 {args.decision}，事实库未修改")
            return
        if args.cmd == "run":
            if args.resume and args.mode != "llm":
                parser.error("--resume 仅适用于 llm")
            next_id = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM runs").fetchone()[0]
            directory = args.out or db.BUILD / (f"v{next_id}" if args.mode == "rule" else f"{args.mode}-v{next_id}")
            if args.mode == "rule":
                v = agents.run(conn, not args.no_inject)
            else:
                trace = directory / "glm-calls.jsonl"
                if trace.exists():
                    parser.error("输出目录已有调用记录，请另选 --out。可用 --resume 读取已有记录")
                client = glm.Client(args.mode, key=glm.credential() if args.mode == "llm" else None,
                                    trace=trace, resume=args.resume)
                v = workflow.run(conn, client, not args.no_inject,
                                 lambda sid, n, calls: print(f"{sid} · verified={n} · calls={calls}", flush=True))
                experiment.evaluate(conn, v, client)
            report(conn, v, directory)
            return
        if args.cmd == "serve" and not conn.execute("SELECT 1 FROM runs").fetchone():
            if args.mode == "llm":
                parser.error("请先执行 run --mode llm 构建快照，或用 run 构建本地规则快照")
            if args.mode == "replay":
                v = workflow.run(conn, client)
                experiment.evaluate(conn, v, client)
                client.calls.clear()
            else:
                v = agents.run(conn)
            report(conn, v, db.BUILD / (f"v{v}" if args.mode == "rule" else f"replay-v{v}"))
        v = db.latest(conn, args.version)
        if args.cmd == "query":
            print(json.dumps(answer(conn, v, args.question, client), indent=2, ensure_ascii=False))
            return
    with server(args.db, v, args.port, client) as http:
        print(f"打开 http://127.0.0.1:{http.server_port}/  ·  v{v}  ·  Ctrl+C 退出", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, PermissionError, OSError, glm.ModelError) as exc:
        sys.exit(str(exc))
