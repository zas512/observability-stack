#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
command -v docker >/dev/null || { echo "Install Docker and the Compose plugin." >&2; exit 1; }
docker compose version >/dev/null
if [[ ! -f .env ]]; then
  umask 077
  printf 'GRAFANA_ADMIN_PASSWORD=%s\n' "$(python3 -c 'import secrets; print(secrets.token_hex(24))')" > .env
fi
docker compose up -d --build
printf 'Grafana admin password is stored in .env (user: admin).\n'
docker compose ps
