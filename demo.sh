#!/usr/bin/env bash
set -euo pipefail
if [[ -v DEUCALION_ACCESS_FILE ]]; then echo "Use ./serve.sh for workspace mode." >&2; exit 1; fi
cd "$(dirname "$0")"
github_token=${DEUCALION_GITHUB_TOKEN:-}
slack_secret=${SLACK_SIGNING_SECRET:-}
unset DEUCALION_GITHUB_TOKEN SLACK_SIGNING_SECRET
if [[ ${DEUCALION_CONNECTED:-0} == 1 ]]; then export COMPOSE_PROFILES=connected; fi
docker compose up -d --wait
uv sync --frozen
npm --prefix web ci --no-audit --no-fund
source .venv/bin/activate
python -c 'from sandbox import initialize; initialize()'
until python -c 'import socket; socket.create_connection(("localhost",17233),1).close()' 2>/dev/null; do sleep 1; done
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
python sandbox.py &
DEUCALION_GITHUB_TOKEN="$github_token" python worker.py &
SLACK_SIGNING_SECRET="$slack_secret" uvicorn api:app --port 18080 &
web/node_modules/.bin/next dev web --hostname 127.0.0.1 &
wait -n
