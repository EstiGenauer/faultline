# infra

**Plane:** all   **Status:** draft (P0, P1a … P1d)

## Purpose
Creates and configures the local Kubernetes cluster that every Faultline plane runs on, and installs the shared platform pieces (namespaces, observability stack). Everything here is code: the cluster can be deleted and rebuilt from this folder with `make up`.

## What exists today (P0 + P1a … P1d)

| Path | What it does |
|---|---|
| `k3d/cluster.yaml` | k3d cluster `faultline`: 1 server + 2 agents, k3s `v1.35.5-k3s1` (pinned), API on `127.0.0.1:6550`, ingress on `localhost:8080`, local image registry on `localhost:5001` |
| `../scripts/cache.sh` | Four pull-through image caches (`registry:3.0.0`, proxy mode) for docker.io, quay.io, ghcr.io and registry.k8s.io, on Docker network `faultline-net`. They survive `make down`, so only the first `make up` downloads images (D-046) |
| `k3d/audit-policy.yaml` | Kubernetes API audit policy. Records who did what to the cluster at `Metadata` level, drops node/controller noise, never logs Secret or ConfigMap bodies (D-009) |
| `k8s/base/` | Kustomize base. Today: the four namespaces `shop`, `traffic`, `observability`, `faultline-system` (D-004) |
| `k8s/base/shop/` | Plane A workloads in ns `shop`: Postgres StatefulSet (`postgres:17.2-alpine`, `max_connections=40`, 1 Gi PVC), RabbitMQ StatefulSet (`rabbitmq:4.1.4-management-alpine`, 1 Gi PVC, UI IngressRoute `rabbitmq-ui`), payments-sim, email-sim, api (3 replicas, `maxSurge: 0`), worker (2 replicas), report-cron CronJob, postgres_exporter (SLO-3 query), ServiceMonitors / PodMonitor, and Traefik IngressRoutes, one per customer journey: `shop-checkout`, `shop-browse`, `shop-other` (D-049), plus `shop-probe` for synthetic probes. Applied by `scripts/shop.sh` |
| `../scripts/shop.sh` | Builds missing shop images, pushes them to the local registry, creates Secrets `postgres-auth` and `rabbitmq-auth` (random passwords) and ConfigMaps `shop-db-schema`, `report-sql` (from `app/`), deploys, smoke-tests `http://shop.localhost:8080/products` |
| `k8s/base/traffic/` | Simulated customers in ns `traffic`: one k6 Deployment (`grafana/k6:2.4.0`, scripts from ConfigMap `k6-scripts`) and NetworkPolicies: default-deny, k6 may reach only DNS, the Traefik ingress and Prometheus remote write. Applied by `scripts/traffic.sh`. Details: `load-tests/README.md` |
| `../scripts/traffic.sh` | Builds ConfigMap `k6-scripts` from `load-tests/`, deploys, restarts k6 when the scripts change, then runs the network fence check inside the k6 pod and scales k6 to 0 if it fails (A-06) |
| `k8s/base/edge/traefik.yaml` | `HelmChartConfig` for k3s' Traefik: per-router metrics and latency buckets with an exact 0.8 s edge (SLO-2), plus a PodMonitor. Applied by `scripts/monitoring.sh` |
| `k8s/base/observability/blackbox-exporter.yaml` | Synthetic journey probes (browse, checkout) through the edge on router `shop-probe`. Applied by `scripts/monitoring.sh` |
| `../scripts/monitoring.sh` | Edge config, probes, alert rules (wrapped from `monitoring/prometheus/rules/`), dashboards. Details: `monitoring/README.md` |
| `helm-values/kube-prometheus-stack.yaml` | Trimmed kube-prometheus-stack (chart `94.3.0`, pinned in `scripts/lib.sh`): Prometheus, Alertmanager, Grafana, kube-state-metrics, node-exporter |

Planned, not built yet: RBAC (`oncall`, `injector`, `verifier`, `diagnostics`), NetworkPolicies for `shop` and the other namespaces, `overlays/` (local, ci, aws), Loki + Alloy, `terraform/aws/`.

## Interfaces

| Endpoint | Address |
|---|---|
| Kubernetes API | `https://127.0.0.1:6550` (kubectl context `k3d-faultline`) |
| Grafana | http://grafana.localhost:8080 (user `admin`, password: `make grafana-password`) |
| Shop | http://shop.localhost:8080 (api routes in `app/README.md`) |
| RabbitMQ management UI | http://rabbitmq.localhost:8080 (user `shop`, password in Secret `shop/rabbitmq-auth`) |
| Image registry | `localhost:5001` from the host (push), `faultline-registry:5000` inside the cluster (manifests use `faultline-registry:5000/faultline/<name>:<tag>`) |
| Image caches | containers `faultline-cache-*` on network `faultline-net`, used by k3s as registry mirrors |
| API audit log | `/var/lib/rancher/k3s/server/logs/audit.log` inside node `k3d-faultline-server-0` (`make audit-tail`) |

## Configuration
- Chart version: `KPS_VERSION` in `scripts/lib.sh` (overridable by env var).
- Shop image versions: `API_VERSION`, `PAYMENTS_SIM_VERSION`, `WORKER_VERSION`, `EMAIL_SIM_VERSION` in `scripts/lib.sh`. `make shop` fails if the manifests deploy a different tag. Existing tags are not rebuilt (`FORCE_BUILD=1` to override).
- Postgres and RabbitMQ passwords: random, generated on first `make shop`, stored only in Secrets `shop/postgres-auth` and `shop/rabbitmq-auth`.
- Grafana admin password: random, generated on first `make up`, stored only in Secret `observability/grafana-admin`.
- Resource requests/limits for every observability component are set in the Helm values (laptop budget, 02 §5.1).
- Prometheus accepts remote write (`enableRemoteWriteReceiver`), for k6's metrics only (D-056). Scrape and rule evaluation every 15 s. Probe objects from every namespace.
- Alertmanager routes by `domain` (D-059): shop pages → `learner-pager`, shop warnings → `learner-dashboard`, platform and alerts without a domain → `platform`. Receivers are empty until P2.

## How to run & test

```bash
make up        # create cluster + deploy (idempotent, safe to re-run)
make shop      # deploy only the shop (~8 s when images exist)
make traffic   # deploy only the simulated customers + network fence check
make monitoring # edge metrics, probes, alert rules, dashboards
make green-check  # P1 exit check: pages + SLIs over the last 24 h, via the API server proxy
make test      # api, worker and k6 unit tests, no cluster needed
make status    # nodes, namespaces, observability pods, Grafana, audit log
make down      # delete cluster and registry (image caches are kept)
make cache-clean  # delete the image caches too (next make up downloads everything again)
```

`make status` exits non-zero if any check fails.

## Failure modes

| Symptom | Cause | Fix |
|---|---|---|
| Agents never register; server log says `kubelet is configured to not run on a host using cgroup v1` | Docker Desktop / WSL2 still on cgroup v1; Kubernetes 1.35 rejects it by default | Already handled: `--kubelet-arg=fail-cgroupv1=false` in `cluster.yaml` |
| `kubectl` → `host.docker.internal … actively refused` | k3d wrote a host name into kubeconfig that resolves to an unreachable address (Windows) | Already handled: `kubeAPI` pinned to `127.0.0.1:6550` |
| `make up` from PowerShell runs WSL's bash | On Windows, `bash` on PATH can be WSL's | Already handled: Makefile uses Git Bash explicitly on Windows |
| `docker exec … /var/lib/...` fails from Git Bash | Git Bash rewrites Unix paths into Windows paths | Already handled: `MSYS_NO_PATHCONV=1` in `scripts/lib.sh` |
| First `make up` is slow (10+ min), or fails with `Progress deadline exceeded` | Pulling all images for the first time on a slow connection | Run `make up` again: it is idempotent and continues where it stopped. Later runs are served from the image caches (D-046) |
| Every `make up` after `make down` is as slow as the first | Image caches not running, or `make cache-clean` was run | `make status` shows the caches; `make up` restarts them |
| Grafana restarts with `OOMKilled` | Memory limit too low for its first-start migrations | Already handled: limit 512Mi (256Mi failed in P0) |
| Grafana unreachable | Pod not ready yet, or port 8080 in use | `make status`; free port 8080 |
| `make shop` rebuilds images that already exist | `curl -o /dev/null` fails with Windows curl, so the registry check always failed | Already handled: shell redirect instead of `-o /dev/null` |
| Schema changes in `app/db/schema.sql` are ignored | Postgres runs init scripts only on an empty data volume | `kubectl -n shop delete statefulset postgres` + `delete pvc data-postgres-0`, then `make shop` (deletes all orders). A reset target comes with the drill engine |
| Pods run old code after `FORCE_BUILD=1` | Nodes do not re-pull a tag they already have (`IfNotPresent`) | Already handled: forced rebuilds scale the Deployment to 0, evict the tag from every node, redeploy (D-053). Compare `kubectl get pod -o jsonpath='{..imageID}'` with the registry digest |
| `make traffic` fails the network fence check and k6 is scaled to 0 | k6 could reach something other than the shop edge (A-06) | Fail-safe by design. Fix the NetworkPolicy before running traffic again |
| `report-cron` stops running after a cluster stop/start | k3s' CronJob controller stopped scheduling it (seen once, R9, Q-17) | `make status` flags it; unstick with `kubectl -n shop annotate cronjob report-cron faultline.dev/kick="$(date +%s)" --overwrite` |
| `make` / `k3d` not found in a new terminal | winget adds them to PATH only for new sessions | Open a new terminal after installing |

## Related decisions
D-002 (k3d only), D-004 (namespaces), D-047 … D-053 (shop deployment), D-055, D-056 (simulated customers), D-057 … D-061 (SLOs, routing, report), D-009 (audit log as learner-action source), D-044 (Windows host support), D-045 (audit log in-node), D-046 (image caches), 02 §5 (runtime), 02 §8 (tech choices).
