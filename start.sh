#!/usr/bin/env bash
# Starts the API and web app. Run Ollama and ComfyUI separately (see README).
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Python 3.10+ required (brew install python@3.12, then PYTHON=python3.12 ./start.sh)"; exit 1; }
command -v npm >/dev/null || { echo "Node.js 20+ required (brew install node)"; exit 1; }
[ -d backend/.venv ] || "$PY" -m venv backend/.venv
backend/.venv/bin/pip install -q -r backend/requirements.txt
[ -d frontend/node_modules ] || (cd frontend && npm install)
export NEXT_TELEMETRY_DISABLED=1
(cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) &
API=$!
trap 'kill $API 2>/dev/null || true' EXIT INT TERM
(cd frontend && npm run dev)
