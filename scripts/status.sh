#!/usr/bin/env bash
# make status — health of the cluster and of each plane that exists so far.
source "$(dirname "$0")/lib.sh"

require_tools
cluster_exists || fail "no cluster. Run 'make up'."

rc=0
log "nodes"
kc get nodes

log "namespaces"
for ns in shop traffic observability faultline-system; do
  if kc get ns "$ns" >/dev/null 2>&1; then ok "$ns"; else echo "MISSING $ns"; rc=1; fi
done

log "observability pods"
kc -n observability get pods
not_ready="$(kc -n observability get pods --no-headers 2>/dev/null | awk '{split($2,a,"/"); if (a[1]!=a[2] && $3!="Completed") print $1}')"
if [ -n "$not_ready" ]; then echo "NOT READY: $not_ready"; rc=1; fi

log "Grafana"
if curl -fsS "${GRAFANA_URL}/api/health" >/dev/null; then ok "${GRAFANA_URL}"; else echo "UNREACHABLE ${GRAFANA_URL}"; rc=1; fi

log "shop pods"
kc -n shop get pods
not_ready="$(kc -n shop get pods --no-headers 2>/dev/null | awk '{split($2,a,"/"); if (a[1]!=a[2] && $3!="Completed") print $1}')"
if [ -n "$not_ready" ]; then echo "NOT READY: $not_ready"; rc=1; fi
if curl -fsS "${SHOP_URL}/products?limit=1" >/dev/null; then ok "${SHOP_URL}/products"; else echo "UNREACHABLE ${SHOP_URL}/products"; rc=1; fi

log "API audit log"
if docker exec "k3d-${CLUSTER_NAME}-server-0" test -s /var/lib/rancher/k3s/server/logs/audit.log; then
  ok "audit log is being written"
else
  echo "audit log missing or empty"; rc=1
fi

log "image caches"
bash scripts/cache.sh status || rc=1

exit $rc
