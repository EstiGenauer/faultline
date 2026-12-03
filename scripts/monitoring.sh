#!/usr/bin/env bash
# make monitoring — Plane B as code: edge metrics (Traefik), synthetic journey probes
# (blackbox-exporter), SLO / warning / platform alert rules, and Grafana dashboards.
# Safe to run again.
#
# The rule files in monitoring/prometheus/rules/ are plain Prometheus rule files, so
# promtool tests them as they are (make test). Here each file is wrapped into a
# PrometheusRule object for the operator: one source, no copy to drift.
source "$(dirname "$0")/lib.sh"

require_tools
cluster_exists || fail "no cluster. Run 'make up' first."

# 1. Edge: per-router metrics and SLO latency buckets on k3s' Traefik.
log "configuring the edge (Traefik metrics)"
kc apply -f infra/k8s/base/edge/traefik.yaml >/dev/null
ok "Traefik: router metrics, buckets 0.1 … 10 s with an exact 0.8 s edge"

# 2. Synthetic probes.
log "deploying journey probes (blackbox-exporter)"
kc -n observability create configmap blackbox-config --from-file=blackbox.yaml=monitoring/blackbox/blackbox.yaml \
  --dry-run=client -o yaml | kc apply -f - >/dev/null
kc apply -n observability -f infra/k8s/base/observability/blackbox-exporter.yaml >/dev/null
# A config change alone does not restart the pod: stamp its hash on the template.
sha="$(sha256sum monitoring/blackbox/blackbox.yaml | cut -c1-16)"
kc -n observability patch deployment/blackbox-exporter --type merge \
  -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"faultline.dev/config-sha\":\"${sha}\"}}}}}" >/dev/null
kc -n observability rollout status deployment/blackbox-exporter --timeout=180s >/dev/null \
  || fail "blackbox-exporter not ready. Try: kubectl -n observability logs deploy/blackbox-exporter"
ok "probes: browse, checkout (every 15 s, router shop-probe)"

# 3. Alert and recording rules.
log "loading alert rules"
names=()
for file in monitoring/prometheus/rules/*.yaml; do
  name="faultline-$(basename "$file" .yaml)"
  names+=("$name")
  {
    printf 'apiVersion: monitoring.coreos.com/v1\nkind: PrometheusRule\nmetadata:\n'
    printf '  name: %s\n  namespace: observability\n' "$name"
    printf '  labels: { app.kubernetes.io/part-of: faultline }\n'
    printf '  annotations: { faultline.dev/source: "%s" }\nspec:\n' "$file"
    sed 's/^/  /' "$file"
  } | kc apply -f - >/dev/null || fail "rule file ${file} was rejected (run 'make test' for promtool's reason)"
done
# Remove rule objects whose file was deleted.
for existing in $(kc -n observability get prometheusrules -l app.kubernetes.io/part-of=faultline -o name); do
  keep=0
  for n in "${names[@]}"; do [ "$existing" = "prometheusrule.monitoring.coreos.com/$n" ] && keep=1; done
  [ "$keep" = 1 ] || { kc -n observability delete "$existing" >/dev/null; ok "removed ${existing}"; }
done
ok "${#names[@]} rule files loaded"

# 4. Dashboards: the Grafana sidecar picks up ConfigMaps labelled grafana_dashboard.
log "loading dashboards"
for file in monitoring/grafana/dashboards/*.json; do
  [ -e "$file" ] || continue
  name="faultline-dashboard-$(basename "$file" .json)"
  kc -n observability create configmap "$name" --from-file="$(basename "$file")=$file" \
    --dry-run=client -o yaml | kc label --local -f - grafana_dashboard=1 app.kubernetes.io/part-of=faultline -o yaml \
    | kc apply -f - >/dev/null
done
ok "dashboards loaded (Grafana folder: General)"
