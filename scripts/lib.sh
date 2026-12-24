#!/usr/bin/env bash
# Shared settings and helpers for Faultline scripts.
# The settings below are used by the scripts that source this file, not here.
# shellcheck disable=SC2034
set -euo pipefail
# Git Bash on Windows rewrites /unix/paths in arguments (breaks docker exec). Turn that off.
export MSYS_NO_PATHCONV=1

CLUSTER_NAME="faultline"
KUBE_CONTEXT="k3d-${CLUSTER_NAME}"
KPS_VERSION="${KPS_VERSION:-94.3.0}"          # kube-prometheus-stack chart, pinned
GRAFANA_URL="http://grafana.localhost:8080"
SHOP_URL="http://shop.localhost:8080"
RABBITMQ_URL="http://rabbitmq.localhost:8080"
REGISTRY_HOST="localhost:5001"                # k3d registry as seen from the host

# Shop image versions (Plane A). A tag is a release and is never rebuilt in place.
API_VERSION="1.7.2"
PAYMENTS_SIM_VERSION="1.0.0"
WORKER_VERSION="1.4.0"
EMAIL_SIM_VERSION="1.0.0"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

log()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m ok\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mERR\033[0m %s\n' "$*" >&2; exit 1; }

kc()   { kubectl --context "$KUBE_CONTEXT" "$@"; }

require_tools() {
  local missing=()
  for t in docker k3d kubectl helm; do
    command -v "$t" >/dev/null 2>&1 || missing+=("$t")
  done
  [ ${#missing[@]} -eq 0 ] || fail "missing tools: ${missing[*]} (see README → Prerequisites)"
  docker info >/dev/null 2>&1 || fail "Docker is not running. Start Docker Desktop and retry."
}

cluster_exists() {
  # Not `k3d ... | grep -q`: with pipefail, grep -q exiting early can SIGPIPE k3d
  # and turn a match into a failure (SC2337).
  grep -q "\"name\": *\"${CLUSTER_NAME}\"" <<<"$(k3d cluster list -o json 2>/dev/null)"
}
