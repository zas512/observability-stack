"""Small HTTP service that exposes the three signals used in the lab."""

import json
import logging
from logging.handlers import RotatingFileHandler
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from uuid import uuid4


BUCKETS = (0.025, 0.1, 0.25, 0.5, 1, 2)


class Metrics:
    def __init__(self):
        self.lock = Lock()
        self.counts = {200: 0, 500: 0}
        self.histogram = [0] * len(BUCKETS)
        self.total = 0
        self.seconds = 0.0

    def observe(self, status, duration):
        with self.lock:
            self.counts[status] += 1
            self.total += 1
            self.seconds += duration
            for i, bound in enumerate(BUCKETS):
                if duration <= bound:
                    self.histogram[i] += 1

    def render(self):
        with self.lock:
            lines = [
                "# HELP demo_http_requests_total Completed demo requests.",
                "# TYPE demo_http_requests_total counter",
                *(f'demo_http_requests_total{{status="{s}"}} {n}' for s, n in self.counts.items()),
                "# HELP demo_http_request_duration_seconds Request processing time.",
                "# TYPE demo_http_request_duration_seconds histogram",
                *(f'demo_http_request_duration_seconds_bucket{{le="{b:g}"}} {n}'
                  for b, n in zip(BUCKETS, self.histogram)),
                f'demo_http_request_duration_seconds_bucket{{le="+Inf"}} {self.total}',
                f"demo_http_request_duration_seconds_count {self.total}",
                f"demo_http_request_duration_seconds_sum {self.seconds}",
            ]
            return "\n".join(lines) + "\n"


class DemoHandler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            return self.respond(200, b"ok\n", "text/plain")
        if path == "/metrics":
            return self.respond(200, self.server.metrics.render().encode(),
                                "text/plain; version=0.0.4; charset=utf-8")
        if path not in ("/ok", "/slow", "/fail"):
            return self.respond(404, b"not found\n", "text/plain")
        started = monotonic()
        if path == "/slow":
            sleep(0.3)
        status = 500 if path == "/fail" else 200
        duration = monotonic() - started
        self.server.metrics.observe(status, duration)
        event = {"event": "request", "event_id": uuid4().hex,
                 "route": path, "status": status,
                 "duration_ms": round(duration * 1000, 2)}
        self.server.events.log(logging.ERROR if status == 500 else logging.INFO, json.dumps(event))
        # FileHandler.emit flushes the complete newline-delimited event before returning.
        return self.respond(status, json.dumps(event).encode(), "application/json")

    def log_message(self, *args):
        pass  # Only the bounded, structured event above is collected.


def make_server(address, log_file):
    path = Path(log_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(address, DemoHandler)
    server.metrics = Metrics()
    server.events = logging.Logger("demo", logging.INFO)
    handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2)
    handler.setFormatter(logging.Formatter("%(message)s"))
    server.events.addHandler(handler)
    return server


if __name__ == "__main__":
    server = make_server(("0.0.0.0", 8080), os.getenv("LOG_FILE", "./app.log"))
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
