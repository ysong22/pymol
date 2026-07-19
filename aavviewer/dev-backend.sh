#!/usr/bin/env bash
# Start the AAV Viewer backend (FastAPI + uvicorn) with hot reload.
set -euo pipefail
cd "$(dirname "$0")/backend"

if [ ! -d ".venv" ]; then
  echo "Creating virtualenv..."
  python3 -m venv .venv
  ./.venv/bin/pip install --upgrade pip >/dev/null
  ./.venv/bin/pip install -r requirements.txt
fi

exec ./.venv/bin/uvicorn app.main:app --reload --port 8000
