#!/usr/bin/env bash
# make lint — ruff (Python), shellcheck (bash), yamllint (YAML). No cluster, no Docker.
# Same versions locally and in CI: requirements-lint.txt.
source "$(dirname "$0")/lib.sh"
venv=app/api/.venv
if [ ! -d "$venv" ]; then
  log "creating $venv"
  python -m venv "$venv"
fi
bin="$venv/bin"; [ -d "$bin" ] || bin="$venv/Scripts"
"$bin/python" -m pip install -q --disable-pip-version-check -r requirements-lint.txt

status=0
log "ruff (ruff.toml)"
"$bin/python" -m ruff check . || status=1

log "shellcheck scripts/*.sh"
"$bin/shellcheck" -x -P scripts scripts/*.sh || status=1

log "yamllint (.yamllint.yaml)"
"$bin/python" -m yamllint . || status=1

# Run all three before failing, so one run shows every problem.
[ "$status" -eq 0 ] || fail "lint failed: see the messages above"
ok "lint: ruff, shellcheck and yamllint passed"
