#!/usr/bin/env bash
# make test — unit tests for the shop api, the worker and the k6 libraries (no cluster needed).
source "$(dirname "$0")/lib.sh"
cd app/api
if [ ! -d .venv ]; then
  log "creating app/api/.venv"
  python -m venv .venv
fi
py=.venv/bin/python; [ -x "$py" ] || py=.venv/Scripts/python
"$py" -m pip install -q -r requirements-dev.txt -r ../worker/requirements.txt
"$py" -m pytest -q tests ../worker/tests

cd "$REPO_ROOT"

# k6: offline unit tests for the caps and the curve, then check that every profile
# loads and passes the limits.json guard. Skipped if k6 is not installed.
if command -v k6 >/dev/null 2>&1; then
  log "k6 $(k6 version | awk '{print $2}'): load-tests"
  k6 run --no-usage-report -q load-tests/tests/unit.js >/dev/null || fail "load-tests/tests/unit.js failed. Run it directly to see which check."
  for profile in load-tests/profiles/*.js; do
    k6 inspect "$profile" >/dev/null || fail "$profile does not load or breaks limits.json"
  done
  ok "load-tests: unit checks passed, profiles within limits.json"
else
  echo "    (k6 not installed: load-tests checks skipped. See README → Prerequisites.)"
fi

# Prometheus rules: syntax check + promtool unit tests (02 §4.3 mandatory cases).
# Uses a local promtool if installed, otherwise the same Prometheus image the
# cluster runs (Docker, no cluster needed).
PROM_IMAGE="quay.io/prometheus/prometheus:v3.16.0-distroless"
if command -v promtool >/dev/null 2>&1; then
  run_promtool() { (cd monitoring/prometheus/tests && promtool "$@"); }
elif docker info >/dev/null 2>&1; then
  mount_dir="$(cd monitoring && (pwd -W 2>/dev/null || pwd))"
  run_promtool() { docker run --rm -v "${mount_dir}:/monitoring:ro" -w /monitoring/prometheus/tests --entrypoint promtool "$PROM_IMAGE" "$@"; }
else
  run_promtool() { return 127; }
fi
if run_promtool --version >/dev/null 2>&1; then
  log "promtool: alert rules"
  rule_files=(); for f in monitoring/prometheus/rules/*.yaml; do rule_files+=("../rules/$(basename "$f")"); done
  test_files=(); for f in monitoring/prometheus/tests/*.test.yaml; do test_files+=("$(basename "$f")"); done
  run_promtool check rules "${rule_files[@]}" >/dev/null || fail "promtool check rules failed. Run: promtool check rules monitoring/prometheus/rules/*.yaml"
  out="$(run_promtool test rules "${test_files[@]}" 2>&1)" || { echo "$out"; fail "promtool rule tests failed"; }
  ok "alert rules: syntax ok, unit tests passed ($(grep -c '^  - name:' monitoring/prometheus/tests/*.test.yaml | awk -F: '{s+=$NF} END {print s}') cases)"
else
  echo "    (no promtool and no Docker: alert rule tests skipped)"
fi

# Dashboards are generated from monitoring/grafana/build_dashboards.py: the committed
# JSON must match the generator.
python monitoring/grafana/build_dashboards.py --check || fail "dashboard JSON out of date"
ok "dashboards: JSON matches build_dashboards.py"
