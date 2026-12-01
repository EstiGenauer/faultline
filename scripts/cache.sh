#!/usr/bin/env bash
# Pull-through image caches that survive `make down` (D-046).
#
# Why: `make down` deletes the k3d nodes and every image they downloaded. Without a
# cache, each `make up` re-downloads ~1 GB (8+ minutes for Grafana alone on the
# builder's connection). Each cache is a registry in proxy mode: the first pull goes
# to the internet and is stored; later pulls are served locally.
#
# Usage: cache.sh up | down | status
source "$(dirname "$0")/lib.sh"

CACHE_NETWORK="faultline-net"
REGISTRY_IMAGE="registry:3.0.0"   # pinned

# name|upstream
CACHES=(
  "faultline-cache-docker-io|https://registry-1.docker.io"
  "faultline-cache-quay-io|https://quay.io"
  "faultline-cache-ghcr-io|https://ghcr.io"
  "faultline-cache-registry-k8s-io|https://registry.k8s.io"
)

cache_up() {
  docker network inspect "$CACHE_NETWORK" >/dev/null 2>&1 \
    || { docker network create "$CACHE_NETWORK" >/dev/null && ok "created network $CACHE_NETWORK"; }
  for entry in "${CACHES[@]}"; do
    name="${entry%%|*}"; upstream="${entry#*|}"
    if [ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null)" = "true" ]; then
      continue
    elif docker inspect "$name" >/dev/null 2>&1; then
      docker start "$name" >/dev/null
    else
      docker run -d --name "$name" --restart unless-stopped \
        --network "$CACHE_NETWORK" \
        -v "${name}-data:/var/lib/registry" \
        -e REGISTRY_PROXY_REMOTEURL="$upstream" \
        -e REGISTRY_PROXY_TTL=720h \
        -e OTEL_TRACES_EXPORTER=none \
        "$REGISTRY_IMAGE" >/dev/null
    fi
  done
  ok "image caches running (they persist across 'make down')"
}

cache_down() {
  for entry in "${CACHES[@]}"; do
    name="${entry%%|*}"
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker volume rm "${name}-data" >/dev/null 2>&1 || true
  done
  docker network rm "$CACHE_NETWORK" >/dev/null 2>&1 || true
  ok "image caches and their data removed"
}

cache_status() {
  for entry in "${CACHES[@]}"; do
    name="${entry%%|*}"
    if [ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null)" = "true" ]; then
      ok "$name"
    else
      echo "DOWN $name"; return 1
    fi
  done
}

case "${1:-up}" in
  up) cache_up ;;
  down) cache_down ;;
  status) cache_status ;;
  *) fail "usage: cache.sh up|down|status" ;;
esac
