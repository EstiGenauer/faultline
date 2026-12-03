# monitoring

**Plane:** B (observability half)   **Status:** draft (P1d), deployed and checked against live traffic; 24 h green run (P1e) pending

## Purpose
Everything that decides whether the shop is healthy, as code: where the SLIs are measured, the alert rules and their tests, the synthetic probes, the routing of alerts, and the dashboards. A page from Faultline must mean "customers are hurting now, and it is not going away by itself" (D-025). Faultline's own failures must never look like the learner's incident (D-027).

## What exists today

| Path | What it does |
|---|---|
| `prometheus/rules/recording-sli.yaml` | SLI recording rules for SLO-1…4, 5 m and 30 m windows (03 §1.4). Edge SLIs per Traefik router, SLO-3 from the database |
| `prometheus/rules/slo-pages.yaml` | The 5 page alerts: `CheckoutAvailabilityBurnFast`, `CheckoutLatencyBurnFast`, `BrowseAvailabilityBurnFast`, `OrderConfirmationDelayed`, `ShopJourneyUnreachable` |
| `prometheus/rules/platform.yaml` | `domain=platform`: `SLIMissing` (×3), `SLISourceScrapeFailing`, `TrafficGeneratorDegraded` |
| `prometheus/rules/warnings-shop.yaml` | `domain=shop` info and warnings: `SLILowTraffic` (×3), `PostgresDown`, `PostgresSlowQueries`, `PostgresConnectionsHigh`, `DBPoolSaturationHigh`, `QueueRedeliveryRateHigh`, `PodRestartsHigh`, `PaymentsSimLatencyElevated`, `ShopTargetDown` |
| `prometheus/tests/slo-rules.test.yaml` | 17 promtool test cases, including the 6 mandatory cases of 02 §4.3 |
| `postgres-exporter/queries.yaml` | The SLO-3 query on the orders table: `faultline_orders_{paid_total, late_total, oldest_unconfirmed_age_seconds, unconfirmed}` |
| `blackbox/blackbox.yaml` | Synthetic probes for browse and checkout, through the edge with `X-Faultline-Probe: 1` |
| `grafana/build_dashboards.py` | Generates `grafana/dashboards/*.json`: **SLOs & customer impact**, **Shop overview**, **Platform health** |

Alertmanager routing (02 §4.4) lives in `infra/helm-values/kube-prometheus-stack.yaml`. The edge config (Traefik router metrics, buckets) lives in `infra/k8s/base/edge/traefik.yaml`.

Planned: Loki + Alloy for logs (moved to the start of P2, D-060), `CertificateExpiresSoon` noise, pager and chat receivers (P2), Debrief and AI-diagnostics dashboards.

## How the pieces fit

```
customers (k6) ──> Traefik routers ──> api pods ──> PostgreSQL <── postgres_exporter (SLO-3)
   shop-checkout / shop-browse / shop-other            │
   shop-probe  <── blackbox-exporter (probes)          └─ orders table = the truth
        │
        └─ traefik_router_* (SLO-1, 2, 4)  ──> recording rules ──> page rules ──> Alertmanager
                                                                       domain=shop     -> learner
                                                                       domain=platform -> controller
```

| Rule of thumb | Where it is enforced |
|---|---|
| Pages read only SLI series (edge or database), never cause metrics | `slo-pages.yaml` uses only `sli:*` series |
| Short **and** long window over threshold, `for: 2m`, traffic guard | every page rule; tests A, B, C |
| Data absent = Faultline is blind (platform); data thin = probe decides (shop) | denominators without a fallback; tests D, E |
| A crashed api is a page, not missing data | the edge counts the 503s; test A2 |
| Probes never dilute customer SLIs | separate router `shop-probe` (priority 100) |

## Interfaces

| Series | Source |
|---|---|
| `traefik_router_requests_total`, `traefik_router_request_duration_seconds_*` | Traefik, router names `shop-shop-<journey>-<hash>@kubernetescrd` (D-048, verified R9), buckets 0.1, 0.25, 0.5, **0.8**, 1.2, 2.5, 5, 10 s |
| `faultline_orders_*`, `pg_*` | postgres_exporter in ns `shop` (job `postgres-exporter`, 30 s) |
| `probe_success{journey}` | blackbox-exporter, jobs `probe/observability/shop-{browse,checkout}` (15 s) |
| `k6_*` | remote write from ns `traffic` (D-056) |
| `sli:*` | recording rules in this folder |

## How to run & test

```bash
make test                                   # promtool check + 17 rule tests (local promtool, or Docker)
python monitoring/grafana/build_dashboards.py   # after editing dashboards; make test checks the JSON is current
make monitoring                             # load edge config, probes, rules, dashboards (also part of make up)
```

`make test` runs promtool from `quay.io/prometheus/prometheus:v3.16.0-distroless` (the version the cluster runs) when promtool is not installed.

Measured on a quiet baseline (R9, k6 at the noon rate): checkout ~1.4/s, browse ~10/s at the edge, all bad ratios 0, both probes 1, 0 rule-evaluation failures. Routing checked with `amtool config routes test`: shop page → `learner-pager`, shop warning → `learner-dashboard`, platform and chart defaults → `platform`, `Watchdog` → `watchdog`.

## Failure modes

| Symptom | Cause | Fix |
|---|---|---|
| `make monitoring` says a rule file was rejected | YAML or PromQL error | `make test` prints promtool's reason |
| A block-scalar rule fails to parse ("did not find expected key") | The first line of an `expr: \|` block is indented more than the next lines | Use `expr: \|2` (explicit indent), as in `slo-pages.yaml` |
| promtool test fails with "field … not found" | promtool parses test files strictly (no extra top-level keys) | Put YAML anchors at first use, not in a separate block |
| `SLILowTraffic` (info) for ~30 min after Traefik restarts | Traefik's counters restart, the 30 m window refills | Expected; it is info only |
| `SLIMissing` for an SLI that has data | Router renamed (an IngressRoute renamed) | Rules match `shop-shop-<journey>-.*`; keep the IngressRoute names |
| Dashboards empty in Grafana | Datasource uid is not `prometheus`, or sidecar did not pick up the ConfigMap | `kubectl -n observability get cm -l grafana_dashboard=1` |

## Related decisions
D-007, D-022, D-025 (sustained symptoms), D-027 (domains), D-033 (SLI sources), D-048 (router regex), D-056 (k6 remote write), D-057 … D-061 (P1d).
