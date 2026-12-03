#!/usr/bin/env bash
# make up — create the k3d cluster and deploy everything that exists so far.
# Safe to run again: every step is idempotent.
source "$(dirname "$0")/lib.sh"

require_tools

# 0. Image caches (persist across make down, D-046)
bash scripts/cache.sh up

# 1. Cluster
if cluster_exists; then
  ok "cluster '${CLUSTER_NAME}' already exists"
  k3d cluster start "$CLUSTER_NAME" >/dev/null 2>&1 || true
else
  log "creating k3d cluster '${CLUSTER_NAME}' (1 server + 2 agents)"
  k3d cluster create --config infra/k3d/cluster.yaml
fi
kc wait --for=condition=Ready nodes --all --timeout=180s >/dev/null
ok "nodes ready"

# 2. Namespaces
log "applying base manifests"
kc apply -k infra/k8s/base >/dev/null
ok "namespaces: shop, traffic, observability, faultline-system"

# 3. Grafana admin secret (random password, lives only in the cluster)
if ! kc -n observability get secret grafana-admin >/dev/null 2>&1; then
  pw="$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 20 || true)"
  kc -n observability create secret generic grafana-admin \
    --from-literal=admin-user=admin --from-literal=admin-password="$pw" >/dev/null
  ok "created Grafana admin secret"
fi

# 4. Observability stack
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null 2>&1 || true
helm repo update prometheus-community >/dev/null
log "installing kube-prometheus-stack ${KPS_VERSION} (first run downloads ~1 GB; later runs ~4 min)"
# On a first run with empty caches, slow image downloads can exceed a Deployment's
# 10-minute progress deadline. The install is idempotent, so retry instead of failing.
for attempt in 1 2 3; do
  if helm upgrade --install kps prometheus-community/kube-prometheus-stack \
      --kube-context "$KUBE_CONTEXT" \
      --namespace observability \
      --version "$KPS_VERSION" \
      --values infra/helm-values/kube-prometheus-stack.yaml \
      --wait --timeout 20m >/dev/null; then
    break
  fi
  [ "$attempt" -lt 3 ] || fail "observability stack not ready after 3 attempts. Run 'make status'."
  log "not ready yet (images still downloading?), retry ${attempt}/2"
  kc -n observability rollout restart deployment >/dev/null 2>&1 || true
done
ok "observability stack deployed"

# 5. Grafana must answer through the ingress (P0 exit criterion)
log "waiting for Grafana at ${GRAFANA_URL}"
for _ in $(seq 1 60); do
  if curl -fsS "${GRAFANA_URL}/api/health" >/dev/null; then
    ok "Grafana is reachable"
    grafana_ok=1
    break
  fi
  sleep 5
done
[ "${grafana_ok:-0}" = 1 ] || fail "Grafana did not answer at ${GRAFANA_URL} within 5 minutes. Run 'make status'."

# 6. The shop (Plane A)
bash scripts/shop.sh

# 7. Simulated customers (hidden part of Plane A)
bash scripts/traffic.sh

# 8. SLIs, probes, alert rules, dashboards (Plane B as code)
bash scripts/monitoring.sh

echo
echo "  Shop:     ${SHOP_URL}/products"
echo "  Grafana:  ${GRAFANA_URL}  (user admin, password: make grafana-password)"
