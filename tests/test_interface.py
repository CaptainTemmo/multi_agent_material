"""Read-only HTTP contract test with a real loopback connection and isolated database."""
import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

import demo
from matkg import agents, db
from matkg.query import QueryAgent, EXAMPLES


class InterfaceTests(unittest.TestCase):
    def test_read_only_interface(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.sqlite"
            with closing(db.connect(path)) as conn:
                v = agents.run(conn)
            with demo.server(path, v, 0) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    opener = build_opener(ProxyHandler({}))
                    url = f"http://127.0.0.1:{server.server_port}"

                    def fetch(route, method="GET"):
                        with opener.open(Request(url + route, method=method), timeout=5) as res:
                            return res.read().decode()

                    self.assertIn("Ti-6Al-4V", fetch("/"))
                    self.assertIn("/api/query", fetch("/app.js"))
                    self.assertIn("@media", fetch("/style.css"))
                    dto = json.loads(fetch("/api/overview"))
                    self.assertEqual(len(dto["papers"]), 100)
                    self.assertEqual(len(dto["facts"]), 64)
                    self.assertEqual(len(dto["bench"]), 15)
                    for q in EXAMPLES:
                        result = json.loads(fetch("/api/query?" + urlencode({"q": q})))
                        self.assertTrue(result["answer"])
                        self.assertTrue(result["steps"])
                    for route, method, code in [("/api/query", "GET", 400), ("/api/review", "POST", 501),
                                                ("/../data/papers.json", "GET", 404)]:
                        with self.assertRaises(HTTPError) as ex:
                            fetch(route, method)
                        self.assertEqual(ex.exception.code, code)
                        ex.exception.close()
                finally:
                    server.shutdown()
                    worker.join()

    def test_composition_orientation_and_units(self):
        with tempfile.TemporaryDirectory() as temp, closing(db.connect(Path(temp)/"db")) as c:
            engine = QueryAgent(c, agents.run(c))
            matches = engine.ask("粉末 Al ≥ 6.5% 且含三态组织的水平试样，室温抗拉强度是多少？")
            self.assertEqual([r["sample"] for r in matches["facts"]], ["HLT-H"])
            self.assertEqual(matches["facts"][0]["composition"]["Al"], "6.52")
            for q in ("UTS ≥ 2 kPa", "屈服强度 ≥ 3 %", "V ≥ 7% 的抗拉强度", "UTS ≥ -100 MPa"):
                self.assertEqual(engine.ask(q)["facts"], [])
