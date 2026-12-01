#!/usr/bin/env bash
# make down — delete the cluster and its registry. drills/ on the host is kept.
source "$(dirname "$0")/lib.sh"

command -v k3d >/dev/null 2>&1 || fail "k3d not found"
if cluster_exists; then
  log "deleting cluster '${CLUSTER_NAME}'"
  k3d cluster delete "$CLUSTER_NAME"
else
  ok "no cluster to delete"
fi
k3d registry delete "faultline-registry" >/dev/null 2>&1 || true
ok "done"
