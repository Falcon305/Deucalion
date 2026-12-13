#!/usr/bin/env bash
# Single-host workspace sandbox. All listeners are private to this machine.
set -euo pipefail
: "${DEUCALION_ACCESS_FILE:?Set DEUCALION_ACCESS_FILE to the provisioned workspace directory file}"
: "${DEUCALION_DB_FILE:?Set DEUCALION_DB_FILE to a private password file}"
DEUCALION_ACCESS_FILE="$(realpath -e "$DEUCALION_ACCESS_FILE")"
DEUCALION_DB_FILE="$(realpath -e "$DEUCALION_DB_FILE")"
export DEUCALION_ACCESS_FILE DEUCALION_DB_FILE
cd "$(dirname "$0")"
unset DEUCALION_CONNECTED DEUCALION_MODEL DEUCALION_GITHUB_TOKEN SLACK_SIGNING_SECRET OPENAI_API_KEY DATABASE_URL
uv sync --frozen
source .venv/bin/activate
python - <<'PY'
import os
import re
from pathlib import Path
from access import directory
for name in ("DEUCALION_ACCESS_FILE","DEUCALION_DB_FILE"):
    path=Path(os.environ[name])
    if path.is_relative_to(Path.cwd()) or path.stat().st_mode & 0o077:
        raise SystemExit(f"Keep {name} outside the repository with owner-only permissions.")
if not re.fullmatch(r"[A-Za-z0-9_-]{32,120}",Path(os.environ["DEUCALION_DB_FILE"]).read_text().strip()):
    raise SystemExit("Use a randomly generated URL-safe database password of 32 to 120 characters.")
if not any(m.reviews for m in directory().members):
    raise SystemExit("Provision an owner or admin before startup.")
PY
npm --prefix web ci --no-audit --no-fund
npm --prefix web run build
docker compose -f compose.private.yaml up -d --wait
export DATABASE_URL="postgresql://postgres:$(cat "$DEUCALION_DB_FILE")@127.0.0.1:55432/postgres"
python -c 'from sandbox import initialize; initialize()'
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
python sandbox.py &
python worker.py &
uvicorn api:app --host 127.0.0.1 --port 18080 &
api_pid=$!
for _ in {1..60}; do
    kill -0 "$api_pid"
    status=$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 http://127.0.0.1:18080/api/session || true)
    if [[ "$status" == 401 ]]; then break; fi
    sleep 1
done
if [[ "$status" != 401 ]]; then
    echo "Workspace authentication unavailable. Refusing to start the dashboard." >&2
    exit 1
fi
unset DATABASE_URL DEUCALION_ACCESS_FILE DEUCALION_DB_FILE
web/node_modules/.bin/next start web --hostname 127.0.0.1 &
wait -n
