#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python3 -m unittest discover -s tests -v
docker compose --env-file .env config --quiet
docker compose run --rm --no-deps --entrypoint promtool prometheus check config /etc/prometheus/prometheus.yml
docker compose run --rm --no-deps -v "$PWD/tests:/tests:ro" --entrypoint promtool prometheus test rules /tests/alerts.test.yaml
docker compose run --rm --no-deps alloy validate /etc/alloy/config.alloy
docker compose run --rm --no-deps loki -config.file=/etc/loki/config.yaml -verify-config=true
