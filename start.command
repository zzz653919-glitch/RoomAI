#!/bin/sh
# INTERIA AI ni ishga tushirish (macOS / Linux). Python 3.11+ kerak.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
if [ -f .env ]; then set -a; . ./.env; set +a; fi
cd backend
echo "Brauzerda oching: http://localhost:8000"
exec python -m uvicorn app.main:app --port 8000
