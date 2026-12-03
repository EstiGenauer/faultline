# 02 — System Architecture & Control Plane Separation

> **Status:** Review · **Version:** v0.6 · **Round:** 9 · **Date:** 2026-12-02
> **Related:** [01-vision](01-vision-and-prod-feel.md) · [03-scenarios](03-scenarios-and-oncall-flow.md) · [04-repo](04-repo-and-docs-structure.md) · [05-iteration-log](05-iteration-log.md) · [guides/ai-diagnostics](guides/ai-diagnostics.md)
> **Decisions referenced:** D-002, D-003, D-004, D-005, D-009, D-010, D-012, D-014, D-016, D-019, D-020, D-021, D-025 … D-030 (Locked), D-033, D-034, D-036, D-038 (Locked), D-040, D-041, D-042, D-043, D-056
> **Round 2 changes:** §4 extended with Alerting Integrity (§4.2–§4.5) · §7 rewritten as Control-Plane Resilience
> **Round 3 changes (Architecture Review):** §2.1 SLI sources + app language locked (D-036) · §4.3 / §4.3.1 `SLIMissing` vs `SLILowTraffic` split (A1) · §4.4 domain table updated · §4.5 PF-4 end-to-end delivery budget (A4) · §4.6 Watchdog independence (A4) · §7.1.1 ledger commit protocol (C1) · §7.2 lease state machine (C2) · §7.3 dedup layers (C3) + rollback precision (C4)
> **Round 4 changes (AI Diagnostics):** **§2.4 AI Diagnostics (K8sGPT), new** (D-040 … D-043) · §2.3 `diagnostics` module + `faultline diag` commands · §3.2 `diagnostics` SA · §3.3 NetworkPolicy rows · §5.1 budget rows · §8 tech row · §9 A-09 … A-12
> **Round 8 changes (P1c):** §3.3 `traffic` row: DNS + Prometheus remote write allowed (D-056)
> **Round 9 changes (P1d):** §4.3.1 router selectors as regexes (D-048 verified), real Traefik job name · §2.2 Loki + Alloy move to the start of P2 (D-060)

---

## 1. Overview: three planes, not two

The brief asked for two layers: Simulated Production and Observability & Incident. **This design adds a third, the Drill Control Plane (D-003).** The reasons:

1. **Spoiler protection.** The injector logic, scenario definitions, verifier and hints *are the answers*. If they sit next to production, the learner can `kubectl get` them.
2. **Survivability.** The Incident Ledger and drill state have to survive *production* failing. If they shared PostgreSQL with the shop, S2 (pool exhaustion) would break the timeline.
3. **Realism.** Real faults come from *outside* the service: a CI deploy, a traffic change, bad data from a partner. A separate control plane that acts *through those same channels* is realistic. An agent sitting inside the app is not (D-005).

| Plane | Purpose | Learner access |
|---|---|---|
| **A. Simulated Production** | The shop that breaks | Full on-call access (read, logs, rollout, scale, edit config) |
| **B. Observability & Incident** | Seeing, alerting, recording | Read through Grafana. No kubectl write. |
| **C. Drill Control Plane** | Orchestrating drills, invisible during the drill | **None** |

> **Trade-off:** A third plane adds RBAC and NetworkPolicy work. The alternative, an honor system, breaks the moment a tester runs `kubectl get all -A`.

### 1.1 Topology (single k3d cluster)

```
                         learner laptop
   ┌────────────────────────────────────────────────────────────────────┐
   │  kubectl (role: oncall)      browser → Grafana      faultline CLI   │
   └──────┬───────────────────────────┬──────────────────────┬───────────┘
          │                           │                      │
 ┌────────▼───────────────────────────▼──────────────────────▼───────────┐
 │ k3d cluster "faultline"                                                │
 │                                                                        │
 │  ns: traffic  (simulated customers — hidden from learner)              │
 │   [k6 baseline + overlay profiles] ──HTTP──┐                           │
 │                                            ▼                           │
 │  ns: shop  (PLANE A — SIMULATED PRODUCTION)                            │
 │   [ingress/traefik] → [api ×3] ──→ [postgres] (+ postgres-exporter)    │
 │                          │  └────→ [payments-sim]                      │
 │                          ▼                                             │
 │                     [rabbitmq] ──→ [worker ×2] ──→ [email-sim]         │
 │                     [report-cron] (CronJob, noise source)              │
 │                                                                        │
 │  ns: observability  (PLANE B)                                          │
 │   prometheus · alertmanager · grafana · loki · alloy                   │
 │   kube-state-metrics · node-exporter                                   │
 │                                                                        │
 │  ns: faultline-system  (PLANE C + ledger)                              │
 │   [faultline-controller]  modules: drill-runner · injector · verifier  │
 │                           · hint-engine · stakeholder-sim · ledger     │
 │                           · diagnostics (optional)                     │
 │   [ledger store: SQLite on PVC]                                        │
 │   [k8sgpt serve] [ollama]*   optional AI Diagnostics (§2.4, D-040)     │
 └────────────────────────────────────────────────────────────────────────┘
```

> **Deviation flagged (D-019):** The brief places the **load generator** inside Simulated Production. It lives in its own `traffic` namespace and is **hidden from the learner**. In real life customers sit *outside* your system. If the learner could see the k6 pods, the "marketing campaign" traffic profile would give away S2.

> **Deviation flagged (D-020):** The brief places the **Fault Injector** inside Simulated Production. Here it is a module of the control plane that *acts on* production through realistic channels. Nothing in `shop` says "fault".

---

## 2. Component catalog

### 2.1 Plane A — Simulated Production (`ns: shop`)

| Component | Role | Key interfaces | Signals it emits | Scenario relevance |
|---|---|---|---|---|
| **api** (Deployment, 3 replicas) | Shop backend | `GET /products`, `GET /products/{id}`, `POST /cart`, `POST /coupons/validate`, `POST /checkout` · `/livez` · `/readyz` · `/metrics` | RED metrics per route, `db_pool_in_use`, `db_pool_size`, `db_pool_wait_seconds`, `app_version` info metric, JSON logs with `request_id` | S1, S2 |
| **worker** (Deployment, 2 replicas) | Consumes `order.confirm`, sends the confirmation email, marks the order confirmed | AMQP consumer · `/metrics` | `messages_processed_total`, `messages_failed_total`, `message_processing_seconds`, `oldest_unconfirmed_order_age_seconds`, JSON logs with `message_id` | S3 |
| **payments-sim** | Simulated third-party payment provider | `POST /charge` | Latency/error histograms. Baseline ~0.2 % errors (noise). | S1 |
| **email-sim** | Simulated email provider | `POST /send` | `emails_sent_total` | S3 |
| **postgres** (StatefulSet, 1) | Orders, products, coupons | `max_connections = 40`, `superuser_reserved_connections = 3` → **37 usable** (deliberately tight, connection budget in 03 S2) | via `postgres_exporter`: connections by state, transaction age, slow queries. **Custom queries (SLO-3 SLI source, 03 §1.4):** `faultline_orders_paid_total`, `faultline_orders_late_total`, `faultline_orders_oldest_unconfirmed_age_seconds` | S2, S3 |
| **rabbitmq** (StatefulSet, 1) | Queue for `order.confirm` (quorum queue) | AMQP · management UI (learner can read) · built-in Prometheus plugin | depth, unacked, redeliver rate, consumer count | S3 |
| **ingress** (Traefik, k3d default, `kube-system`) | Entry point. One `IngressRoute` **router per customer journey**: `shop-checkout` (`Method(POST) && Path(/checkout)`), `shop-browse` (`Method(GET) && PathPrefix(/products)`), `shop-other` (everything else) | — | `traefik_router_requests_total`, `traefik_router_request_duration_seconds` (labels `router`, `code`, `method`). **Custom buckets** `[0.1, 0.25, 0.5, 0.8, 1.2, 2.5, 5, 10]` set via `HelmChartConfig`, so the 800 ms SLO edge is an exact bucket boundary. **SLI source for SLO-1, SLO-2 and SLO-4** (03 §1.4) | all |
| **report-cron** (CronJob, every 15 min) | "Finance report" heavy query | — | Slow-query warnings (**red herring**) | noise |

**App language (Locked, D-036, resolves Q-01):** **Python + FastAPI + SQLAlchemy**. Its connection pool errors are well known and readable (`QueuePool limit of size 10 overflow 0 reached…`), which S2 depends on. Go was the alternative.

**Where page SLIs are measured (D-033):** page SLIs come from the **edge** (Traefik routers) and, for SLO-3, from the **database** (via `postgres_exporter` custom queries), **never from the pods that may be failing**. If every api pod crashes, Traefik still counts the 502/503 responses customers receive, so the availability page fires. It does not go silent. App-level metrics (`http_request_duration_seconds`, pool and worker metrics) are kept for **diagnosis and warnings only**.

**Shop versions** are real image tags (`api:1.7.2`, `api:1.7.3`, `api:1.8.0`…). Some tags contain *intentional, realistic bugs* used by scenarios (see 03). Each version's behavior is documented in the maintainer-only scenario spec. Nothing in the running pod says "buggy".

### 2.2 Plane B — Observability & Incident (`ns: observability` + ledger in `faultline-system`)

| Component | Choice | Notes / trade-off |
|---|---|---|
| Metrics | **Prometheus** via `kube-prometheus-stack` (trimmed) | Includes kube-state-metrics and node-exporter. Heavier than plain Prometheus but saves weeks. Retention **24 h**, scrape **15 s**, rule evaluation **15 s**. |
| Synthetic probes | **blackbox-exporter** (in `observability`) | Probes each journey route through the ingress every 15 s (`probe_success{journey=…}`). Used to verify reachability when traffic is too low for a valid burn rate (§4.3.1). Probe requests carry `X-Faultline-Probe: 1`, and the edge SLIs exclude them through a separate router (`shop-probe`) so probes never dilute customer SLIs. |
| Alerting | **Alertmanager** | Routes by **domain** (§4.4): `domain=shop, severity=page` → Faultline pager + optional chat webhook. `domain=shop, severity=warning` → dashboard / chat only. `domain=platform` → controller only, **never paged to the learner as an incident**. |
| Logs | **Loki** + **Grafana Alloy** (collector) | Alloy is Grafana's current agent (Promtail is deprecated). Retention 24 h. **Built at the start of P2** (D-060); until then `kubectl logs`. |
| Dashboards | **Grafana**, provisioned as code, read-only | Impact Board · Shop Overview (RED per route) · PostgreSQL · RabbitMQ · Kubernetes Workloads · Debrief (post-drill only) |
| Incident Ledger | Module of `faultline-controller`, SQLite on PVC | Logically Plane B, physically in `faultline-system` for isolation (D-010) |
| Timeline & Post-mortem | Generated from the ledger by the controller | Rendered to Markdown under `drills/<drill-id>/` on the host (git-ignored) |

**Grafana access for the learner:** an `Editor` role with **Explore** enabled, so they can run PromQL and LogQL. Provisioned dashboards cannot be edited. Learners can create scratch dashboards, which counts as legitimate investigation.

### 2.3 Plane C — Drill Control Plane (`ns: faultline-system`)

**Design: one modular binary, `faultline-controller` (D-021).** It is not six microservices. Each module has a clear internal interface so it can be split out later if needed.

| Module | Responsibility |
|---|---|
| **drill-runner** | Owns the drill state machine (03 §2). Loads the scenario, resolves the seed and parameters, and drives every other module. Persists state so a crash can be recovered. |
| **injector** | Runs injection steps through **realistic channels only** (D-005): image rollout (as `ci-bot`, with a deploy annotation), ConfigMap change, traffic profile swap, publishing a message as `partner-integration`. Every step declares its `revert`. |
| **verifier** | Outcome checks: PromQL, SQL against the shop DB (read-only role), RabbitMQ API. Runs the **re-test under load**. |
| **hint-engine** | Serves the 4-level hint ladder with time-based unlocks and records every hint in the ledger. |
| **stakeholder-sim** | Sends the scripted `[SIM]` messages. Reacts to whether status updates were sent (escalation). |
| **pager** | Receives the Alertmanager webhook. Notifies the CLI (`faultline watch`) and optional chat webhooks. Forwards to the ledger. |
| **ledger** | Append-only event store plus the learning-signal evaluator. |
| **audit-tailer** | Reads the Kubernetes API audit log (learner identity = `oncall`) and turns learner actions into ledger events (D-009). |
| **diagnostics** *(optional, D-040)* | Calls the in-cluster K8sGPT service, correlates its findings with the active incident, writes them to the ledger with a provenance class, and publishes them to Grafana. **Read-only. Never mutates anything.** See §2.4. |
| **fault-reaper** *(separate CronJob, same image, different command)* | Independent backstop that expires fault leases even when the controller is down (§7.2, D-029). The only control-plane function deliberately **outside** the main binary. |

**Why the audit log and not shell history (D-009):** It records *what the learner did to the cluster*, with identity and timestamp, no matter which tool they used (kubectl, k9s, Lens). Shell hooks are brittle, OS-specific and miss GUI tools.

**Edge case:** Actions done in the Grafana UI or the RabbitMQ management UI do not appear in the k8s audit log. For MVP, RabbitMQ admin actions (purge, policy changes, moving messages) are captured by polling the RabbitMQ management API / event exchange. Grafana Explore queries are **not** captured. That is acceptable: they are investigation, not mutation.

**The learner CLI, `faultline`** (runs on the host and reaches the controller at `faultline.localhost` through the ingress, with a learner token):

| Command | Effect |
|---|---|
| `faultline drill arm <scenario> [--seed N]` | Start a drill (fault starts at a random time) |
| `faultline watch` | Live feed: pages + `[SIM]` stakeholder messages |
| `faultline ack` | Acknowledge the page |
| `faultline status "<text>"` | Post a stakeholder status update |
| `faultline hint` | Request the next hint level (strategy only, 03 §6) |
| `faultline escalate` | Hand off to the simulated senior. **Available from page+0**, in `PAGED` and `ACKED` (D-038). Unlocks the senior-handover context. Recovery proofs R1–R3 still required (03 §6.4). |
| `faultline diag` · `diag show <id>` | List AI Diagnostics findings for the active incident / show one with its evidence (§2.4, D-042) |
| `faultline diag verify\|reject\|investigating <id> ["note"]` | Record the engineer's judgement on a finding (ledger event). It changes nothing in the cluster. |
| `faultline diag rerun` | Re-run diagnostics now (rate-limited: 1 per 60 s) |
| `faultline mitigated "<what I did>"` | Declare mitigation. Triggers verification. |
| `faultline postmortem` | Generate / open the post-mortem draft |
| `faultline drill abort` | Abort: revert everything, mark the drill aborted |

> **Edge case:** The learner token can only call the learner API. It cannot read scenario definitions or hints that are not yet unlocked.

### 2.4 AI Diagnostics: K8sGPT as a diagnostic assistant (optional, D-040 … D-043)

> **Status of this section: design only (R4).** Nothing here has been run yet. Every statement about K8sGPT's behavior is an assumption (A-09 … A-12) until the diagnostics spike measures it.

**Purpose:** give the on-call engineer a second opinion from K8sGPT's analyzers (and optionally an LLM explanation) **next to** the evidence, and teach them to *check* it. It is an assistant, not an engineer.

**Hard rules:**
1. **Never acts.** No apply, patch, restart, scale or delete. The ServiceAccount cannot do it (§3.2).
2. **Never says "root cause".** Every finding is a *possible cause* and starts as `unverified`.
3. **Always shows where a statement came from** (provenance, §2.4.4).
4. **Optional.** If diagnostics are disabled or broken, drills, alerts, verification and the post-mortem work exactly as before.
5. **Not a hint** (D-041). The hint-engine and D-032 are unchanged.

#### 2.4.1 Components

| Component | Where | What it does |
|---|---|---|
| **`k8sgpt`** Deployment, image pinned **v0.4.41** | `faultline-system` | Runs `k8sgpt serve` (A-09). Uses K8sGPT's **built-in analyzers** (Pod, Deployment, ReplicaSet, Service, PVC, Node, Ingress, ConfigMap, StatefulSet, CronJob, and the rest enabled by default in that version). Faultline never reimplements analyzer logic. |
| **`ollama`** Deployment *(only if `explain.backend = ollama`)* | `faultline-system` | Local LLM for explanations. Model pinned by name **and digest**. No internet egress at runtime. |
| **`diagnostics`** module | `faultline-controller` (D-021) | Triggers runs, scopes them, correlates, deduplicates, writes the ledger, exports metrics and log lines |
| **AI Diagnostics** dashboard | Grafana (provisioned, read-only) | The learner view (§2.4.5) |

> **Why `serve` and not the K8sGPT Operator:** the operator scans continuously and writes `Result` CRDs. That adds CRDs plus an operator and gives results that aren't tied to a drill moment. `serve` lets the controller run diagnostics **at a chosen time, with a chosen scope**, and timestamp them per incident. Faultline still stores K8sGPT's own `Result` fields as-is. *Fallback if A-09 fails:* run `k8sgpt analyze --output json` as a short-lived Job with the same ServiceAccount.

#### 2.4.2 When diagnostics run

| Trigger | Scope | Why |
|---|---|---|
| `arm` (before the fault) | namespace `shop` | **Baseline.** Anything found here is marked `pre-existing`, not linked to the incident |
| Page received (pager → ledger) | `shop`, filtered to the workloads mapped to the alert's journey | Findings at the moment the engineer is paged |
| Every 2 min while `PAGED` / `ACKED` / `ESCALATED` | same | Catches findings that appear later (e.g. rollout stuck after a fix attempt) |
| `faultline diag rerun` | same | Engineer-initiated, rate-limited |
| `mitigated` → `VERIFYING` | same | Shows whether linked findings cleared |

Diagnostics **never** run against `traffic`, `observability` or `faultline-system`. Learners must not get a view into the planes they can't access (D-004).

#### 2.4.3 Correlation with the incident

Each finding gets `incident_id = drill_id` and one **link class**:

| Link class | Rule |
|---|---|
| `linked` | The resource, or its owner chain (Pod → ReplicaSet → Deployment / StatefulSet), is one of the workloads mapped to the paging journey, **and** it first appeared after the baseline run |
| `context` | Same namespace, first appeared after baseline, but not on an affected workload |
| `pre-existing` | Present in the baseline run (often noise) |

**Journey → workload map** (static config in the `diagnostics` module, derived from the component catalog §2.1, never from scenario files so nothing leaks from Plane C):

| Paging journey | Workloads |
|---|---|
| checkout (SLO-1, SLO-2) | `api`, `payments-sim`, `postgres` |
| browse (SLO-4) | `api`, `postgres` |
| order confirmation (SLO-3) | `worker`, `rabbitmq`, `email-sim`, `postgres` |

**Dedup key:** `sha256(analyzer kind + namespace + parentObject + normalized error text)`. Normalized = pod-hash suffixes, numbers and timestamps removed. A repeat run updates `last_seen` and `occurrences` instead of creating a new finding. This is the meaningful-event dedup layer of §7.3, applied to findings.

**Facts shown next to a finding** (queried by Faultline itself, never by the LLM): restart count and last termination reason (kube-state-metrics), the paging alert and its value, the edge 5xx / latency for the journey, the last rollout revision change. They give the engineer the context that the analyzer output lacks.

#### 2.4.4 Provenance: what came from where

| Class | Source | Shown as |
|---|---|---|
| `fact` | Prometheus / Kubernetes API, queried by Faultline | Plain value with its query |
| `analyzer` | K8sGPT `Result.error[].Text` (deterministic) | "**Analyzer finding** (K8sGPT `<Analyzer>`)" |
| `ai-explanation` | K8sGPT `Result.details` (LLM output) | "**AI explanation**: unverified, may be wrong", with backend and model name |
| `engineer` | `faultline diag verify\|reject\|investigating` | Status + note + time |

> **Honest limitation:** K8sGPT returns the explanation and the suggested steps as **one LLM text**. Faultline does not split it into "explanation" and "remediation" by parsing, because that would invent a structure the tool does not provide. The whole text is labelled `ai-explanation`, and suggested steps inside it are treated as unverified like everything else.

#### 2.4.5 Learner surface (D-042)

**Grafana dashboard "AI Diagnostics"** (linked from the Impact Board):

| Panel | Source | Content |
|---|---|---|
| Status | `faultline_diag_up`, `faultline_diag_last_run_timestamp_seconds` | `enabled` / `disabled` / `unavailable` / `running` · last run time · backend |
| Findings | `faultline_diag_finding_info{finding_id, link, analyzer, kind, namespace, resource, severity, status}` | Table: detected at, resource, namespace, analyzer, link class, engineer status |
| Details | Loki, stream `{app="faultline-diagnostics"}` filtered by `finding_id` | Analyzer text, AI explanation, facts, evidence references |

Label cardinality is bounded: one series per finding per drill. Free text lives in Loki, never in metric labels (A-10).

**Engineer actions** go through the CLI (§2.3), because Grafana is read-only. Each action is a ledger event, and the dashboard reflects it on the next export.

**States the dashboard must render:** disabled · enabled, no run yet · running · no findings ("no findings" ≠ "healthy": the panel says so) · findings · unavailable (K8sGPT or LLM down, with last good run time) · explanation unavailable (analyzer findings still shown).

#### 2.4.6 Configuration

Set in `infra/k8s/overlays/<env>/diagnostics.yaml`:

| Key | Default | Notes |
|---|---|---|
| `diagnostics.enabled` | `true` (Q-14) | `false` = no K8sGPT pods, no panel data, no CLI findings. Everything else unchanged. |
| `diagnostics.k8sgpt.version` | `v0.4.41` | Pinned. Upgrades are a D-entry + a calibration re-run. |
| `diagnostics.explain.backend` | `none` | `none` · `ollama` · a remote provider |
| `diagnostics.explain.model` | `qwen3:4b-instruct` (if `ollama`) | Pinned by digest |
| `diagnostics.anonymize` | `true` | Forced `true` for any remote backend |
| `diagnostics.rerun.min_interval` | `60s` | |
| `diagnostics.periodic.interval` | `2m` | |

**Disabling:** `make up DIAG=off` or `diagnostics.enabled: false`. CI runs the reliability gate in both modes (03 §9).

#### 2.4.7 Security

- **RBAC:** `diagnostics` SA = `get/list/watch` on `shop` workloads, Pods, events, Services, ConfigMaps, PVCs, Ingresses and Nodes (cluster-scoped, read). **No Secrets, no exec, no logs of other namespaces, no write verbs** (A-12).
- **Network:** `k8sgpt` → API server and `ollama` only. `ollama` → no egress at runtime (the model is pre-loaded during `make up` with egress allowed only for that step). A remote backend needs an explicit egress rule and is opt-in.
- **Secrets:** a remote-backend API key lives in a Secret in `faultline-system`. It is never logged, never exported to Loki or Prometheus, and never shown in Grafana or the CLI. Log lines pass through a redaction filter (`key=`, `token`, `Bearer`, `sk-…` patterns).
- **No data leaves the laptop** in the default configuration (`none` / `ollama`).

#### 2.4.8 Failure modes

| Failure | Effect | Response |
|---|---|---|
| K8sGPT pod down | No new findings | `faultline_diag_up = 0` → panel "unavailable". `domain=platform` info alert, **never a page**, never invalidates a drill |
| LLM down / slow (> 30 s) | No explanation | Analyzer findings shown without `ai-explanation` |
| Analyzer returns nothing | Empty list | Panel: "No analyzer findings. That does not mean the system is healthy." |
| Many findings (noise) | Distraction | Link classes + `pre-existing` baseline; table sorted `linked` first |
| Diagnostics slow the cluster | Resource pressure | Requests/limits on both pods. A run is skipped if the previous one is still running. |

---

## 3. Isolation: namespaces, RBAC, NetworkPolicy

### 3.1 Namespaces

`shop` · `traffic` · `observability` · `faultline-system`

### 3.2 RBAC (D-004)

| Identity | `shop` | `traffic` | `observability` | `faultline-system` |
|---|---|---|---|---|
| **`oncall`** (learner kubeconfig) | get/list/watch all · logs · exec · patch/scale/rollout Deployments · edit ConfigMaps & Secrets · delete Pods | none | none (uses Grafana UI) | **none** |
| **`injector` SA** | write (Deployments, ConfigMaps) | write (traffic profiles) | none | own namespace |
| **`verifier` SA** | read · DB read-only role | read | Prometheus query | own namespace |
| **`diagnostics` SA** *(D-040)* | get/list/watch workloads, Pods, events, Services, ConfigMaps, PVCs, Ingresses · **no Secrets, no exec, no write** | none | none | own namespace (+ Nodes read, cluster-scoped) |
| **`maintainer`** (admin kubeconfig) | all | all | all | all |

> **Edge case:** If the learner uses the `maintainer` kubeconfig during a drill, the audit-tailer detects the identity and the ledger records the signal *"admin credentials used during drill"*. The drill is still allowed to finish.

### 3.3 NetworkPolicies

k3s ships an embedded NetworkPolicy controller. This is one reason for choosing k3d (D-002). **Verify in P0 (A-06).**

| From | Allowed to |
|---|---|
| `traffic` (k6) | **only** the `shop` ingress (Traefik pods, port 8000), plus DNS and Prometheus remote write for k6's own metrics (port 9090, D-056). No other egress, including the internet. |
| `shop` | within `shop` + DNS. No internet egress. |
| `observability` | scrape all namespaces |
| `faultline-system` | `shop`, `traffic`, `observability` APIs |
| `faultline-system` → `k8sgpt` pod *(D-040)* | API server + `ollama` only |
| `faultline-system` → `ollama` pod *(D-040)* | **nothing** at runtime (the model is pre-loaded during setup) |

The "k6 can only hit the shop" guarantee is enforced **at the network layer, not only in k6 config.** A typo in a script cannot turn into a DoS on a real site.

---

## 4. Data flows & Alerting Integrity

### 4.1 Data flows

| Flow | Path |
|---|---|
| Metrics | targets → Prometheus (15 s scrape) → Grafana / alert rules |
| Logs | pods → Alloy → Loki → Grafana Explore |
| Alerts | Prometheus rules → Alertmanager → `pager` webhook → ledger + CLI (+ optional chat webhook) |
| Learner actions | kube-apiserver audit log (file, host-mounted) → `audit-tailer` → ledger |
| Deploy markers | Injector rollouts as `ci-bot` → Grafana annotation "deploy api 1.8.0 by ci-bot" (**realistic, intended**) |
| Drill markers | **Never written to live dashboards.** "Drill started at…" would spoil the timing. Written to the Debrief dashboard only after resolution. |

### 4.2 Alerting Integrity: the three rules (mandatory, Round 2)

| # | Rule | Why |
|---|---|---|
| AI-1 | **Pages fire only on sustained, user-facing symptoms**, never on a single data point or a cause metric | A page must mean "customers are hurting now and it isn't going away by itself" |
| AI-2 | **The alerting pipeline is proven to work before every drill** (pre-flight) | A drill with a broken pipeline teaches the wrong lesson ("no page = all good") |
| AI-3 | **Simulated app failures and monitoring failures are separate domains**, with separate routing and separate consequences | The learner must never debug Faultline's own monitoring thinking it's the incident |

### 4.3 AI-1: sustained user-facing symptoms (D-025)

Every `severity=page` rule must satisfy **all** of these. `promtool` tests and a rule linter in CI enforce them:

| Requirement | Implementation | Prevents |
|---|---|---|
| **User-facing SLI only** | Page rules may reference only SLI series (checkout/browse success and latency at the edge, order-confirmation freshness from the DB, §2.1). CPU, pool, queue depth and restarts are `warning` only. The exact SLI math and rule expressions live in 03 §1.4. | Paging on causes that customers may not feel |
| **Multi-window AND** | Burn rate must be high over a **short and a long** window at the same time (drill-compressed: 5 m **and** 30 m, D-022) | A 30-second blip paging someone |
| **`for:` ≥ 2 m** | Condition must hold continuously before firing | Single-evaluation spikes |
| **Rate windows ≥ 4× scrape interval** | `rate(...[1m])` minimum with 15 s scrape | Ratios computed from one or two samples |
| **Minimum-traffic guard** | The burn-rate rule evaluates only when **both** windows contain ≥ N valid events (per-SLO values in 03 §1.4). Below the guard the rule is silent by design, and `SLILowTraffic` takes over (§4.3.1). | "1 of 2 requests failed = 50 % errors" during the night dip of the traffic curve |
| **No-data is not healthy** | Missing telemetry and low traffic are **separate conditions with separate routing** (§4.3.1, D-033): `SLIMissing` (expected series absent or stale for 3 m) → **`domain=platform`**. `SLILowTraffic` (traffic below the guard) → burn-rate pages suppressed, a synthetic probe verifies route reachability. Because page SLIs are measured at the edge and the DB (§2.1), crashed api pods show up as **5xx at the edge**, not as missing data. | Burn-rate rules evaluating *empty* → silence instead of a page. Also: blaming the shop when Faultline's own telemetry broke. |
| **Resolve is sustained too** | Alertmanager `resolve_timeout` + the rule's own windows mean recovery must also be sustained before "resolved" is sent | Flapping fire/resolve/fire |

**Mandatory `promtool` test cases per page rule:**
1. A sustained breach **fires** within the expected time.
2. A **single 30 s spike does not fire**.
3. Low-traffic noise (night dip) **does not fire** a burn-rate page. It fires `SLILowTraffic` (info) only.
4. A missing SLI series fires `SLIMissing` with `domain=platform`, and **no** shop page.
5. Low traffic **plus** a failing synthetic probe fires `ShopJourneyUnreachable` (page).
6. All api pods down (edge returns 503) fires the **availability page**, not `SLIMissing`.

### 4.3.1 Missing telemetry vs. low traffic (A1, D-033)

| Alert | Condition (illustrative PromQL) | `for` | Domain / severity | Effect |
|---|---|---|---|---|
| `SLIMissing{sli=…}` | The SLI's source series is absent or stale: `absent_over_time(traefik_router_requests_total{router=~"shop-shop-checkout-.*@kubernetescrd"}[3m])` **or** `up{job="kube-system/traefik"} == 0`. For SLO-3: `absent_over_time(faultline_orders_paid_total[3m]) unless on() (pg_up == 0)` | 3m | **`platform`** | Drill **PAUSED** (§4.4) with the learner banner. Never a learner incident. |
| `SLILowTraffic{journey=…}` | Valid events below the guard in the short **or** the long window, e.g. `sum(increase(traefik_router_requests_total{router=~"shop-shop-checkout-.*@kubernetescrd", code!~"4.."}[5m])) < 150` | 5m | `shop` / `info` | That journey's burn-rate page is suppressed by its own guard. Shown on dashboards. Not paged. |
| `ShopJourneyUnreachable{journey=…}` | `SLILowTraffic` active **and** `avg_over_time(probe_success{journey=…}[3m]) < 0.5` (blackbox-exporter through the ingress, §2.2) | 2m | `shop` / **page** | Replaces burn-rate paging while traffic is too low for valid statistics |
| `TrafficGeneratorDegraded` | k6 sent-request rate < 50 % of the active profile's expected rate (k6's own metrics in `traffic`) | 2m | **`platform`** | Low traffic caused by Faultline's simulated customers, not the shop → PAUSED |

**Decision rule:** *data absent* = Faultline is blind (**platform**). *Data present but thin* = customers are quiet; the statistics are not valid, so the **probe decides** (**shop**). *k6 not sending* = the simulator is broken (**platform**).

> **Edge case: DB down.** If Postgres dies, the SLO-3 custom queries fail and their series disappear. That is a real shop failure, so `SLIMissing` for SLO-3 is suppressed while `pg_up == 0` (`pg_up` is `domain=shop`). Checkout fails at the edge at the same moment, so the availability page fires.

> **Edge case: only one page path per journey.** `ShopJourneyUnreachable` requires `SLILowTraffic`, so at normal traffic only the burn-rate rules can page. Probes are excluded from the customer SLIs (separate `shop-probe` router), so they never dilute them.

### 4.4 AI-3: separating app failures from monitoring failures (D-027)

Every alert carries a `domain` label:

| Domain | Examples | Routed to | Consequence |
|---|---|---|---|
| **`shop`** (simulated app) | SLO burn, `ShopJourneyUnreachable`, `SLILowTraffic` (info), shop warnings, `pg_up` / `rabbitmq_up`, `up{namespace="shop"} == 0` (warning) | Learner (page / warning / info) | Part of the drill |
| **`platform`** (Faultline itself) | **`SLIMissing`** (§4.3.1), `TrafficGeneratorDegraded`, Watchdog dead-man expired (§4.6), Prometheus/Loki/Alertmanager unhealthy, rule-evaluation failures, notification failures, scrape failures of Plane B or of SLI sources, controller heartbeat stale | **Controller only** (+ CLI banner) | Drill **PAUSED**. If not recovered in 5 min → **INVALID (platform)**. No learning signals counted. |

**Learner-visible behavior when `platform` fires:** `faultline watch` and a Grafana banner show *"⚠ MONITORING DEGRADED — drill paused. This is a Faultline platform issue, **not part of the scenario**."* The learner is never left wondering whether the monitoring outage is the puzzle.

**Hard boundary:** No scenario may target Plane B (enforced by injector RBAC, 02 §3.2). A future "monitoring is lying" scenario would need an explicit superseding decision and its own domain design.

> **Edge case: exporter in the shop namespace.** `postgres_exporter` and the RabbitMQ metrics plugin live in `shop`. If the DB dies, the exporter reports `pg_up == 0`. That is a **shop** signal, because the app failure is real. If the exporter *process itself* is unscraped while the DB is fine, that is a **platform** signal. Rule: `pg_up` / `rabbitmq_up` are `domain=shop`, and `up{job="postgres-exporter"}` is `domain=platform`.

### 4.5 AI-2: alerting-pipeline pre-flight validation (D-026)

The baseline check (03 §2) runs **pipeline pre-flight** *before* any fault is injected. Every check must pass, or the drill is **REFUSED** with the failing check named:

| # | Check | How | Proves |
|---|---|---|---|
| PF-1 | Scrape health | All required targets `up == 1`. `prometheus_target_scrape_pool_exceeded_*` = 0. | Metrics are flowing |
| PF-2 | Rule health | `prometheus_rule_evaluation_failures_total` not increasing. All rule groups loaded. | Alert rules actually evaluate |
| PF-3 | **Watchdog heartbeat** | The always-firing `Watchdog` alert (`domain=platform`; its route uses `group_wait: 0s`, `group_interval: 30s`, `repeat_interval: 30s`) resets the controller's dead-man timer. Pass = 3 consecutive arrivals with gaps ≤ 45 s. | Prometheus → Alertmanager → controller path is alive, and keeps being watched by independent observers (§4.6) |
| PF-4 | **End-to-end delivery probe** | **4a** Controller sets `faultline_pipeline_probe{probe_id=<uuid>} = 1` → rule `FaultlinePipelineProbe` (`for: 30s`, `domain=platform`, `probe=true`) → Alertmanager → pager webhook, matched by `probe_id`. **4b** The pager pushes a `system:preflight` notice to the learner's connected `faultline watch` stream, which returns a delivery receipt (shown as *"✓ pager connected"*). If an optional chat webhook is configured, a test message must return HTTP 2xx. **4c** Probe cleared → `resolved` arrives (`send_resolved: true`). | The full chain works **right now**, including `for:` evaluation, routing, and delivery **to the learner's screen** |
| PF-5 | Notification health | `alertmanager_notifications_failed_total` not increasing | Receivers work |
| PF-6 | Log pipeline | A canary log line written by the controller is queryable in Loki within 60 s | Learners will be able to see logs |
| PF-7 | Clean slate | No `domain=shop` page alerts firing. SLOs green for 2 min. | We don't inject on top of an unknown fault |

**PF-4 timing budget (hard limits):**

| Hop | Worst case |
|---|---|
| Probe metric scraped (scrape interval 15 s) | 15 s |
| Rule evaluation sees it (eval interval 15 s) | 15 s |
| `for: 30s` + the confirming evaluation | 45 s |
| Alertmanager `group_wait` (probe route: 5 s) | 5 s |
| Webhook delivery to the pager | ≤ 5 s |
| **4a: FIRING at the pager** | **≤ 85 s → timeout 120 s** |
| **4b: pager → `faultline watch` receipt (+ chat 2xx)** | **≤ 10 s → timeout 20 s** |
| **4c: RESOLVED at the pager after clear** (scrape + eval + `group_interval` 5 s + delivery) | **≤ 45 s → timeout 90 s** |

PF-4 takes about 4 min in the worst case and runs in parallel with PF-7's 2-minute green window. A hop over its timeout → **REFUSED**, naming the hop (`PF-4a` / `PF-4b` / `PF-4c`). `faultline drill arm` therefore **requires a connected `faultline watch` session**. Without one, PF-4b cannot be proven.

**Probe isolation:** `probe=true` alerts are routed **only** to the controller. The learner's feed shows only the neutral *"✓ pager connected"* receipt, never the probe alert itself, and the chat webhook gets only a labelled test message. Probes are recorded in the ledger as platform events, not incident events.

**Continuous, not only at start:** the Watchdog check (PF-3) runs for the **whole drill**, through three independent observers (§4.6). If any of them trips mid-drill → `platform` failure → PAUSED (§4.4). This closes the gap where the pipeline breaks *after* pre-flight and the learner believes "no page = fixed".

> **Trade-off:** Pre-flight adds ~2–4 minutes to every drill start. It is accepted: one ghost drill costs more trust than many short waits.

### 4.6 Watchdog independence: who watches the watchdog (A4, D-033)

The Watchdog proves that Prometheus → Alertmanager → pager is alive. Its **absence** must be detected by something that does **not** run inside Prometheus or Alertmanager. If either of them is down, no alert about it can fire.

| Observer | Watches | Mechanism (independent of…) | On failure |
|---|---|---|---|
| **O1 Controller dead-man timer** | Watchdog arrivals | An in-process timer in the `pager` module, reset by every Watchdog webhook. It is **not** a Prometheus rule. *(independent of Prometheus and Alertmanager)* | No Watchdog for **> 90 s** (3 × `repeat_interval`) → `platform` failure → PAUSED |
| **O2 Reaper heartbeat check** | The controller itself | The controller renews a K8s `Lease` `faultline-controller-heartbeat` every 10 s, including `last_watchdog_at`. `fault-reaper` (every 1 min, separate pod) reads it. *(independent of the controller process)* | Heartbeat stale > 60 s, **or** `last_watchdog_at` stale > 120 s, during an active drill → the reaper sets `platform_degraded=true` on the drill-state object. Faults keep expiring under L3 (§7.2). |
| **O3 Learner CLI** | The controller's view | `faultline watch` polls `/status` every 10 s. The response carries `last_watchdog_at`. *(independent of the in-cluster alerting path)* | Controller unreachable for 30 s, **or** `last_watchdog_at` older than 90 s → the CLI itself shows *"⚠ MONITORING DEGRADED — drill paused. This is a Faultline platform issue, not part of the scenario."* |

No single component failure leaves the learner believing "no page = fixed". O1 catches a Prometheus or Alertmanager outage. O2 and O3 catch a hung or dead controller. O3 times out on its own if its connection hangs.

> **Trade-off:** O3 duplicates the banner logic in the CLI. Accepted: it is the only observer that still works when the whole cluster is unreachable.

---

## 5. Local-first runtime (default)

**k3d only for MVP (D-002).** Docker Compose is not supported.

- Cluster: 1 server + 2 agents. Multiple nodes make node-level signals and pod scheduling realistic.
- Local image registry through `k3d registry`. All image versions are pinned.
- One-command lifecycle:

| Target | Effect |
|---|---|
| `make up` | Create the cluster, deploy all planes, seed data, start baseline traffic |
| `make down` | Delete the cluster |
| `make reset` | Restore the shop DB snapshot, purge the queue, re-deploy baseline versions, keep the ledger |
| `make drill S=s2` | Shortcut for `faultline drill arm s2` |
| `make status` | Health of all planes |

### 5.1 Resource budget (estimate, **must be measured in P1**)

| Plane | Est. RAM |
|---|---|
| Shop (api ×3, worker ×2, sims, postgres, rabbitmq) | ~1.5 GB |
| Observability (Prometheus, Loki, Grafana, Alloy, Alertmanager, exporters) | ~2.5 GB |
| Control plane | ~0.3 GB |
| k3d / k3s overhead | ~1 GB |
| **Total** | **~5–6 GB** → needs a 16 GB host with ≥ 8 GB given to Docker |
| + AI Diagnostics, analyzers only (D-040) | ~0.1 GB |
| + local LLM (`explain.backend = ollama`, ~4B model) | **~3–5 GB** (A-11, R-07): needs ≥ 12 GB for Docker. Opt-in only. |

> **Assumption A-02:** Windows + Docker Desktop (WSL2) is a supported host, because the builder uses it. macOS and Linux are expected to work but are untested until P5.

### 5.2 Platform edge cases (local)

| Event | Risk | Handling |
|---|---|---|
| Laptop sleeps mid-drill | Time jump → alerts misfire, `for:` durations break | The controller detects a wall-clock gap > 2 min → drill **paused → invalidated** (not the learner's fault) |
| Docker restarts | Cluster comes back in an odd state | `make status` health check. The drill is invalidated. `make reset`. |
| Learner breaks the shop beyond repair | Can't continue | `make reset`. The ledger keeps the record. |
| Low RAM / OOM of Prometheus | Blind learner, false signals | Resource requests/limits on Plane B. Pre-flight checks that Prometheus is healthy. |

---

## 6. Optional AWS deployment (post-MVP, guarded)

**Shape (D-014):** **one EC2 instance running k3s** with the *same* manifests (Kustomize overlay `aws`). **No EKS** (its control plane costs money 24/7), **no NAT Gateway**, **no load balancer**, **no Elastic IP**.

| Guardrail | Mechanism |
|---|---|
| No public ingress | Access only through **SSM Session Manager port-forwarding**. The security group has **zero inbound rules**. |
| Self-destruct (dead-man switch on the box itself) | user-data schedules `shutdown -h +240`, with `instance_initiated_shutdown_behavior = terminate`. The box dies after 4 h even if every other mechanism fails. |
| Reaper | Scheduled GitHub Action (OIDC role, no long-lived keys) destroys resources tagged `project=faultline` older than their `ttl` tag |
| Budget | AWS Budgets: monthly cap (Q-05), alerts at 50 / 80 / 100 % actual + 100 % forecast |
| Tagging | Mandatory `project`, `owner`, `ttl`. CI policy check fails untagged resources. |
| Leftover check | `make cloud-verify` lists every resource with `project=faultline` after `make cloud-down` |
| Storage | EBS `delete_on_termination = true`. No snapshots. |
| Spot | Optional (`use_spot = true`). Interruption = drill invalidated. |
| IAM | Least-privilege Terraform role. No root keys. |
| State | Local Terraform state for MVP (trade-off: single-user only). S3 + locking later. |

> **Cost note:** Instance size and price are **not locked**. Verify current on-demand/spot pricing for a 16 GB instance in the chosen region before enabling cloud mode (Q-05).

---

## 7. Control-Plane Resilience (mandatory, Round 2)

Three guarantees:

| # | Guarantee | Decision |
|---|---|---|
| CR-1 | **Incident state is persisted independently of the simulated app** | D-028 |
| CR-2 | **Fault TTLs auto-expire even if the controller restarts or never comes back** | D-029 |
| CR-3 | **Mitigations and control actions are idempotent, and never create duplicate incidents** | D-030 |

### 7.1 CR-1: independent incident state (D-028)

| Layer | What | Survives |
|---|---|---|
| **Control store** | SQLite on a PVC in `faultline-system`: drill state, resolved parameters, fault leases mirror, ledger events | Controller pod restart, **any** shop failure, `make reset` |
| **Write-ahead intent log** | Before every mutating step the controller writes `intent(step_id, pending)`, then acts, then writes `applied`. On restart, any `pending` step is re-evaluated against real cluster state. | A crash *between* deciding and acting |
| **Host export** | Every committed ledger event is appended by an outbox drainer to `drills/<drill-id>/ledger.jsonl` on the host (mounted volume), following the commit protocol in §7.1.1 | Cluster deletion (`make down`), Docker restart, **as audit history only, not as a restorable cluster** |
| **Isolation from shop** | No shared DB, no shared PVC, no shared namespace with the shop. `make reset` restores the shop DB snapshot and **never touches** the control store. | S2 exhausting Postgres, S3 flooding logs, a learner deleting things in `shop` |

**Ledger integrity:** events are append-only with a monotonically increasing sequence number and a hash chain (`hash = H(prev_hash + event)`). A tampered or truncated ledger is detectable when the post-mortem is generated.

#### 7.1.1 Commit protocol: SQLite WAL → host export (C1, D-034)

**Source of truth:** SQLite (WAL mode, `synchronous=FULL`). The host file is a **derived, append-only copy**. The order is always **SQLite commit first, host export second**.

**Event envelope:** `event_id` (unique, and deterministic wherever an upstream ID exists: audit `auditID`, alert key (§7.3), CLI client request ID; otherwise UUIDv7) · `drill_id` · `seq` (per drill, gap-free, assigned **inside** the transaction as `max(seq)+1`) · `ts` · `type` · `payload` · `prev_hash` · `hash = H(prev_hash ‖ canonical_json(event without hash))`.

| Step | What happens |
|---|---|
| **1. Single transaction** | `INSERT event` (constraints `UNIQUE(event_id)` and `UNIQUE(drill_id, seq)`) + update the drill-state row if this is a state transition + `INSERT export_outbox(drill_id, seq)` → `COMMIT`. A state transition **exists only once this commit succeeds**. A duplicate `event_id` aborts the transaction and returns the existing event (idempotent write). |
| **2. Side effects after commit** | Mutating steps follow the intent pattern: `intent(step_id, pending)` committed → act → `applied` committed. On restart, `pending` intents are re-evaluated against real cluster state. |
| **3. Export (at-least-once)** | The outbox drainer appends `canonical_json(event) + "\n"` to `ledger.jsonl`, calls `fsync`, then commits `exported_seq = seq` (high-water mark). It exports strictly in `seq` order. |
| **4. Crash between append and mark** | On restart the same line is appended again. Readers dedup on `(drill_id, seq)` and require an identical `hash`. A duplicate `seq` with a **different** hash is a `ledger_conflict` (treated as tampering). |

**Startup reconciliation (gap detection):**

| Observed | Meaning | Action |
|---|---|---|
| `host_max_seq == exported_seq == db_max_seq` | In sync | — |
| `host_max_seq < db_max_seq` | Export lagged or crashed | Re-export `host_max_seq+1 … db_max_seq` |
| A `seq` gap inside the host file | Lost append | Re-export the missing range from SQLite. Readers always sort by `seq`. |
| `host_max_seq > db_max_seq`, or a hash mismatch for the same `seq` | Control store lost or rolled back, or tampering | Record `ledger_divergence` (platform) → the active drill is **INVALID**. The host file is kept untouched as evidence. |
| Range missing in both | Unrecoverable gap | Record `ledger_gap{from,to}`. The post-mortem shows the gap explicitly. `seq` is never renumbered. |

**What the host export is, and what it is not:** it **preserves audit history** after `make down` or a cluster loss, and lets `faultline postmortem --from drills/<id>/ledger.jsonl` regenerate the timeline offline. It is **not** a restore mechanism. Faultline never rebuilds a live cluster or resumes a drill from the host file. A drill whose cluster was deleted ends as **ABORTED (cluster deleted)**, inferred from the last exported `seq` if the controller could not write it.

### 7.2 CR-2: fault TTLs that expire without the controller (D-029)

Every injected fault is a **fault lease**. Its TTL clock starts when the lease is created in `PENDING`, **before** any injection step: `ttl_started_at = now()`, `expires_at = ttl_started_at + preflight.timeout + timebox + 10 min` (hard maximum 90 min). Because the clock starts before injection, a hung or half-applied step still expires. Expiry is enforced by **three independent layers**, so no single failure leaves a fault running:

| Layer | Mechanism | Works if the controller is… |
|---|---|---|
| **L1 Source-level TTL** | Where the channel supports it, the fault carries its own expiry. Traffic overlays are k6 runs with a hard `duration`, so they stop by themselves. Injected messages carry an AMQP per-message `expiration`. | dead, deleted, or never restarted |
| **L2 Controller reconcile** | On startup **and** every 15 s: any lease past `expires_at` → CAS to `REVERTING` → guarded revert → `REVERTED` | running |
| **L3 Independent reaper** | `fault-reaper` CronJob (every 1 min, its own ServiceAccount, separate pod). It reads leases stored as **Kubernetes objects** (ConfigMaps in `faultline-system`, invisible to the learner) and applies the recorded guarded revert through the same CAS. It does **not** depend on the controller process or its SQLite file. | crash-looping, hung, or deleted |

#### Lease state machine (C2, D-034)

```
PENDING ──CAS (controller)──► APPLYING ──channel confirms desired state──► ACTIVE
   │                             │                                          │
   │ expired / abort             │ step error / timeout / expired           │ expired / resolved / abort
   ▼                             ▼                                          ▼
REVERTING ◄──────────────────────┴──────────────────────────────────────────┘
   │ guarded revert done (or no-op)
   ▼
REVERTED   terminal · outcome = reverted | neutralized_by_learner | nothing_applied
```

| Rule | Detail |
|---|---|
| **Authoritative copy** | The K8s object (ConfigMap `lease-<drill_id>-<step_id>` in `faultline-system`). SQLite holds a mirror, updated after each successful CAS and reconciled on startup. **K8s wins.** |
| **CAS** | Every transition is an update conditioned on `metadata.resourceVersion` **and** the expected current `status`. On a conflict the loser re-reads and stops if the lease is already `REVERTING` / `REVERTED`. Only the controller moves `PENDING → APPLYING → ACTIVE`. The controller (L2) and the reaper (L3) may both attempt `→ REVERTING`, and exactly one wins. |
| **Write-ahead + TTL start** | The lease exists in `PENDING` (with `ttl_started_at`, `expires_at`, revert spec and guard) **before** the channel is touched. A fault can never exist without a lease, and its TTL is already running. |
| **Fingerprint at ACTIVE** | On `APPLYING → ACTIVE` the controller records `applied_fingerprint`: exactly what it applied. Examples: `deployment/api: image=api:1.8.0, pod-template-hash=<h>, generation=<g>` + `configmap/api-config: data-hash=<h>`, or `message_id=<drill_id>:poison:1, body_sha256=<h>`. |
| **Idempotent revert** | Reverts are declarative desired state, applied only through the guard below. A revert on a `REVERTED` lease is a no-op. Two parallel reverts are prevented by CAS. |
| **Guard: never overwrite a learner fix** | Before writing, the reverter compares live state with `applied_fingerprint`. If **any** target in the lease no longer matches (anything changed since ACTIVE: a learner rollback, a fix-forward, a ConfigMap edit, the message already moved), it writes **nothing** and closes the lease as `REVERTED (neutralized_by_learner)`. Faultline only ever reverts **its own unmodified change**. |
| **PENDING / APPLYING expiry** | The revert still runs, because the channel may have partially applied. The guard makes this safe. If nothing was applied, outcome = `nothing_applied`. |
| **Timebox safety** | The TTL covers pre-flight + the full timebox + 10 min, so expiry never pulls a fault away *while a learner is legitimately working on it*. |
| **Spoiler safety** | Leases, fingerprints and revert specs live only in `faultline-system`. Nothing is written onto shop objects (no `revert-by` annotations). |

> **Edge case: learner already fixed it differently.** In S1 the learner fixed forward (added the missing key to the ConfigMap) instead of rolling back. When the lease expires, the ConfigMap's data hash no longer matches the fingerprint, so the guard blocks the revert. The learner's fix stays in place, and the ledger shows `fault_expired (neutralized_by_learner)`. *(v0.2 let the reaper "revert to baseline" here. That is superseded by D-034.)*

> **Edge case: `make reset` during a drill.** `make reset` first expires all active leases through the controller (or the reaper if the controller is down), then restores the snapshot. It never resets while leases are active.

### 7.3 CR-3: idempotency and no duplicate incidents (D-030)

**Incident identity: exactly one incident per drill.** `incident_id = drill_id`. Every alert during the drill attaches to it.

| Situation | Without the rule | Design |
|---|---|---|
| Alertmanager re-notifies (`repeat_interval`) | New incident every few minutes | **Layer N (below):** same alert key → **no ledger event**. Only `renotify_count` on the alert record goes up. |
| Alert flaps (fire → resolve → fire) | Several incidents | **Layer E:** `alert_resolved`, then `alert_refired`, on the same incident. A refire during VERIFYING fails verification → back to ACKED. |
| A second page alert fires (S2: latency, then availability) | Two incidents | **Layer E:** `additional_alert` on the drill's incident. The timeline shows the escalation. |
| `faultline mitigated` sent twice / CLI retried on a network error | Two verification runs, double ledger entries | Every CLI call carries a client request ID. Ledger enforces a unique `event_id`. If a verification is running, the same call returns its status. A new attempt starts only after the previous one finishes. |
| Controller restarts and re-reads the audit log | Learner actions duplicated in the timeline | Dedup on the audit event's `auditID` |
| Injector step retried after a crash | Fault applied twice (for example two poison messages) | Steps are **desired-state** ("api image = 1.8.0") or carry an idempotency key ("publish message with `message_id = drill_id:poison:1`" → publish only if not already recorded) |
| Revert run by both L2 and L3 at once | Conflicting writes | Guarded desired-state revert + lease CAS (`ACTIVE → REVERTING`, §7.2). The loser is a no-op. |

#### Three dedup layers, one incident (C3, D-034)

Repeated **notifications** are not the same thing as new **events**. They are handled by different layers:

| Layer | Question it answers | Key | Result |
|---|---|---|---|
| **N: Notification dedup** | "Is this the same notification again?" | `alert_key = H(fingerprint, startsAt, status)` | A repeat (`repeat_interval`, webhook retry, Alertmanager resend) is **dropped from the timeline**. It only updates `renotify_count` / `last_notified_at` on the alert record, a mutable side table that is **not** the ledger. |
| **E: Meaningful alert and state events** | "Did something change that a responder would care about?" | A new `alert_key` | First page of the drill → `alert_fired` (→ PAGED). New fingerprint while the incident is open → `additional_alert`. `firing → resolved` → `alert_resolved`. `resolved → firing` (new `startsAt`) → `alert_refired`. A label or severity change is a new fingerprint → `additional_alert`. Drill state transitions (ACKED, VERIFYING …) are E-layer events too. |
| **L: Ledger write dedup** | "Was this exact event already written?" | `event_id` (`= alert_key` for alert events, `auditID`, client request ID) | A retried write returns the existing row (§7.1.1) |

**Incident scope:** every E-layer event carries `incident_id = drill_id`. No layer ever creates a second incident during a drill. Alerts that arrive after CLOSED, or with `probe=true` or `domain=platform`, are recorded as platform events, not incident events.

#### Rollback precision: pinned undo vs. the double-undo trap (C4, D-034)

`kubectl rollout undo` without a flag means *"go to the revision before the current one"*. That is **relative**, so it is **not idempotent**.

| Step | Command | Revision history after (S1 example) | Running |
|---|---|---|---|
| Baseline | — | rev 3 = `api:1.7.2` | 1.7.2 |
| Fault | CI rolls out 1.8.0 | rev 4 = `api:1.8.0` | 1.8.0 ❌ |
| **Safe pinned rollback** | `kubectl rollout history deployment/api` → find last-good (rev 3 = 1.7.2) → `kubectl rollout undo deployment/api --to-revision=3` | rev 4 = 1.8.0, **rev 5 = 1.7.2** (rev 3 is renumbered to 5) | 1.7.2 ✅ |
| Pinned command repeated | `kubectl rollout undo deployment/api --to-revision=3` again | unchanged | **Fails loudly** (`unable to find specified revision`). 1.7.2 stays ✅ |
| **Trap: plain undo twice** | `kubectl rollout undo deployment/api`, twice | 1st: rev 5 = 1.7.2. 2nd: "previous" is now rev 4 → **rev 6 = 1.8.0** | 1.8.0 ❌ (the bad release is back) |

An equally safe alternative is declarative: `kubectl set image deployment/api api=api:1.7.2` (safe to repeat). Other idempotent learner actions: `kubectl scale --replicas=N`, `kubectl apply`. Imperative "add 2 replicas" styles are not idempotent.

Faultline does **not** block the trap. Runbooks teach the pinned form. The verifier judges the **resulting state**, so the second plain undo honestly fails verification.

**`mitigation-reverted` evaluation (objective, 03 §8):** raised when **both** of these hold after a learner mutation on a scenario-relevant object:
1. **Resulting revision:** the live state matches the fault's `applied_fingerprint` again (§7.2). Example: the deployment's current pod-template hash and image equal the faulty revision's (`api:1.8.0`).
2. **SLO impact:** within 5 min of that action, the affected SLI's 5 m bad ratio crosses its page threshold again, or a page alert refires (`alert_refired`), **after** it had been recovering (page resolved or R1 window started).

The signal records the command, revision before → after, the resulting image, and the SLO delta. Condition 1 without 2 (caught and fixed within a minute) raises no signal, but R3 still fails while the bad revision runs. Condition 2 without 1 is a different problem and is not this signal.

### 7.4 Other platform failure modes

| Failure | Impact | Design response |
|---|---|---|
| Prometheus / Alertmanager / Loki unhealthy | Verification or alerting impossible | `domain=platform` → PAUSED → INVALID after 5 min (§4.4). No learning signals counted. |
| Pre-flight: expected scenario alert never fires | Learner hunts a ghost | Auto-revert, INVALID, logged as a **scenario bug** (03 §2) |
| Noise trips a page | False incident | Noise budget check. If it happens: INVALID + scenario bug. |
| Two drills at once | State collision | Runner enforces one active drill (MVP). The lease store rejects a second `arm`. |
| Laptop sleep / clock jump | Broken `for:` windows | Gap detection → PAUSED → INVALID (§5.2) |

---

## 8. Technology choices & trade-offs

| Area | Choice | Main alternative | Why this one |
|---|---|---|---|
| Runtime | k3d | kind, Compose | Light, built-in NetworkPolicy, multi-node, local registry |
| Queue | RabbitMQ (quorum queues) (D-016) | Redis Streams, PG-based outbox | Native DLX + `delivery-limit`, mature metrics, realistic redelivery semantics for S3 |
| Metrics stack | kube-prometheus-stack (trimmed) | Plain Prometheus | k8s signals for free |
| Log collector | Grafana Alloy | Promtail (deprecated), Fluent Bit | Current, one agent |
| Ledger store | SQLite on PVC | Separate PostgreSQL | One writer, zero ops. Kept separate from the shop DB. |
| Control plane | Modular monolith (D-021) | Microservices | Scope discipline |
| Learner UX | CLI + Grafana (D-012) | Web console | No UI project in MVP |
| Cloud | Single EC2 + k3s | EKS | Cost, and the manifests stay identical |
| AI diagnostics (D-040) | K8sGPT `serve` (pinned) + optional Ollama | K8sGPT Operator, HolmesGPT, custom analyzers | Deterministic analyzers first, LLM optional. Per-incident timing. No paid API. HolmesGPT (agent with tools) is a post-MVP comparison candidate. |

---

## 9. Assumptions (this document)

| ID | Assumption |
|---|---|
| A-02 | 16 GB host; Windows/WSL2 supported |
| A-03 | One learner, one active drill at a time |
| A-04 | ~~App language Python/FastAPI until Q-01 is decided~~ **Resolved:** Python/FastAPI is Locked (D-036) |
| A-05 | kube-apiserver audit logging can be enabled and host-mounted in k3d (verify in P0) |
| A-06 | The k3s NetworkPolicy controller enforces egress rules as documented (verify in P0 with a negative test: k6 → external URL must fail) |
| A-09 | K8sGPT v0.4.41 `serve` exposes an analyze API with JSON `Result` output usable from the controller (else: the CLI-as-Job fallback, §2.4.1) |
| A-10 | One Grafana dashboard can combine `faultline_diag_*` metrics and Loki finding details |
| A-11 | A ~4B Ollama model fits next to the full stack (§5.1) |
| A-12 | K8sGPT analyzers detect a missing Secret / key reference without Secret read access (via Pod status / events) |
