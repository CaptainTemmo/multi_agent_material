"""Only explicit, same-origin, JSON POSTs are allowed to use the hosted planner."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from contextlib import closing
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

import demo
from matkg import db, agents, glm


class LiveInterfaceTests(unittest.TestCase):
    def test_never_send_implicitly(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "test.sqlite"
            with closing(db.connect(path)) as conn:
                version = agents.run(conn)
            client = glm.Client("llm", key="only-used-in-test")
            with demo.server(path, version, 0, client) as server, patch("matkg.glm._send") as send:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                base = f"http://127.0.0.1:{server.server_port}"
                opener = build_opener(ProxyHandler({}))

                def request(route, method="GET", origin=base, fmt="application/json"):
                    body = db.dump({"q": "PMC8911846 HT850FC 的抗拉强度是多少？"}).encode()
                    req = Request(base + route, method=method,
                                  headers={"Origin": origin, "Content-Type": fmt},
                                  data=body if method == "POST" else None)
                    with opener.open(req, timeout=5) as res:
                        return json.load(res)

                try:
                    dto = request("/api/overview")
                    self.assertEqual(dto["mode"], "rule")
                    self.assertEqual(dto["query_mode"], "llm")
                    self.assertNotIn("only-used-in-test", str(dto))
                    for args, code in [
                        (("/api/query?q=test",), 405),
                        (("/api/query", "POST", "https://example.org"), 403),
                        (("/api/query", "POST", base, "text/plain"), 403),
                    ]:
                        with self.assertRaises(HTTPError) as err:
                            request(*args)
                        self.assertEqual(err.exception.code, code)
                        err.exception.close()
                    send.assert_not_called()
                    plan = {"mode": "facts", "terms": [["抗拉强度", "UTS"]]}
                    send.return_value = {"model": glm.MODEL, "usage": {"total_tokens": 50},
                                         "choices": [{"finish_reason": "stop",
                                                      "message": {"content": db.dump(plan)}}]}
                    output = request("/api/query", "POST")
                    self.assertEqual(output["facts"][0]["value"], 986)
                    self.assertTrue(output["steps"][0].startswith("GLM"))
                    stats = request("/api/overview")["calls"]
                    self.assertEqual(stats[0]["tokens"], 50)
                    self.assertNotIn("request", stats[0])
                    send.assert_called_once()
                finally:
                    server.shutdown()
                    worker.join()
