#!/bin/sh
set -eu

PYTHON_BIN="${PYTHON_BIN:-/usr/local/bin/python3.12}"
PORT="${PORT:-8902}"

if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3)"
fi

if [ ! -x .venv/bin/python ]; then
  "$PYTHON_BIN" -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install --prefer-binary -r requirements.txt
.venv/bin/python -m pip check

exec .venv/bin/gunicorn \
  --bind "0.0.0.0:$PORT" \
  --workers 1 \
  --worker-class gthread \
  --threads 4 \
  --timeout 120 \
  app:app