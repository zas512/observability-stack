"""Check the running stack; waits for scraping and log delivery."""
import argparse
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError, URLError

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--demo", default="http://127.0.0.1:8080")
parser.add_argument("--prometheus", default="http://127.0.0.1:9090")
parser.add_argument("--loki", default="http://127.0.0.1:3100")
args = parser.parse_args()

def get(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)

def wait_for(check, message):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            if check():
                print(message)
                return
        except (URLError, TimeoutError, ValueError, KeyError):
            pass
        time.sleep(2)
    raise SystemExit(f"Timed out: {message}")

wait_for(lambda: get(args.demo + "/ok")["status"] == 200, "Demo returns 200")
try:
    urlopen(args.demo + "/fail", timeout=5).close()
    raise SystemExit("Expected an HTTP 500")
except HTTPError as error:
    if error.code != 500:
        raise
    error.close()

def metric():
    query = urlencode({"query": 'sum(demo_http_requests_total{job="demo",status="500"})'})
    rows = get(args.prometheus + "/api/v1/query?" + query)["data"]["result"]
    return rows and float(rows[0]["value"][1]) >= 1

def logs():
    query = urlencode({"query": '{service="demo"} | json | status = 500', "limit": 10})
    return bool(get(args.loki + "/loki/api/v1/query_range?" + query)["data"]["result"])

wait_for(metric, "Prometheus has failure counter")
wait_for(logs, "Loki contains failed-request logs")
