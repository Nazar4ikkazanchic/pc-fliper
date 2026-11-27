#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null || { echo 'Встановіть Python 3.11+ і додайте його до PATH.'; exit 1; }
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,11), "Потрібен Python 3.11+"'
if [ ! -x .venv/bin/python ]; then "$PYTHON" -m venv .venv; fi
PY=.venv/bin/python
"$PY" -m pip install -r backend/requirements.txt
command -v npm >/dev/null || { echo 'Встановіть Node.js 20+ (npm).'; exit 1; }
(cd frontend && npm ci && npm run build)
export PYTHONPATH="$PWD/backend${PYTHONPATH:+:$PYTHONPATH}"
export PORT="${PORT:-8000}"
echo "Відкрийте http://localhost:$PORT ; код доступу буде надруковано нижче."
exec "$PY" backend/app/run.py
