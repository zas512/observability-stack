"""Generate bounded, repeatable local traffic."""
import argparse
import time
from urllib.request import urlopen
from urllib.error import HTTPError

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", default="http://127.0.0.1:8080")
parser.add_argument("--mode", choices=["healthy", "errors", "slow"], default="healthy")
parser.add_argument("--seconds", type=int, default=60)
args = parser.parse_args()
if not 1 <= args.seconds <= 600:
    parser.error("--seconds must be between 1 and 600")
routes = {"healthy": ["/ok"], "errors": ["/ok", "/fail", "/fail"], "slow": ["/slow"]}
end = time.monotonic() + args.seconds
count = 0
while time.monotonic() < end:
    route = routes[args.mode][count % len(routes[args.mode])]
    try:
        with urlopen(args.url.rstrip("/") + route, timeout=3):
            pass
    except HTTPError as exc:
        if exc.code != 500 or route != "/fail":
            raise
        exc.close()
    count += 1
    time.sleep(0.1)
print(f"{count} requests completed in {args.mode} mode")
