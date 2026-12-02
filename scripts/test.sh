#!/usr/bin/env bash
# make test — unit tests for the shop API (no cluster needed).
source "$(dirname "$0")/lib.sh"
cd app/api
if [ ! -d .venv ]; then
  log "creating app/api/.venv"
  python -m venv .venv
fi
py=.venv/bin/python; [ -x "$py" ] || py=.venv/Scripts/python
"$py" -m pip install -q -r requirements-dev.txt
"$py" -m pytest -q
