#!/usr/bin/env bash
# make green-check — the P1 exit criterion (01 §6.4): a steady-state run with
# zero pages from noise. Asks Prometheus about the last WINDOW (default 24h):
#   - pages (severity=page): must be none          -> exit 1 otherwise
#   - SLIs: availability / latency / confirmation over the window, against the SLOs
#   - platform alerts, warnings, info: listed (allowed, but worth reading)
#   - how much of the window Prometheus actually has data for
# Usage: make green-check            (24 h)
#        WINDOW=2h make green-check  (a shorter look)
source "$(dirname "$0")/lib.sh"

require_tools
cluster_exists || fail "no cluster. Run 'make up' first."
WINDOW="${WINDOW:-24h}"

# Prometheus through the API server's service proxy: no port-forward needed.
promq() {
  local q
  q="$(python -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1")"
  kc get --raw "/api/v1/namespaces/observability/services/prometheus-operated:9090/proxy/api/v1/query?query=${q}"
}
# Prints "labels value" lines; value rounded.
show() {
  promq "$1" | python -c '
import json, sys
r = json.load(sys.stdin)
if r.get("status") != "success":
    print("   query failed:", r.get("error")); sys.exit()
for s in r["data"]["result"]:
    m = {k: v for k, v in s["metric"].items() if k not in ("__name__", "alertstate")}
    label = " ".join(f"{k}={v}" for k, v in sorted(m.items())) or "-"
    value = float(s["value"][1])
    print(f"   {label}  {value:.4g}")
if not r["data"]["result"]:
    print("   (none)")'
}

log "data coverage over ${WINDOW}"
show "sum(count_over_time(up{job=\"kube-system/traefik\"}[${WINDOW}])) * 15 / 3600"
echo "   ^ hours of edge data (≈ the window if the cluster ran the whole time; scrape every 15 s)"

log "pages fired in the last ${WINDOW} (must be none)"
pages="$(promq "max by (alertname, journey) (max_over_time(ALERTS{severity=\"page\", alertstate=\"firing\"}[${WINDOW}]))" \
  | python -c 'import json,sys; print(len(json.load(sys.stdin)["data"]["result"]))')"
show "max by (alertname, journey) (max_over_time(ALERTS{severity=\"page\", alertstate=\"firing\"}[${WINDOW}]))"

log "SLIs over ${WINDOW} (objective in brackets)"
echo "  checkout success [>= 0.995]";  show "1 - (sum(increase(traefik_router_requests_total{router=~\"shop-shop-checkout-.*@kubernetescrd\", code=~\"5..|429\"}[${WINDOW}])) or vector(0)) / sum(increase(traefik_router_requests_total{router=~\"shop-shop-checkout-.*@kubernetescrd\", code=~\"[23]..|5..|429\"}[${WINDOW}]))"
echo "  checkout <= 0.8 s [>= 0.95]";   show "sum(increase(traefik_router_request_duration_seconds_bucket{router=~\"shop-shop-checkout-.*@kubernetescrd\", code=~\"[23]..\", le=\"0.8\"}[${WINDOW}])) / sum(increase(traefik_router_request_duration_seconds_count{router=~\"shop-shop-checkout-.*@kubernetescrd\", code=~\"[23]..|499\"}[${WINDOW}]))"
echo "  browse success [>= 0.999]";    show "1 - (sum(increase(traefik_router_requests_total{router=~\"shop-shop-browse-.*@kubernetescrd\", code=~\"5..|429\"}[${WINDOW}])) or vector(0)) / sum(increase(traefik_router_requests_total{router=~\"shop-shop-browse-.*@kubernetescrd\", code=~\"[23]..|5..|429\"}[${WINDOW}]))"
echo "  orders confirmed in time [>= 0.99]"; show "1 - (sum(increase(faultline_orders_late_total[${WINDOW}])) or vector(0)) / sum(increase(faultline_orders_paid_total[${WINDOW}]))"

log "other alerts that fired in the last ${WINDOW} (allowed; read them)"
show "max by (alertname, domain, severity) (max_over_time(ALERTS{severity!~\"page|none\", alertstate=\"firing\"}[${WINDOW}]))"

echo
if [ "$pages" = "0" ]; then
  ok "no page fired in the last ${WINDOW}"
else
  fail "${pages} page alert(s) fired in the last ${WINDOW}: steady state is not green"
fi
