# Faultline

**An on-call training ground for DevOps engineers: a small production system that breaks the way real systems break.**

Faultline runs a fictional online shop on Kubernetes, with simulated customers using it around the clock. At a random moment, something goes wrong: a bad release, an exhausted database connection pool, or a poison message that jams the order queue. You get paged by real SLO alerts, see the customer impact as it happens, field messages from (simulated) stakeholders, find the cause, fix it, and walk away with a blameless post-mortem generated from everything you did.

It is not a quiz and not a tutorial. It is a drill.

> ⚠️ **Spoilers:** want the real experience? Don't open `faults/`, `app/api/VERSIONS.md` or `docs/03-*` before your drill.

---

## Project status

| Phase | Goal | Status |
|---|---|---|
| Design | Vision, architecture, scenarios, repo blueprint, decision log | ✅ Done (4 review rounds, 43 logged decisions) |
| P0 Foundations | `make up` creates a local k3d cluster with Grafana reachable | ✅ Done (2026-12-01) |
| **P1 Steady state** | Shop + simulated traffic + dashboards + SLO alerts, 24 h green | 🔨 In progress: P1a shop and P1b order confirmation deployed (2026-12-02). Next: P1c traffic, P1d SLOs + dashboards, P1e 24 h run |
| P2 First drill | Drill engine + scenario S1 end-to-end + generated post-mortem | Planned |
| P3 Depth | Scenarios S2 and S3 | Planned |
| P3b AI Diagnostics | K8sGPT findings shown as a *possible cause*, never acting on the cluster | Planned |
| P4 Reliability | Golden-path and anti-path bots in CI, 10/10 per scenario | Planned |
| P5 Real users | External testers, feedback, iteration | Planned |

**Today:** one command builds a 3-node Kubernetes cluster with Prometheus, Alertmanager and Grafana, an API audit log, local image caches, and the shop itself: the api (3 replicas), PostgreSQL, a simulated payment provider, and order confirmation through RabbitMQ (2 workers + a simulated email provider), plus a 15-minute "finance report" job as background noise. The shop answers at http://shop.localhost:8080, the RabbitMQ UI at http://rabbitmq.localhost:8080, and Prometheus scrapes every component. Simulated traffic, SLO alerts, dashboards and the drills are not built yet. This table is updated as each phase lands.

---

## How a drill will work

1. **Arm** a drill. You know an incident is coming, not when.
2. The shop runs normally: real traffic, background noise, unrelated warnings.
3. A fault starts through a realistic channel (a deploy, a config change, a traffic mix, bad input data).
4. An SLO burn-rate alert **pages** you, with a runbook link and an Impact Board.
5. You **acknowledge**, investigate with `kubectl`, Grafana and logs, send status updates, and fix it.
6. Faultline **verifies** the fix by outcome: the SLO must recover *and* the trigger is re-tested, so a blind restart does not pass.
7. You get a **post-mortem draft** built from the append-only Incident Ledger.

## MVP scenarios

| ID | Scenario | Layer |
|---|---|---|
| S1 | Bad release | Deploy / application |
| S2 | Connection-pool exhaustion | Database |
| S3 | Poison message / queue backlog | Async messaging |

## Planned stack

Kubernetes (k3d) · Python / FastAPI · PostgreSQL · RabbitMQ · Prometheus · Alertmanager · Grafana · Loki · k6 · Kustomize · Helm · GitHub Actions · K8sGPT (optional) · Terraform (optional cloud mode)

## Design principles

- **Honest:** everything simulated is labelled (`SIMULATED`, `[SIM]`, `sim-$`). No impact number is invented for drama.
- **Safe:** traffic is capped and isolated by NetworkPolicy. Cloud mode is off by default.
- **Blameless:** mistakes are recorded so you can learn from them, not scored.
- **AI assists, humans decide:** AI diagnostics are labelled "possible cause (unverified)" and never change the cluster.

---

## Documentation

Start with the [documentation index](docs/README.md).

| Doc | What it answers |
|---|---|
| [01 Vision](docs/01-vision-and-prod-feel.md) | Why Faultline exists, what "real prod feeling" means, scope |
| [02 Architecture](docs/02-architecture.md) | How it is built: planes, isolation, runtime, cloud guardrails |
| [03 Scenarios & on-call flow](docs/03-scenarios-and-oncall-flow.md) | ⚠️ Spoilers. Drill lifecycle, SLOs, alerts, scenario specs |
| [04 Repo & docs structure](docs/04-repo-and-docs-structure.md) | Where everything will live and who owns it |
| [05 Iteration log](docs/05-iteration-log.md) | Every decision, why it was made, open questions, risks |
| [AI Diagnostics guide](docs/guides/ai-diagnostics.md) | How K8sGPT findings will be shown and judged |

## Quickstart

```bash
make up                 # create the cluster and deploy everything built so far
make status             # health check: nodes, namespaces, pods, Grafana, shop, audit log, image caches
make shop               # (re)deploy only the shop; then open http://shop.localhost:8080/products
make test               # shop api + worker unit tests (needs Python 3.12+, no cluster)
make grafana-password   # then open http://grafana.localhost:8080 (user: admin)
make down               # delete the cluster (image caches are kept)
```

| | Time (measured on the builder's laptop) |
|---|---|
| First `make up` ever | Downloads ~1 GB of images. Took 20–40 min on a slow connection |
| Every later `make up` from scratch | ~4 min (images come from the local caches) |

Run `make help` for all targets. Infrastructure details and known failure modes: [infra/README.md](infra/README.md).

## Prerequisites

- Docker (Docker Desktop on Windows/macOS) with at least 8 GB RAM
- Python 3.12+ (only for `make test`)
- [k3d](https://k3d.io) v5.9+, kubectl, [Helm](https://helm.sh) v3.8+, GNU make
- **Windows:** [Git for Windows](https://git-scm.com/download/win) (the Makefile runs its Git Bash)
- Linux, macOS, or Windows 11 with Docker Desktop (WSL2). Only Windows 11 has been run so far.

## Author

Built by [Esther Genauer](https://github.com/EstiGenauer).
