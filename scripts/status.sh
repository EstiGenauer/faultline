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

# The report CronJob is background noise on purpose (03 §5). Measured in R9: after a
# cluster stop/start, k3s' CronJob controller stopped scheduling it for 1 h 40 min
# until the CronJob was updated. Flag a schedule older than 20 min.
last="$(kc -n shop get cronjob report-cron -o jsonpath='{.status.lastScheduleTime}' 2>/dev/null || true)"
if [ -n "$last" ]; then
  age=$(( $(date -u +%s) - $(date -u -d "$last" +%s) ))
  if [ "$age" -le 1200 ]; then ok "report-cron scheduled $((age / 60)) min ago"
  else echo "report-cron last scheduled $((age / 60)) min ago (expected every 15). Unstick: kubectl -n shop annotate cronjob report-cron faultline.dev/kick=\"\$(date +%s)\" --overwrite"; rc=1; fi
fi

log "simulated customers (ns: traffic)"
if kc -n traffic get deployment/k6 >/dev/null 2>&1; then
  ready="$(kc -n traffic get deployment/k6 -o jsonpath='{.status.readyReplicas}')"
  if [ "${ready:-0}" = 1 ]; then ok "k6 baseline running"; else echo "k6 NOT RUNNING (kubectl -n traffic logs deploy/k6)"; rc=1; fi
else
  echo "k6 not deployed (make traffic)"; rc=1
fi

log "API audit log"
if docker exec "k3d-${CLUSTER_NAME}-server-0" test -s /var/lib/rancher/k3s/server/logs/audit.log; then
  ok "audit log is being written"
else
  echo "audit log missing or empty"; rc=1
fi

log "image caches"
bash scripts/cache.sh status || rc=1

exit $rc
