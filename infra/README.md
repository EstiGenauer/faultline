# infra

**Plane:** all   **Status:** draft (P0)

## Purpose
Creates and configures the local Kubernetes cluster that every Faultline plane runs on, and installs the shared platform pieces (namespaces, observability stack). Everything here is code: the cluster can be deleted and rebuilt from this folder with `make up`.

## What exists today (P0)

| Path | What it does |
|---|---|
| `k3d/cluster.yaml` | k3d cluster `faultline`: 1 server + 2 agents, k3s `v1.35.5-k3s1` (pinned), API on `127.0.0.1:6550`, ingress on `localhost:8080`, local image registry on `localhost:5001` |
| `../scripts/cache.sh` | Four pull-through image caches (`registry:3.0.0`, proxy mode) for docker.io, quay.io, ghcr.io and registry.k8s.io, on Docker network `faultline-net`. They survive `make down`, so only the first `make up` downloads images (D-046) |
| `k3d/audit-policy.yaml` | Kubernetes API audit policy. Records who did what to the cluster at `Metadata` level, drops node/controller noise, never logs Secret or ConfigMap bodies (D-009) |
| `k8s/base/` | Kustomize base. Today: the four namespaces `shop`, `traffic`, `observability`, `faultline-system` (D-004) |
| `helm-values/kube-prometheus-stack.yaml` | Trimmed kube-prometheus-stack (chart `94.3.0`, pinned in `scripts/lib.sh`): Prometheus, Alertmanager, Grafana, kube-state-metrics, node-exporter |

Planned, not built yet: RBAC (`oncall`, `injector`, `verifier`, `diagnostics`), NetworkPolicies, `overlays/` (local, ci, aws), Loki + Alloy, `terraform/aws/`.

## Interfaces

| Endpoint | Address |
|---|---|
| Kubernetes API | `https://127.0.0.1:6550` (kubectl context `k3d-faultline`) |
| Grafana | http://grafana.localhost:8080 (user `admin`, password: `make grafana-password`) |
| Image registry | `localhost:5001` from the host, `faultline-registry:5000` inside the cluster |
| Image caches | containers `faultline-cache-*` on network `faultline-net`, used by k3s as registry mirrors |
| API audit log | `/var/lib/rancher/k3s/server/logs/audit.log` inside node `k3d-faultline-server-0` (`make audit-tail`) |

## Configuration
- Chart version: `KPS_VERSION` in `scripts/lib.sh` (overridable by env var).
- Grafana admin password: random, generated on first `make up`, stored only in Secret `observability/grafana-admin`.
- Resource requests/limits for every observability component are set in the Helm values (laptop budget, 02 §5.1).

## How to run & test

```bash
make up        # create cluster + deploy (idempotent, safe to re-run)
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

## Related decisions
D-002 (k3d only), D-004 (namespaces), D-009 (audit log as learner-action source), D-044 (Windows host support), D-045 (audit log in-node), D-046 (image caches), 02 §5 (runtime), 02 §8 (tech choices).
