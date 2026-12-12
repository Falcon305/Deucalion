#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose up -d --wait
uv sync --frozen
npm --prefix web ci --no-audit --no-fund
source .venv/bin/activate
python -c 'from sandbox import initialize; initialize()'
until python -c 'import socket; socket.create_connection(("localhost",17233),1).close()' 2>/dev/null; do sleep 1; done
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
python sandbox.py &
python worker.py &
uvicorn api:app --port 18080 &
web/node_modules/.bin/next dev web --hostname 127.0.0.1 &
wait -n
