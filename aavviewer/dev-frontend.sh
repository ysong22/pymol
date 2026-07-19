#!/usr/bin/env bash
# Start the AAV Viewer frontend (Vite dev server).
set -euo pipefail
cd "$(dirname "$0")/frontend"
[ -d node_modules ] || npm install
exec npm run dev
