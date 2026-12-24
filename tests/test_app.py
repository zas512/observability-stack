import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.request import urlopen
from urllib.error import HTTPError

from example.app import make_server


class DemoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "app.log"
        self.server = make_server(("127.0.0.1", 0), self.path)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        for handler in self.server.events.handlers:
            handler.close()
        self.tmp.cleanup()

    def get(self, path):
        try:
            with urlopen(self.base + path, timeout=3) as response:
                return response.status, response.read().decode()
        except HTTPError as error:
            with error:
                return error.code, error.read().decode()

    def test_metrics_and_logs(self):
        self.assertEqual(self.get("/healthz")[0], 200)
        self.assertEqual(self.get("/ok")[0], 200)
        self.assertEqual(self.get("/slow")[0], 200)
        failure_status, failure_body = self.get("/fail")
        self.assertEqual(failure_status, 500)
        failure_id = json.loads(failure_body)["event_id"]
        self.assertEqual(self.get("/unknown")[0], 404)
        status, body = self.get("/metrics")
        self.assertEqual(status, 200)
        self.assertIn('demo_http_requests_total{status="200"} 2\n', body)
        self.assertIn('demo_http_requests_total{status="500"} 1\n', body)
        self.assertIn('demo_http_request_duration_seconds_bucket{le="+Inf"} 3\n', body)
        logs = [json.loads(line) for line in self.path.read_text().splitlines()]
        self.assertEqual([log["status"] for log in logs], [200, 200, 500])
        self.assertEqual(logs[-1]["event_id"], failure_id)
        self.assertEqual(len({log["event_id"] for log in logs}), 3)
        self.assertGreaterEqual(logs[1]["duration_ms"], 250)
