#!/usr/bin/env bash
# make shop — build the shop images (if missing), push them to the local registry,
# and deploy Plane A (postgres, rabbitmq, payments-sim, email-sim, api, worker,
# report-cron, edge routes) into ns: shop.
# Safe to run again. Image tags are immutable: an existing tag is never rebuilt
# unless FORCE_BUILD=1.
source "$(dirname "$0")/lib.sh"

require_tools
cluster_exists || fail "no cluster. Run 'make up' first."

# image name | build context | version
IMAGES=(
  "api|app/api|${API_VERSION}"
  "payments-sim|app/payments-sim|${PAYMENTS_SIM_VERSION}"
  "worker|app/worker|${WORKER_VERSION}"
  "email-sim|app/email-sim|${EMAIL_SIM_VERSION}"
)

# 1. Manifests must deploy exactly the versions we build.
for entry in "${IMAGES[@]}"; do
  IFS='|' read -r name _ version <<<"$entry"
  grep -rq "faultline/${name}:${version}" infra/k8s/base/shop \
    || fail "infra/k8s/base/shop does not reference faultline/${name}:${version} (update scripts/lib.sh or the manifest)"
done

# 2. Build and push.
rebuilt=()
for entry in "${IMAGES[@]}"; do
  IFS='|' read -r name context version <<<"$entry"
  ref="${REGISTRY_HOST}/faultline/${name}:${version}"
  # Shell redirect, not `curl -o /dev/null`: Windows curl cannot open /dev/null (D-044).
  if [ "${FORCE_BUILD:-0}" != "1" ] && curl -fs \
       -H 'Accept: application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json' \
       "http://${REGISTRY_HOST}/v2/faultline/${name}/manifests/${version}" >/dev/null 2>&1; then
    ok "image faultline/${name}:${version} already in the registry"
    continue
  fi
  log "building faultline/${name}:${version}"
  docker build -q --build-arg "APP_VERSION=${version}" -t "$ref" "$context" >/dev/null
  docker push -q "$ref" >/dev/null
  ok "pushed ${ref}"
  rebuilt+=("$name|$version")
done

# A rebuilt tag is a different image under the same name. Nodes never re-pull a tag
# they already have (imagePullPolicy IfNotPresent), and a node cannot drop an image
# that a running container uses. So: stop the Deployment, evict the tag from every
# node, and let the apply below start it again from the new image (D-050).
# Dev-only override: it causes a short outage of that component.
if [ "${FORCE_BUILD:-0}" = "1" ] && [ ${#rebuilt[@]} -gt 0 ]; then
  for item in "${rebuilt[@]}"; do
    IFS='|' read -r name _ <<<"$item"
    if kc -n shop get "deployment/$name" >/dev/null 2>&1; then
      kc -n shop scale "deployment/$name" --replicas=0 >/dev/null
      kc -n shop wait --for=delete pod -l "app=$name" --timeout=120s >/dev/null 2>&1 || true
    fi
  done
  for node in $(docker ps --format '{{.Names}}' --filter "name=k3d-${CLUSTER_NAME}-" | grep -E -- '-(server|agent)-[0-9]+$'); do
    for item in "${rebuilt[@]}"; do
      IFS='|' read -r name version <<<"$item"
      docker exec "$node" crictl rmi "faultline-registry:5000/faultline/${name}:${version}" >/dev/null 2>&1 || true
    done
  done
  ok "evicted rebuilt tags from node image caches"
fi

# 3. Secrets and files (created outside kustomize: random passwords, files from app/).
for secret in postgres-auth rabbitmq-auth; do
  if ! kc -n shop get secret "$secret" >/dev/null 2>&1; then
    pw="$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24 || true)"
    kc -n shop create secret generic "$secret" --from-literal=password="$pw" >/dev/null
    ok "created secret ${secret}"
  fi
done
kc -n shop create configmap shop-db-schema --from-file=schema.sql=app/db/schema.sql \
  --dry-run=client -o yaml | kc apply -f - >/dev/null
kc -n shop create configmap report-sql --from-file=finance-report.sql=app/report-cron/finance-report.sql \
  --dry-run=client -o yaml | kc apply -f - >/dev/null
kc -n shop create configmap postgres-exporter-queries --from-file=queries.yaml=monitoring/postgres-exporter/queries.yaml \
  --dry-run=client -o yaml | kc apply -f - >/dev/null

# 4. Deploy.
log "deploying the shop (ns: shop)"
kc apply -k infra/k8s/base/shop >/dev/null
kc -n shop rollout status statefulset/postgres --timeout=300s >/dev/null || fail "postgres not ready. Run 'make status'."
kc -n shop rollout status statefulset/rabbitmq --timeout=600s >/dev/null || fail "rabbitmq not ready. Run 'make status'."
for d in payments-sim email-sim api worker postgres-exporter; do
  kc -n shop rollout status "deployment/$d" --timeout=300s >/dev/null || fail "$d not ready. Try: kubectl -n shop logs deploy/$d"
done
ok "shop deployed: api ${API_VERSION}, worker ${WORKER_VERSION}, payments-sim ${PAYMENTS_SIM_VERSION}, email-sim ${EMAIL_SIM_VERSION}"

# 5. Smoke test through the edge, like a customer.
for _ in $(seq 1 24); do
  if curl -fsS "${SHOP_URL}/products?limit=1" >/dev/null; then
    ok "shop answers at ${SHOP_URL}/products"
    exit 0
  fi
  sleep 5
done
fail "shop did not answer at ${SHOP_URL}/products within 2 minutes"
