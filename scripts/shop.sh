#!/usr/bin/env bash
# make shop — build the shop images (if missing), push them to the local registry,
# and deploy Plane A (postgres, payments-sim, api, edge routes) into ns: shop.
# Safe to run again. Image tags are immutable: an existing tag is never rebuilt
# unless FORCE_BUILD=1.
source "$(dirname "$0")/lib.sh"

require_tools
cluster_exists || fail "no cluster. Run 'make up' first."

# image name | build context | version
IMAGES=(
  "api|app/api|${API_VERSION}"
  "payments-sim|app/payments-sim|${PAYMENTS_SIM_VERSION}"
)

# 1. Manifests must deploy exactly the versions we build.
for entry in "${IMAGES[@]}"; do
  IFS='|' read -r name _ version <<<"$entry"
  grep -rq "faultline/${name}:${version}" infra/k8s/base/shop \
    || fail "infra/k8s/base/shop does not reference faultline/${name}:${version} (update scripts/lib.sh or the manifest)"
done

# 2. Build and push.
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
done

# 3. Secret and schema (created outside kustomize: random password, file from app/db).
if ! kc -n shop get secret postgres-auth >/dev/null 2>&1; then
  pw="$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24 || true)"
  kc -n shop create secret generic postgres-auth --from-literal=password="$pw" >/dev/null
  ok "created Postgres password secret"
fi
kc -n shop create configmap shop-db-schema --from-file=schema.sql=app/db/schema.sql \
  --dry-run=client -o yaml | kc apply -f - >/dev/null

# 4. Deploy.
log "deploying the shop (ns: shop)"
kc apply -k infra/k8s/base/shop >/dev/null
kc -n shop rollout status statefulset/postgres --timeout=300s >/dev/null || fail "postgres not ready. Run 'make status'."
kc -n shop rollout status deployment/payments-sim --timeout=300s >/dev/null || fail "payments-sim not ready."
kc -n shop rollout status deployment/api --timeout=300s >/dev/null || fail "api not ready. Try: kubectl -n shop logs deploy/api"
ok "shop deployed: api ${API_VERSION}, payments-sim ${PAYMENTS_SIM_VERSION}"

# 5. Smoke test through the edge, like a customer.
for _ in $(seq 1 24); do
  if curl -fsS "${SHOP_URL}/products?limit=1" >/dev/null; then
    ok "shop answers at ${SHOP_URL}/products"
    exit 0
  fi
  sleep 5
done
fail "shop did not answer at ${SHOP_URL}/products within 2 minutes"
