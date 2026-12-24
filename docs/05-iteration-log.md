# 05 — Iterative Refinement Protocol & Iteration Log

> **Status:** Living · **Version:** v0.10 · **Round:** 10 · **Date:** 2026-12-23
> **Related:** [01](01-vision-and-prod-feel.md) · [02](02-architecture.md) · [03](03-scenarios-and-oncall-flow.md) · [04](04-repo-and-docs-structure.md) · [guides/ai-diagnostics](guides/ai-diagnostics.md)
> **Decisions referenced:** all (D-001 … D-063)
> **Round 3 changes (Architecture Review):** D-025 … D-032 promoted to Locked · D-033 … D-039 added (Locked) · Q-01, Q-06, Q-12 resolved · Round 3 entry with the 15-item traceability table (§4) · §1.1 status vocabulary aligned with 04 §4
> **Round 4 changes (AI Diagnostics / K8sGPT):** D-040 … D-043 added · D-032 scope clarified (D-041) · Round 4 entry (§4) · Q-13 … Q-15 · A-09 … A-12 · R-07, R-08
> **Round 5 changes (P0 built):** D-044, D-045, D-046 · Round 5 entry (§4) · A-05 validated · A-06 moved to P1
> **Round 6 changes (P1a shop built):** D-047 … D-050 · Round 6 entry (§4)
> **Round 7 changes (P1b queue + worker built):** D-051 … D-054 · Round 7 entry (§4) · Q-16 · A-13 · A-02 partly measured
> **Round 8 changes (P1c simulated customers written):** D-055, D-056 · Round 8 entry (§4) · A-06 test written (not yet run)
> **Round 9 changes (P1c verified, P1d SLOs + dashboards built):** D-048 verified · D-057 … D-061 · Round 9 entry (§4) · A-06 validated · A-02 measured with traffic · Q-17
> **Round 10 changes (CI):** D-062, D-063

This file is the **memory of the project**. Every piece of feedback, every new constraint and every realism tweak lands here first. Then it is applied to the affected docs. Nothing is silently changed or deleted.

---

## 1. Protocol: what happens each round

1. **Capture:** Record your input verbatim (or summarized) under a new Round heading (§4).
2. **Classify:** Each item becomes one of:
   - `constraint` (a hard rule, for example "must run on 8 GB")
   - `refinement` (sharpen an existing decision)
   - `realism` (make it feel more like prod)
   - `scope` (add / cut / defer)
   - `question-answer` (resolves a Q-NN)
3. **Impact analysis:** List the affected docs and sections, and any decision it **supersedes** or **conflicts** with.
4. **Decide:** Create a D-entry. If it reverses an older decision, the old one gets `Status: Superseded by D-NNN`. It is **never deleted**.
5. **Apply:** Update the affected docs. Bump each doc's version and round in its header. Reference the D-ID inline where the change lives.
6. **Report back:** At the end of the round, the change summary (§5) lists what changed, where, and which trade-offs were accepted.
7. **Escalate conflicts:** If new input conflicts with a **Locked** decision, it is not applied automatically. It is flagged and needs your explicit confirmation.

### 1.1 Decision statuses

`Proposed` (made by the architect, awaiting your review) → `Accepted` (you confirmed) → `Locked` (frozen for MVP; changing it needs an explicit supersede) · or `Superseded by D-NNN` · or `Rejected`

> **Current state (R3):** D-025 … D-039 are **Locked** (user sign-off after the Architecture Review). D-001 … D-024 are still **Proposed**. They are in effect, but they can change without a supersede until you confirm them.
>
> *Doc* statuses (Draft / Review / Locked / Living) are a separate vocabulary, defined in 04 §4 (D-039).

---

## 2. Decision log format

| Field | Meaning |
|---|---|
| **ID** | `D-NNN`, never reused |
| **Date / Round** | When and in which feedback round |
| **Type** | constraint / refinement / realism / scope / architecture |
| **Decision** | What we decided, in one or two sentences |
| **Why** | The reason |
| **Impact (Arch/Docs)** | What it changes, with doc § references |
| **Trade-offs** | What we give up, and the risks accepted |
| **Status** | Proposed / Accepted / Locked / Superseded / Rejected |

---

## 3. Decision log

| ID | Date / Round | Type | Decision | Why | Impact (Arch / Docs) | Trade-offs | Status |
|---|---|---|---|---|---|---|---|
| D-001 | 2026-11-23 / R1 | scope | Product is **Faultline**. The simulated business is the fictional **Faultline Demo Shop**. Everything simulated is labelled (`SIMULATED`, `[SIM]`, `sim-$`). | Honesty and no impersonation | 01 §3 | Slightly less "immersive" than a branded fake company | Proposed |
| D-002 | R1 | architecture | **k3d is the only supported runtime in MVP.** Docker Compose is not supported. | Kubernetes signals are part of the learning. One runtime = half the work. Built-in NetworkPolicy. | 02 §5, 01 §6.2 | Higher entry bar (RAM, k8s basics). Compose users excluded. | Proposed |
| D-003 | R1 | architecture | **Three planes:** Simulated Production, Observability & Incident, **Drill Control Plane** (deviation from the two-layer brief) | Spoiler protection, survivability, realism | 02 §1 | More RBAC / NetworkPolicy work | Proposed |
| D-004 | R1 | architecture | Namespaces `shop`, `traffic`, `observability`, `faultline-system`. The learner role `oncall` has no access to `traffic` / `faultline-system`. | Learner can't read the answers | 02 §3.2 | The maintainer must keep two kubeconfigs | Proposed |
| D-005 | R1 | realism | Faults arrive **only through realistic channels** (deploys, config, traffic mix, external data). No fault agent or flag visible in the shop. | Real incidents come from changes and inputs | 02 §2.3, 03 §4 | Requires real buggy image tags (more build work) | Proposed |
| D-006 | R1 | scope | MVP = **S1 bad release, S2 pool exhaustion, S3 poison message**. Traffic spike is S2's trigger, not its own scenario. | Covers release, DB and async layers in depth | 03 §4 | No infra-level faults (node, disk, network) in MVP | Proposed |
| D-007 | R1 | architecture | **Page only on SLO burn** (customer symptoms). Cause metrics are warnings at most. | Industry best practice. Fewer false pages. | 03 §1 | Learners must connect symptom → cause themselves (intended) | Proposed |
| D-008 | R1 | architecture | **Outcome-based verification**: sustained SLO window + root-cause checks + **re-test of the trigger** | Blind restarts must not pass. Any valid fix must pass. | 03 §2.3 | Longer drills (verification adds 5–10 min) | Proposed |
| D-009 | R1 | architecture | Learner actions are captured from the **Kubernetes audit log** (+ RabbitMQ management events), not shell history | Tool-agnostic, has identity, robust | 02 §2.3 | UI actions in Grafana aren't captured. Audit config needed in k3d (A-05). | Proposed |
| D-010 | R1 | architecture | **Append-only Incident Ledger**, SQLite on PVC, separate from the shop DB | Must survive prod failure. Tamper-evident record. | 02 §2.2 | SQLite = single writer (fine for one learner) | Proposed |
| D-011 | R1 | realism | **Learning signals, no numeric score, no leaderboard** in MVP. Signals can be annotated. | Blameless culture. Avoid gaming. | 01 §5, 03 §8 | Less "game-like" motivation | Proposed |
| D-012 | R1 | scope | Learner UX = **`faultline` CLI + Grafana**. Web console deferred. | Avoid a second (UI) project | 02 §2.3 | Less polished demo. Stakeholder chat lives in the terminal. | Proposed |
| D-013 | R1 | realism | Stakeholders are **scripted, role-named, `[SIM]`-labelled**. Real chat webhooks only opt-in, to the learner's own channel. | Pressure without deceiving or paging anyone | 01 §2, 03 §7 | Scripted messages can feel repetitive across runs | Proposed |
| D-014 | R1 | architecture | Optional cloud = **single EC2 + k3s**, SSM-only access, 4 h self-terminate, budget alarms, tag reaper. No EKS / NAT GW / LB. | Cost and safety. Same manifests as local. | 02 §6 | Not "real EKS" experience. Single-node cloud. | Proposed |
| D-015 | R1 | scope | **Reliability gate:** golden-path bot 10/10 pass + anti-path bot 10/10 fail before a scenario is "done" or a new one starts | Reliability over feature count. Strong evidence for interviews. | 01 §6.3, 03 §9, 04 §6 | Bots take real effort per scenario. CI time. | Proposed |
| D-016 | R1 | architecture | Queue = **RabbitMQ with quorum queues** | Native DLX + `delivery-limit` for S3. Good metrics. | 02 §2.1, 03 S3 | Heavier than Redis. One more stateful component. | Proposed |
| D-017 | R1 | architecture | Add an **`incident/`** folder (ledger, post-mortem, CLI) to the requested repo layout | Separates "the record" from "the answers" | 04 §1.1 | One more top-level folder | Proposed |
| D-018 | R1 | realism | **Unannounced page:** the fault starts at a random time 2–15 min after `arm` (seeded) | On-call never knows *when* | 01 §2.1 | Learner still knows *that* something is coming (Shift Mode later) | Proposed |
| D-019 | R1 | architecture | k6 lives in a hidden **`traffic`** namespace (deviation: the brief put it in prod) | Customers are outside your system. Hides the S2 trigger. | 02 §1.1 | Learner can't inspect traffic generators (intended) | Proposed |
| D-020 | R1 | architecture | Fault Injector is a **control-plane module** that acts on prod (deviation: the brief put it in prod) | Spoiler protection + realism | 02 §1.1 | — | Proposed |
| D-021 | R1 | architecture | Control plane = **one modular binary** (`faultline-controller`) | Scope discipline | 02 §2.3 | One crash takes down all control functions (mitigated by state reconcile) | Proposed |
| D-022 | R1 | realism | **Compressed SLO burn windows** for drills, with production-grade rules shown alongside as comments | 60-min drills need fast alerts | 03 §1.1 | Noisier than real rules. Must be explained honestly. | Proposed |
| D-023 | R1 | refinement | **Tiered outcomes:** *Mitigated* (required) vs *Hardened* (optional, durable fix) | Real incidents separate stopping the bleeding from preventing a repeat | 03 §2.3 | Slightly more complex verifier | Proposed |
| D-024 | R1 | scope | Trunk-based, PR into `main` even solo | CI history + PRs become portfolio evidence | 04 §6 | Slower than pushing directly | Proposed |
| D-025 | 2026-11-24 / R2 | constraint | **Sustained user-facing symptoms only** for pages: SLI-only, multi-window AND, `for ≥ 2m`, min-traffic guard, `SLIMissing` companion alerts, mandatory promtool cases (incl. "single spike does not page") | Mandatory requirement. A page must mean sustained customer pain. | 02 §4.3, 03 §1.2, 04 §6 | Slower detection (≥ 2–3 min). Extra `SLIMissing` rules to maintain. | **Locked** (R3, 2026-11-25) · refined by D-033 (`SLIMissing` → platform; `SLILowTraffic` + probe) |
| D-026 | R2 | constraint | **Alerting-pipeline pre-flight PF-1…PF-7** before every drill (incl. end-to-end synthetic probe) + continuous Watchdog heartbeat during the drill | Mandatory requirement. No drill with a broken pager. | 02 §4.5, 03 §2 | +2–3 min per drill start | **Locked** (R3, 2026-11-25) · refined by D-033 (PF-4 delivery budget; independent Watchdog observers) |
| D-027 | R2 | constraint | **`domain` label separates `shop` (simulated app) from `platform` (monitoring/Faultline) failures.** Platform alerts go to the controller only → drill PAUSED/INVALID, with a learner banner. | Mandatory requirement. The learner must never debug the monitoring by mistake. | 02 §2.2, §4.4, 03 §2.1 | A "monitoring is lying" scenario is excluded until explicitly superseded | **Locked** (R3, 2026-11-25) · refined by D-033 (`SLIMissing`, `TrafficGeneratorDegraded` are platform) |
| D-028 | R2 | constraint | **Incident state independent of the app:** control store on its own PVC + write-ahead intent log + host export of the ledger on every transition + hash-chained events | Mandatory requirement. Survives app failure, controller crash and cluster deletion. | 02 §7.1 | More write paths. Host mount required. | **Locked** (R3, 2026-11-25) · refined by D-034 (commit protocol; host export = audit, not restore) |
| D-029 | R2 | constraint | **Fault leases with 3-layer TTL expiry:** source-level TTL, controller reconcile, independent `fault-reaper` CronJob reading leases stored as K8s objects. Declarative, idempotent reverts. | Mandatory requirement. Faults expire even if the controller never comes back. | 02 §2.3, §7.2 | Leases stored twice (SQLite + K8s objects). Reaper is the one component outside the monolith (refines D-021). | **Locked** (R3, 2026-11-25) · refined by D-034 (lease state machine, learner-fix guard) |
| D-030 | R2 | constraint | **Idempotency & single incident per drill:** `incident_id = drill_id`, fingerprint dedup, unique event IDs, client request IDs, desired-state inject steps with idempotency keys, CAS on lease status | Mandatory requirement. No duplicate incidents, no double effects. | 02 §7.3, 03 §2.2 | — | **Locked** (R3, 2026-11-25) · refined by D-034 (dedup layers N/E/L) |
| D-031 | R2 | constraint | **6-Question Scenario Standard** (Trigger, Symptoms, Noise, Diagnosis, Mitigation, Recovery) required in every scenario doc and schema-enforced in `scenario.yaml`. **Recovery = R1 sustained SLO + R2 controlled traffic re-test + R3 original fault condition cleared.** R3 makes blind restarts fail deterministically. | Mandatory requirement | 03 §2.3, §3, §4, §10, 04 §6 | Each scenario needs a trigger-level R3 check (more verifier code) | **Locked** (R3, 2026-11-25) · refined by D-035 (precise S3 R2/R3) |
| D-032 | R2 | constraint | **Hints guide strategy only.** In-drill ladder max 3 levels (Orient / Narrow / Evidence type). No ready-made queries, no walkthrough during the drill. Enforced by answer-term lint, parameter-leak check and the symptom-equivalence review test. `faultline escalate` added as the safety valve. | Mandatory requirement | 03 §6, §3, 02 §2.3, 04 §6 | Juniors may stay stuck longer (mitigated by escalation). **Supersedes** the 03 v0.1 hint design (level 3 "ready-to-run query", level 4 "walkthrough"). | **Locked** (R3, 2026-11-25) · refined by D-035 (S3 L1) and D-038 (escalate from page+0) · scope clarified by D-041 (R4): applies to hints, not to AI Diagnostics |
| D-033 | 2026-11-25 / R3 | refinement | **Alerting semantics (A1–A4).** Page SLIs are measured at the **edge** (Traefik per-journey routers, custom buckets incl. 0.8 s) and, for SLO-3, in the **DB**. `SLIMissing` → `domain=platform`. `SLILowTraffic` (info) suppresses burn-rate pages while a synthetic probe (`ShopJourneyUnreachable`) checks reachability. Exact SLO-1/2/4 math, including the 4xx / 429 / 499 / 5xx classification and the low-count rule. `OrderConfirmationDelayed` uses D-025 semantics (**no exception**), with age > 5 min as a supporting condition and an age-only low-traffic branch. Exact Browse router and expression. The Watchdog is watched by 3 independent observers. PF-4 proves delivery to the learner's CLI within hop budgets. | Architecture Review: `SLIMissing` was in the wrong domain, latency math was undefined, the S3 page sat outside D-025, and nothing independent watched the Watchdog | 02 §2.1, §2.2, §4.3, §4.3.1, §4.4, §4.5, §4.6 · 03 §1, §1.2, §1.4 | `arm` requires a connected `faultline watch`. More config (probe router, blackbox-exporter, custom buckets). SLO-2 uses burn factor 4, not 14.4. Edge SLIs don't see in-cluster calls (accepted: customers don't either). | **Locked** (R3, 2026-11-25) |
| D-034 | R3 | refinement | **Control-plane precision (C1–C4).** SQLite commits first (gap-free `seq`, unique `event_id`, outbox export, reconciliation table). The host export preserves audit history and is **not** a restore path. Lease state machine `PENDING → APPLYING → ACTIVE → REVERTING → REVERTED` with `resourceVersion` CAS, TTL started at PENDING, idempotent guarded reverts that **never overwrite a learner fix**. Three dedup layers (notification / meaningful event / ledger write), all within `incident_id = drill_id`. Pinned rollback vs. the double-undo trap. `mitigation-reverted` = resulting revision + SLO impact. | Architecture Review: ordering, lease and dedup semantics were under-specified, and the v0.2 reaper could overwrite a valid fix-forward | 02 §7.1.1, §7.2, §7.3 · 03 S1, §8, §9 | A lease closed as `neutralized_by_learner` leaves a non-baseline (but valid) state until `make reset`. TTL hard maximum rises 75 → 90 min. **Supersedes** the 02 v0.2 edge case "reaper reverts to baseline after a fix-forward". | **Locked** (R3, 2026-11-25) |
| D-035 | R3 | scope / refinement | **Scenario consistency (S1, S2a, S2b, S3, H1).** S1 is **payments-only** (`inventory` deferred to post-MVP). S2 connection budget: 37 usable, `pool_size` 6–8, ≥ 6 free at every seed, api `maxSurge: 0`, CI check. `inject.at` counts from T_inject, no per-scenario start delay, the pre-flight timer starts at the last ACTIVE lease, CI lint `timeout ≥ budget` (S1 9 m, S2 15 m, S3 12 m). S3 exact R2 (zero late burst orders, age samples, depth back to the baseline p95) and R3 (P / U / H accounting, duplicate and non-order classes, body hash + metadata preservation). S3 L1 rewritten and passes the symptom-equivalence test against 3 alternatives. | Architecture Review: inconsistent S1 variants, a pool budget that overflowed at seed `pool_size` ≥ 11, a pre-flight timeout shorter than the alert's own windows, vague S3 proofs, a leaking L1 hint | 03 §2.2, §3, §4 (S1, S2, S3), §5, §9 · 04 §6 | Less S1 variety in MVP. Narrower `pool_size` range. The S2 page arrives ~12 min after the campaign starts. A manual "get + republish" of the poison message can fail R3-c. | **Locked** (R3, 2026-11-25) |
| D-036 | R3 | question-answer | **App language = Python / FastAPI / SQLAlchemy** (resolves Q-01) | Readable pool errors drive S2. Fastest to build. | 02 §2.1, §9 · 05 §7 (A-04) | Not Go (lower memory per pod, but less telling pool errors) | **Locked** (R3, 2026-11-25) |
| D-037 | R3 | question-answer | **Public repository with clear spoiler warnings** for the self-hosted MVP. No private scenario pack in MVP. (Resolves Q-06.) | A complete repo for reviewers. Self-hosted learners only spoil their own drill. | 04 §5, §6 · 03 §11 | **Explicit trade-off:** anyone can read the answers. Warnings, seeded parameters and work-requiring recovery proofs reduce the damage but do not prevent it. | **Locked** (R3, 2026-11-25) |
| D-038 | R3 | question-answer | **`faultline escalate` available from page+0**, from `PAGED` (counts as an implicit ack) and `ACKED`. It is framed as positive engineering behavior and unlocks the senior-handover context. R1–R3 are still required. (Resolves Q-12.) | Escalating is a real on-call skill. Gating it teaches people not to ask for help. | 03 §2.1, §6.4, §11 · 02 §2.3 | A learner can read the handover immediately (accepted, and visible in the ledger as minutes-to-escalate) | **Locked** (R3, 2026-11-25) |
| D-039 | R3 | refinement | **Status promotion + header convention.** D-025 … D-038 are Locked. All docs use one header block (Status · Version · Round · Date / Related / Decisions referenced / Round N changes). Doc statuses are Draft / Review / Locked / Living. Decision statuses are unchanged. | Sign-off needs one vocabulary | 04 §4, §6 (`docs.yml` header check) · 05 §1.1 · headers of 02–05 | 01 keeps its v0.1 header until 01 next changes | **Locked** (R3, 2026-11-25) |
| D-040 | 2026-11-25 / R4 | architecture | **AI Diagnostics component (K8sGPT).** An optional `diagnostics` module in `faultline-controller` drives an in-cluster **K8sGPT `serve`** Deployment (pinned **v0.4.41**) in `faultline-system`. It uses K8sGPT's own analyzers and `Result` output, and never reimplements them. The ServiceAccount is **read-only on `shop` only, with no access to Secrets**. The LLM explanation is optional: `explain.backend = none` (default) · `ollama` (in-cluster, no egress) · a remote provider (opt-in, `--anonymize` forced). Findings are written to the ledger with a **provenance class** (`fact` · `analyzer` · `ai-explanation`), correlated to the active incident (`incident_id = drill_id`), and deduplicated. The module **never mutates** anything. If it is disabled or unhealthy, drills run unchanged. | User feature request (R4): K8sGPT as a diagnostic assistant, not an autonomous engineer | 02 **§2.4** (new), §2.3, §3.2, §3.3, §5.1, §8, §9 · 03 §4.4 (new), §9 · 04 §1, §2, §6 · `guides/ai-diagnostics.md` | +1 Deployment (+~0.1 GB). With Ollama, +3–5 GB RAM (A-11, R-07). One more moving part in the reliability gate. LLM text is non-deterministic, so no test and no bot may depend on it. | **Accepted** (R4, user request) |
| D-041 | R4 | scope / refinement | **AI Diagnostics are visible to the learner during the drill**, as a separate, labelled channel that is **not a hint**. D-032 (hints = strategy only, answer-term lint) keeps applying to the `hint-engine` unchanged. It does **not** apply to K8sGPT output, which may name components, causes or fixes. Display rules: never "root cause", always "possible cause (unverified)". Analyzer findings and AI text are visually separate. The engineer marks each finding `verified` / `rejected` / `investigating`. No automatic action of any kind. | User choice (R4): "always visible in the drill" | 02 §2.4 · 03 §6.5 (new), §4.4 · 01 §6.2 | **Conflicts with Locked D-032 (§1 step 7).** Flagged and explicitly confirmed by the user in R4. Resolved as a **scope clarification**, not a supersede: D-032 still governs hints. **Accepted trade-off:** for faults that analyzers detect (crash, image, config errors), the drill gets easier. For the 3 MVP scenarios, the expectation is that analyzers see little or nothing (03 §4.4), which becomes a learning point. | **Accepted** (R4, user confirmed the D-032 conflict) |
| D-042 | R4 | refinement | **Learner surface for diagnostics = Grafana + CLI** (refines D-012). A provisioned **AI Diagnostics** dashboard (linked from the Impact Board) shows status, findings and details. Grafana is read-only, so the engineer's actions go through the CLI: `faultline diag` (list), `diag show <id>`, `diag verify\|reject\|investigating <id> ["note"]`, `diag rerun` (rate-limited). No web console. | Fits D-012. A web console is an MVP non-goal (01 §6.2). | 02 §2.3, §2.4 · 04 §1 (dashboard) · `guides/ai-diagnostics.md` | Splits reading (Grafana) from acting (CLI). Grafana panels join Prometheus and Loki data, so the exact panel layout must be validated in implementation (A-10). | **Accepted** (R4, user choice) |
| D-043 | R4 | scope | **Scenarios A/B/C (CrashLoopBackOff, ImagePullBackOff, missing config / Secret reference) are a *calibration suite*, not drills.** They run in a separate namespace `diag-calibration`, never page, never count as scenarios, and exist to **measure** what the installed K8sGPT version detects. Results are recorded from real runs. Nothing is fabricated. | Keeps D-015 / 01 §6.2 "exactly 3 deep scenarios" intact. Shallow faults that an analyzer names directly don't meet the 6-Question Standard (D-031). | 03 §4.4 · 04 §1, §6 | Calibration faults don't train on-call skills. They train *tool literacy* ("what can this tool see?"). | Proposed |
| D-044 | 2026-11-30 / R5 | constraint | **Windows + Docker Desktop host support is built into P0, not left to the learner:** kubelet runs with `fail-cgroupv1=false` (Kubernetes 1.35 rejects cgroup v1 hosts by default); the k3d API is pinned to `127.0.0.1:6550`; on Windows the Makefile runs Git Bash explicitly; scripts set `MSYS_NO_PATHCONV=1`. | All four broke `make up` on the builder's Windows host during P0. A-02 says Windows is a supported host. | `infra/k3d/cluster.yaml`, `Makefile`, `scripts/lib.sh`, `infra/README.md` failure modes | Relies on a kubelet flag that upstream may remove with cgroup v1 support; then Docker Desktop must be on cgroup v2. Windows learners need Git for Windows. | Proposed |
| D-045 | 2026-11-30 / R5 | refinement | **The API audit log stays inside the k3d server node** (`/var/lib/rancher/k3s/server/logs/audit.log`), not host-mounted. The future audit-tailer reads it in-cluster (hostPath on the server node). The policy file is injected with k3d `files:`. | A host mount from a Windows path with spaces is fragile; k3d `files:` + in-node log worked first time. The ledger already has its own host export (02 §7.1). | 02 §4.1 (learner-actions row) to be updated when the audit-tailer is built (P2) | audit-tailer must be scheduled on the server node | Proposed |
| D-046 | 2026-12-01 / R5 | constraint | **Local pull-through image caches** (`scripts/cache.sh`): four `registry:3.0.0` containers in proxy mode (docker.io, quay.io, ghcr.io, registry.k8s.io) on a pre-created Docker network `faultline-net` that `make down` does not delete. k3s `registries.yaml` mirrors every pull through them, with fallback to upstream. | `make down` deletes the nodes and their images, so each `make up` re-downloaded ~1 GB (8+ min for Grafana). `k3d image import` was tried first and rejected: it packed a 1.6 GB tarball at a few MB/s and was slower than the internet. | `infra/k3d/cluster.yaml`, `scripts/cache.sh`, `make cache-clean`, `infra/README.md` | 4 extra small containers and disk space for cached images; cache entries expire after 30 days (`REGISTRY_PROXY_TTL=720h`) | Proposed |
| D-047 | 2026-12-02 / R6 | refinement | **P1 steady state runs `api:1.7.2`, the clean baseline.** Scenario versions (`1.7.3`, `1.8.0`) are built with their scenarios. 03 S2's `baseline_versions: api 1.7.3` still holds *for an S2 drill*: the drill runner deploys it before arming. | The 24 h steady-state run (P1 exit) must not depend on a dormant bug. | `app/api/VERSIONS.md`, `scripts/lib.sh` | S2 must deploy 1.7.3 during pre-flight, which costs a rollout | Proposed |
| D-048 | 2026-12-02 / R6 | refinement | **Edge SLI rules select routers by regex, not by literal name.** Traefik names CRD routers `<namespace>-<ingressroute>-<hash>@kubernetescrd`, so 03 §1.4's `router="shop-checkout@kubernetescrd"` will be written as `router=~"shop-shop-checkout-.*@kubernetescrd"`. To be verified against real Traefik metrics and applied to 03 §1.4 in P1d. | The literal names in 03 §1.4 do not exist in Traefik 3 | 03 §1.4 (P1d), `monitoring/prometheus/rules/` (P1d) | Regex selectors must be linted so two journeys never match the same router | **Verified** (R9: real metrics show `shop-shop-checkout-87d00cb8f64ced6617af@kubernetescrd`, …; applied to 03 §1.4) |
| D-049 | 2026-12-02 / R6 | refinement | **One IngressRoute object per journey** (`shop-checkout`, `shop-browse`, `shop-other`), not one IngressRoute with three routes. | Routes inside one IngressRoute share a name prefix and differ only by hash, so SLI rules could not tell checkout from browse. | `infra/k8s/base/shop/ingress.yaml` | Three objects instead of one | Proposed |
| D-050 | 2026-12-02 / R6 | constraint | **Shop images are immutable, versioned releases in the local k3d registry.** Built from `app/`, pushed to `localhost:5001`, deployed as `faultline-registry:5000/faultline/<name>:<tag>`. An existing tag is never rebuilt (unless `FORCE_BUILD=1`). Versions live in `scripts/lib.sh`, and `make shop` fails if the manifests disagree. Schema + seed load through Postgres `docker-entrypoint-initdb.d` from a ConfigMap (no migration tool in MVP). | A tag must mean one behaviour: S1 rollback and `rollout history` are evidence only if `1.7.2` is always the same image. | `scripts/shop.sh`, `infra/k8s/base/shop/`, `app/README.md` | Image refs carry the registry host, so 03 S1's `set image … api=api:1.7.2` is written with the full ref when S1 is built (P2). Schema changes need a DB volume reset. | Proposed |
| D-051 | 2026-12-02 / R7 | constraint | **The `order.confirm` quorum queue is declared with `x-delivery-limit: -1` (unlimited).** RabbitMQ 4.x gives quorum queues a **default delivery limit of 20**, which would silently drop or dead-letter a poison message and defuse S3. 03 S3 requires "no delivery-limit, no dead-letter exchange" at baseline. Both the api and the worker declare the same topology (exchange `orders`, direct; queue `order.confirm`), and a unit test checks they agree. | Measured: the management API reports `delivery_limit: unlimited` only with the explicit `-1` | `app/api/.../events.py`, `app/worker/worker.py` | A learner's fix (policy with `delivery-limit` + DLX) must override a queue argument: verify policy-vs-argument precedence when S3 is built | Proposed |
| D-052 | 2026-12-02 / R7 | refinement | **Worker baseline `1.4.0` carries S3's dormant flaw from day one:** `prefetch=1`, and any processing error is `nack(requeue=true)`. Confirmation is idempotent (`UPDATE … WHERE confirmed_at IS NULL`); duplicates are acked without a second email. The api publishes **after** marking the order paid, with publisher confirms; if publishing fails the order stays paid-but-unconfirmed, which SLO-3 measures from the DB. No outbox in MVP. | 03 S3 says the flaw exists before the drill; 03 S2 lists `worker: 1.4.0` as baseline | `app/worker/`, `app/README.md` | A broker outage loses confirmations for orders paid meanwhile (realistic; visible in SLO-3) | Proposed |
| D-053 | 2026-12-02 / R7 | refinement | **Pre-release exception to D-050:** in R7, before P1b was released, `api:1.7.2` was rebuilt to add the RabbitMQ publisher, and all four shop images once more to remove scenario hints from comments (D-054). That exposed the cost of mutable tags: **nodes kept running the old image under the same tag** (`IfNotPresent`). `FORCE_BUILD=1 make shop` now scales the affected Deployment to 0, evicts the tag from every node (`crictl rmi`), and redeploys. From now on a behaviour change gets a new tag. | Verified by digest: pods ran `86cd…` while the registry held `1174…`; after the fix both are `1174…` | `scripts/shop.sh` | Forced rebuilds cause a short outage of that component (dev-only) | Proposed |
| D-054 | 2026-12-02 / R7 | constraint | **Code and comments baked into shop images carry no scenario hints.** No "flaw", scenario IDs or links to 03 inside `app/*/` source; the *why* of a version's behaviour lives only in the spoiler-bannered `app/api/VERSIONS.md`. Learner-facing READMEs (`app/`, `infra/`) describe behaviour without naming the trap. | Spoiler path found in R7: `kubectl exec … cat worker.py` during a drill would have shown "the dormant flaw S3 exposes". Reading code during an incident is legitimate; a comment that names the bug is not. | `app/`, `infra/README.md`, `app/api/VERSIONS.md`; a CI lint for scenario IDs in `app/` is added with `ci.yml` (P4) | Comments are less explanatory for maintainers, who must read VERSIONS.md | Proposed |
| D-055 | 2026-12-02 / R8 | refinement | **Baseline traffic is sized for the SLO traffic guards and follows the wall clock.** Two k6 scenarios (buyers, browsers) on a compressed day/night curve (60 min, midnight = 40 % of noon). Noon: 1.6 buyer sessions/s (≈ 1.6 checkouts/s), ~15 requests/s in total; checkout ≈ 11 % of requests. Midnight: ≈ 190 checkouts per 5 min (guard 150) and ≈ 1,350 browse requests per 5 min (guard 600). The curve is computed from the wall clock, and k6 runs 2 simulated days per process, then exits and is restarted by Kubernetes (`Recreate`, 1 replica). Caps live in `load-tests/limits.json` (120 VUs, 60 req/s via k6's global `rps`, 24 h) and every profile goes through `withLimits()`, which throws at init. | The night dip must not silently disable burn-rate pages (03 §1.4, §5). A restart must not jump the curve. Short runs keep k6's in-memory metrics bounded. S1 expects checkout to be 10–15 % of traffic (03 S1). | `load-tests/`, `infra/k8s/base/traffic/k6.yaml` | A restart leaves a ~10 s gap every 2 h (≈ 6 fewer checkouts in a 5 min window, still above the guard). Rates are estimates until measured through Traefik (P1c verification) | Proposed |
| D-056 | 2026-12-02 / R8 | refinement | **k6 pushes its own metrics to Prometheus with remote write** (`--out experimental-prometheus-rw` → `prometheus-operated.observability:9090/api/v1/write`). Prometheus gets `enableRemoteWriteReceiver: true`. The `traffic` NetworkPolicy therefore allows exactly three destinations: kube-dns (53), the Traefik pods (8000) and the Prometheus pods (9090). Custom series include `k6_faultline_expected_sessions_per_second`, the input for `TrafficGeneratorDegraded` (02 §4.3.1). Metric labels exclude `url` (one series per product otherwise). | k6 has no scrape endpoint. `TrafficGeneratorDegraded` needs k6's sent rate vs the profile's expected rate. | 02 §3.3, `infra/helm-values/kube-prometheus-stack.yaml`, `infra/k8s/base/traffic/` | The output is **deprecated in k6 2.x and planned for removal in k6 v3** (seen in k6 2.4.0 logs); the image is pinned to `2.4.0`, so move to the OpenTelemetry output before upgrading to v3. The remote-write endpoint accepts writes from ns `traffic` (metrics only, not shop traffic) | Proposed |
| D-057 | 2026-12-02 / R9 | constraint | **Alert rules are plain Prometheus rule files, tested by promtool, deployed as-is.** `monitoring/prometheus/rules/*.yaml` is the one source: `make test` runs `promtool check rules` and `promtool test rules` on it (17 cases incl. the 6 mandatory ones of 02 §4.3), and `make monitoring` wraps each file into a `PrometheusRule` without copying. promtool comes from the image the cluster runs (`prometheus:v3.16.0-distroless`) when it is not installed. Page annotations carry no live numbers (promtool compares annotations exactly); the numbers live on the dashboards. | One rule text for tests and production; tests that fail when a window or guard is removed (mutation-checked: dropping the 30 m clause fails tests A and B) | `monitoring/`, `scripts/monitoring.sh`, `scripts/test.sh` | `make test` needs Docker or a local promtool for this part | Proposed |
| D-058 | 2026-12-02 / R9 | refinement | **SLI denominators have no `or vector(0)` fallback; numerators do.** If the edge or DB metrics are absent, the valid count is absent (not 0), so `SLILowTraffic` and `ShopJourneyUnreachable` (shop) stay silent and only `SLIMissing` (platform) fires. A numerator with no bad response yet is 0, so ratios read 0 % instead of a gap. | Implements 02 §4.3.1 "data absent = platform, data thin = probe decides". The first draft paged the learner on missing data (caught by promtool test D) | `monitoring/prometheus/rules/recording-sli.yaml` | Right after a Traefik restart a router has no series until its first request (seconds at baseline traffic) | Proposed |
| D-059 | 2026-12-02 / R9 | refinement | **Alertmanager routes by domain now; receivers stay empty until P2.** `Watchdog` → `watchdog`, `domain=shop,severity=page` → `learner-pager`, other `domain=shop` → `learner-dashboard`, `domain=platform` and every alert without a domain (the chart's default Kubernetes rules) → `platform`. Inhibit `SLIMissing{sli=order-confirmation}` while `PostgresDown`. | 02 §4.4; the 24 h run (P1e) can then show what each alert *would* have done | `infra/helm-values/kube-prometheus-stack.yaml` | Default chart alerts are never learner-visible as incidents, even when they are about the shop (e.g. `KubeJobFailed` in ns shop) | Proposed |
| D-060 | 2026-12-02 / R9 | scope | **Loki + Alloy move from P1d to the start of P2.** P1's exit criterion is SLO alerts + dashboards + a 24 h green run; logs are needed by drills (PF-6, learner log search). Until then, logs are read with `kubectl logs` (JSON, `request_id`). | Measured R9 with traffic: the 3 k3d nodes use ~4.3 GB of the 7.6 GB Docker VM (observability 1.35 GB, shop 0.6 GB); Loki + Alloy would add ~0.4–0.5 GB and ~250 MB of downloads on a slow connection, on a laptop that is also used for other work | 02 §2.2, `monitoring/README.md` | P1 dashboards have no log panels | Proposed |
| D-061 | 2026-12-02 / R9 | refinement | **The finance report is long enough to be seen: ~45 s of one CPU core every 15 min** (80,000 re-scans of ≤ 2,000 order lines; 60,000 took 33 s), `statement_timeout` 120 s, and the Job waits up to 60 s for the database before it runs. `PostgresSlowQueries` = active transaction > 10 s, held 1 min by `max_over_time`. | 03 §5 lists the report as a warning-level red herring, but at ~0.7 s no 30 s scrape ever saw it. Right after a cluster start the Job failed on DNS (`could not translate host name "postgres"`) → `KubeJobFailed` noise | `app/report-cron/finance-report.sql`, `infra/k8s/base/shop/report-cron.yaml`, `warnings-shop.yaml` | ~5 % of one core on average; must not move SLO-2 (checked in P1e) | Proposed |
| D-062 | 2026-12-23 / R10 | addition | **CI = GitHub Actions running `make test`** (`.github/workflows/ci.yml`) on push to `main`, on every PR and on demand: api + worker pytest, k6 unit checks and profile guard, promtool rule check + tests, dashboard JSON check. Python 3.13 (same as the images), read-only token, newer push cancels the older run. | One command for local and CI, so they cannot drift; the learner's laptop does not need to run the cluster to know a change is green | `.github/workflows/ci.yml`, `README.md` | ~2–4 min per run on GitHub's runners, nothing on the laptop | **Locked** (verified 2026-12-23: first run on PR #4 green in 43 s, all four checks ran, none skipped) · actions bumped to `checkout@v5` / `setup-python@v6` (Node 20 deprecation) |
| D-063 | 2026-12-23 / R10 | addition | **`make lint` = ruff + shellcheck + yamllint, a second parallel CI job.** Versions pinned in `requirements-lint.txt` (shellcheck via `shellcheck-py`, so it also runs on Windows without Docker). `ruff.toml`: E, W, F, I, B, UP, no line limit. `.yamllint.yaml`: syntax, duplicate keys, indentation and tabs only; pure style rules off. **Code inside released shop images is exempt from I and UP only** until its next tag (D-050: a tag is never rebuilt), real-bug rules still apply. | First run found one real bug (`cluster_exists`: `k3d … \| grep -q` under `pipefail` can SIGPIPE k3d and report a running cluster as missing, SC2337) and one dead variable in `build_dashboards.py`; the rest was style. Default yamllint gave 634 style-only warnings on working files | `ruff.toml`, `.yamllint.yaml`, `requirements-lint.txt`, `scripts/lint.sh`, `scripts/lib.sh`, `Makefile`, `ci.yml` | ~30 s per CI run; nothing on the laptop unless `make lint` | **Locked** (verified 2026-12-24: run on PR #4 green, lint 10 s and tests 32 s in parallel; all three linters ran; Node 20 warning gone) |

---

## 4. Rounds

### Round 1 — 2026-11-23 — Master Documentation Package created

**Input:** Initial brief: create docs 01–05 with real-PROD feel, real alerts, visible impact and transparent tracking. Local-first. Optional AWS with guardrails. 3 deep MVP scenarios. Repo blueprint. This protocol.

**Changes:** Created all five docs (v0.1). Decisions D-001 … D-024 proposed.

**Deviations from the brief (need your confirmation):**
1. A third plane, the Drill Control Plane (D-003)
2. k6 in a hidden `traffic` namespace instead of inside prod (D-019)
3. The Fault Injector in the control plane, not prod (D-020)
4. An added `incident/` folder (D-017)
5. Docker Compose not supported in MVP, k3d only (D-002)

### Round 2 — 2026-11-24 — Mandatory integrity & scenario requirements

**Input (4 mandatory requirements):**
1. Alerting Integrity: sustained user-facing symptoms, alerting-pipeline pre-flight, separation of app vs monitoring failures
2. Control-Plane Resilience: independent incident state, fault TTLs that expire across controller restarts, idempotent mitigations without duplicate incidents
3. 6-Question Scenario Standard: Trigger, Symptoms, Noise, Diagnosis, Mitigation, Recovery (sustained SLO + controlled re-test + fault cleared, never passing a blind restart)
4. Hints guide investigation strategy only, never a disguised answer key

**Classification:** all four are `constraint` → recorded as **Accepted** (user mandate), not Proposed.

**Changes:** D-025 … D-032 added. 02, 03 and 04 updated (see §5). 01 unchanged.

**Notable consequences:**
- **D-032 supersedes** the v0.1 hint design (ready-made queries + in-drill walkthrough).
- **D-029 refines D-021:** the control plane stays a modular monolith, except the `fault-reaper`, which must be independent by design.
- New edge cases surfaced and handled: empty SLI = silence (→ `SLIMissing`), `rollout undo` is not idempotent (→ signal `mitigation-reverted`), the reaper reverting after a learner fixed forward (harmless, logged).

**Housekeeping note:** The project lives in its own folder, `Desktop/DevOps Practicum/faultline/`, separate from GEMIT. It was already there in R1; confirmed with the user.

### Round 3 — 2026-11-25 — Architecture Review resolutions (15 items)

**Input:** Architecture Review of 02–05. Direction conditionally approved, with 15 concrete issues to close before implementation (A1–A4 alerting, C1–C4 control plane, S1 / S2a / S2b / S3 / H1 scenarios, D1–D2 decisions).

**Classification:** A1–A4, C1–C4 → `refinement` of Locked-to-be constraints. S1 → `scope`. S2a, S2b, S3, H1 → `refinement`. D1 → `question-answer`. D2 → `refinement` (process). All are user mandates and therefore recorded as **Locked**.

**Conflicts checked (§1 step 7):** the items change **Accepted** decisions D-025 … D-032, and these changes are user-mandated. They are recorded as refinements of those decisions, not silent edits. One explicit supersede: the 02 v0.2 edge case where the reaper reverted to baseline after a learner fix-forward (now forbidden by D-034).

**Traceability (review item → where it is closed):**

| ID | Item | Closed in | Decision |
|---|---|---|---|
| A1 | `SLIMissing` vs `SLILowTraffic` | 02 §2.1 (SLI sources), §2.2 (blackbox), §4.3 (rows + tests 3–6), **§4.3.1**, §4.4 · 03 §1.2, §5 | D-033 |
| A2 | S3 page semantics + Browse SLO-4 | 03 **§1.4** (SLO-3 block, SLO-1/SLO-4 expressions, parameter table), §1.2 · 02 §2.1 (routers, DB custom queries) | D-033 |
| A3 | Latency SLI math | 03 **§1.4** (response classification, SLO-2 computation, low-count rule) · 02 §2.1 (custom buckets) | D-033 |
| A4 | Watchdog independence + E2E pre-flight | 02 §4.5 (PF-3, PF-4a/b/c, timing budget), **§4.6** | D-033 |
| C1 | SQLite WAL → host export ordering | 02 §7.1, **§7.1.1** | D-034 |
| C2 | Lease states, CAS, TTL, learner-fix guard | 02 **§7.2** (state machine + rules + edge case) · 03 §9 (guard test) | D-034 |
| C3 | Notification vs. event vs. ledger dedup | 02 **§7.3** (table + "Three dedup layers") | D-034 |
| C4 | Double `rollout undo` trap | 02 **§7.3** ("Rollback precision") · 03 S1 Mitigation, §8 `mitigation-reverted`, §9 double-undo test | D-034 |
| S1 | S1 payments-only | 03 **S1** (Trigger, Mitigation, Controlled randomness, answer_terms, Post-MVP backlog) | D-035 |
| S2a | Pool-size budget | 03 **S2** (Trigger "Connection budget", Connection-budget check), §3 YAML, §9 · 02 §2.1 (postgres) · 04 §6 | D-035 |
| S2b | Campaign timing vs. pre-flight timeout | 03 §2.1, **§2.2 stage 3**, §3 YAML (`at`, `preflight.budget`) + schema rules, S2 Timing, S1/S3 Pre-flight timing · 02 §7.2 (TTL) | D-035 |
| S3 | S3 R2 / R3 / DLQ metadata | 03 **S3** (Recovery row, R2 table, R3 table) | D-035 |
| H1 | S3 L1 symptom-equivalence | 03 **S3** (Hints L1, "Hint L1 symptom-equivalence review"), §6.3 | D-035 |
| D1 | Q-01, Q-06, Q-12 locked | 02 §2.1, §2.3, §9 · 03 §2.1, **§6.4**, §11 · 04 **§5** · 05 §6, §7 | D-036, D-037, D-038 |
| D2 | D-025 … D-032 (+ R3) → Locked; header alignment | 05 §1.1, **§3**, header · 04 **§4**, header · 02 / 03 headers | D-039 |

**Notable consequences:**
- **Page SLIs moved out of the pods.** This is what makes `SLIMissing` safely a platform alert: if api pods crash, the edge still reports 5xx.
- **The S2 pre-flight timeout went from 6 m to 15 m.** The 30 m long window needs ~6 min of sustained badness before it can fire, so 6 m could never have worked (it would have produced a false "scenario bug").
- **The original pool range (8–12) overflowed** at `pool_size` ≥ 11 once the 3 reserved superuser slots are counted (3 × 11 + 7 = 40 > 37 usable), and at 12 even without them (43 > 40). Baseline drills could have broken on their own.
- **Still open for your confirmation:** D-001 … D-024 remain Proposed (§1.1).

### Round 4 — 2026-11-25 — AI Diagnostics (K8sGPT integration)

**Input:** Feature spec "K8sGPT – AI-Powered Kubernetes Incident Diagnosis in Faultline": use K8sGPT's analyzers as an optional diagnostic layer, correlate findings with the active incident, separate facts / analyzer findings / AI text / suggestions, show an "AI Diagnostics" investigation view, let the engineer verify or reject findings, never auto-remediate, add scenarios A/B/C (CrashLoopBackOff, ImagePullBackOff, config failure), tests and docs. Rules: inspect first, local-first, no paid APIs by default, pin versions, don't fabricate K8sGPT output, don't claim success without testing.

**Inspection findings (before any change):**
1. **The repo has no code yet.** It holds docs 01–05 only (pre-P0). There is no running alert pipeline, ledger or UI to integrate with, so this round is **design only**. Nothing has been run, and no K8sGPT output is claimed.
2. The spec conflicts with four existing decisions: web console (non-goal, D-012) · in-drill AI hints (non-goal, 01 §6.2) · "exactly 3 scenarios" (D-015) · **Locked D-032** (hints never reveal answers).
3. All three MVP scenarios keep pods **Running / Ready with 0 restarts** (03 S1 (f), S2, S3 Diagnosis (4)). K8sGPT's analyzers work from resource status and events, so they are expected to see little or nothing of S1–S3. This is a hypothesis to measure, not a result.

**User decisions (R4, asked explicitly):** design docs only for now · findings **always visible during the drill** (D-032 conflict confirmed) · learner surface = **Grafana panel** (+ CLI for actions).

**Classification:** D-040 `architecture` · D-041 `scope / refinement` (conflict with Locked D-032 flagged per §1 step 7 and confirmed) · D-042 `refinement` of D-012 · D-043 `scope` (Proposed: A/B/C as calibration suite, not drills).

**Spec item → where it is designed:**

| Spec § | Item | Designed in | Decision |
|---|---|---|---|
| 1 | Inspect architecture first | This entry (inspection findings) | — |
| 2 | Use K8sGPT analyzers, don't reimplement | 02 §2.4.1 | D-040 |
| 3 | Separate, optional, configurable, local-first, no secrets exposed, isolated | 02 §2.4.1, §2.4.6, §2.4.7, §3.2, §3.3 | D-040 |
| 4 | Incident correlation, provenance separation, "possible ≠ confirmed" | 02 §2.4.3, §2.4.4 | D-040, D-041 |
| 5 | Investigation view, verify / reject, re-run | 02 §2.4.5 · `guides/ai-diagnostics.md` | D-042 |
| 6 | Assistant, not autonomous engineer; no auto-fix | 02 §2.4 (rules), §3.2 (read-only RBAC) · 03 §6.5 | D-040, D-041 |
| 7 | Scenarios A/B/C + expected findings per scenario, honestly | 03 §4.4 | D-043 |
| 8 | Tests (connectivity, parsing, unavailable, correlation, dedup, empty, UI states, scenarios) | 03 §9 · 04 §6 | D-040 |
| 9 | Documentation (what, flow, install, config, local dev, limits, security, disable) | 02 §2.4 · `guides/ai-diagnostics.md` | — |
| 10 | Pin versions, verify actual behavior, local-first | 02 §2.4.6, §9 (A-09 … A-12) | D-040 |

**Notable consequences:**
- **The most valuable output may be a negative result:** "K8sGPT reported nothing while customers were failing" (S1–S3). That is the same lesson as the "silent degradation" discussion: analyzers report broken *resources*, while customers feel broken *journeys*.
- **Implementation order:** diagnostics are built after P2 (they need the shop, the ledger and Grafana) and must be covered by the P4 reliability gate (golden path passes with diagnostics on and off).

---

### Round 5 — 2026-11-30 — P0 Foundations built

**Input:** "Start P0." Build `make up` → k3d cluster + Grafana reachable, push to GitHub, keep README and docs in sync on every change (new project skill `faultline-docs-sync`).

**Built:** `Makefile` (`up`, `down`, `status`, `grafana-password`, `audit-tail`), `scripts/` (`lib.sh`, `up.sh`, `down.sh`, `status.sh`), `infra/k3d/cluster.yaml` (1 server + 2 agents, k3s `v1.35.5-k3s1`, registry `localhost:5001`, ingress `localhost:8080`), `infra/k3d/audit-policy.yaml`, `infra/k8s/base/` (four namespaces), `infra/helm-values/kube-prometheus-stack.yaml` (chart `94.3.0`, trimmed for k3s), `infra/README.md`.

**Problems hit and fixed during the run (builder's Windows 11 + Docker Desktop host):**
1. Agents never registered: kubelet refused the cgroup v1 host → D-044.
2. kubeconfig pointed at `host.docker.internal`, connection refused → D-044.
3. Grafana `OOMKilled` at a 256Mi limit on first start → limit raised to 512Mi.
4. First install exceeded the Deployment progress deadline while images downloaded slowly; re-running `make up` completed it (idempotent).
6. Every clean `make up` re-downloaded all images, because `make down` deletes them with the nodes. A preload with `k3d image import` was tried and was slower than the internet → pull-through caches, D-046.
5. Windows `curl` could not write to `/dev/null` with path conversion off → shell redirect instead.

**Verified (commands run, results observed):** `make up` exit 0; `make status` exit 0 (3 nodes Ready, 4 namespaces, all observability pods Ready, Grafana `/api/health` OK, audit log non-empty); Grafana login with the generated password returns the Prometheus and Alertmanager data sources and 25 dashboards; `kubectl get pods -n shop` appears in the audit log with verb, resource and user.

**Timings (builder's laptop):** first `make up` with empty caches 20–41 min (one run hit the Helm timeout, so `up.sh` now retries up to 3 times; the retry path itself has not been exercised yet). `make up` from scratch with warm caches: **222 s**, exit 0, `make status` exit 0. `make up` on a running cluster: 51 s.

**Assumptions:** A-05 validated (with D-045). A-06 **not yet tested**: needs the k6 workload, moved to P1.

**Observed noise for P1:** on an idle cluster `Watchdog` fires (intended heartbeat) and `NodeClockNotSynchronising` goes pending on 2 nodes (node-exporter inside Docker). It must not page before P1 can exit.

---

### Round 6 — 2026-12-02 — P1a: the shop is deployed

**Input:** "Start P1." P1 split into P1a shop · P1b queue + worker + report-cron · P1c k6 traffic · P1d SLO rules, dashboards, Loki, probes · P1e 24 h green run (exit criterion).

**Built:** `app/api` (FastAPI, SQLAlchemy Core, psycopg 3; routes, JSON logs with `request_id`, RED + pool + payment + `sim_*` metrics, payment retry once, idempotency key, no DB connection held during payment), `app/payments-sim`, `app/db/schema.sql` (5 tables, seed), 11 unit tests (`make test`), `infra/k8s/base/shop/` (Postgres StatefulSet, payments-sim, api, ServiceMonitors, 3 IngressRoutes), `scripts/shop.sh` (`make shop`, also run by `make up`), shop checks in `make status`, `app/README.md`, `app/api/VERSIONS.md`.

**Problems hit and fixed:** (1) the registry "image already exists" check always failed because Windows curl cannot open `/dev/null` (same root cause as R5 item 5): shell redirect instead. (2) `make`/`k3d` were not on PATH in the session's shell (installed by winget); a new terminal picks them up.

**Verified (commands run, results observed):** `make test` 11 passed. `make shop` first run built and pushed both images and deployed; all 5 shop pods Ready, api spread over 3 nodes. Through the edge: `GET /products` 200, cart 201, expired coupon 409, checkout with coupon 201 (discount applied), 40 more checkouts all 201; 41 orders `paid` in Postgres; 5 connections in `pg_stat_activity`. Prometheus: `up` = 1 for 3 api pods and payments-sim, `app_version_info` 3 × `1.7.2`. Second `make shop`: images skipped, 7 s, exit 0. `make status` exit 0.

**Not yet verified:** Traefik router names in real metrics (D-048, P1d); resource budget under traffic (A-02, P1c).

---

### Round 7 — 2026-12-02 — P1b: queue, worker, email-sim, report-cron

**Input:** "Continue to P1b."

**Built:** RabbitMQ `4.1.4-management-alpine` StatefulSet (quorum queue `order.confirm`, per-object Prometheus metrics, management UI at `rabbitmq.localhost:8080`), `app/worker` (`1.4.0`, D-052) with 8 unit tests, `app/email-sim` (`1.0.0`), the api's RabbitMQ publisher (D-051), `report-cron` CronJob (`app/report-cron/finance-report.sql`, every 15 min), Secret `rabbitmq-auth`, `make test` now runs api + worker tests.

**Problems hit and fixed:** (1) rebuilding `api:1.7.2` under the same tag left nodes on the old image → D-053. (2) RabbitMQ 4's default quorum delivery limit (20) would have defused S3 → D-051. (3) Spoilers: the first P1b drafts named the S3 mechanism in `app/README.md`, `infra/README.md` and in code comments baked into the images → moved to `VERSIONS.md`, comments neutralised, images rebuilt before release → D-054. (4) The api image also contained `.pyc` files compiled from the old comments: `.dockerignore` matched `__pycache__/` only at the top level → `**/__pycache__/` and `**/*.pyc` in every image; verified inside the running pods (0 `.pyc`, 0 files with scenario hints).

**Verified (commands run, results observed):** `make test` 19 passed. 30 checkouts → 30 orders `confirmed`, payment-to-confirmation avg 0.053 s, max 0.15 s. Queue: `quorum`, 2 consumers, `delivery_limit: unlimited`. Prometheus `up=1` for api ×3, worker ×2, payments-sim, email-sim, rabbitmq. `report-cron` Job completed in 4 s. DB connections at idle: api 3, worker-stats 2 (well inside the 37 budget). Second `make shop` 8 s; `make status` exit 0. After the final rebuild: pod image digests equal the registry digests for api and worker; 15 more checkouts all confirmed (55 confirmed, 0 stuck).

**Experiment (A-13):** one malformed message published as `partner-integration` (`order_id` missing). It looped at ~140 redeliveries/s with the expected `ValidationError: field 'order_id' required` log line, but 10 checkouts made meanwhile were all confirmed by the second worker → Q-16. Clean-up: workers scaled to 0, queue checked to hold only that message, purged, workers restored.

**Data clean-up:** 42 test orders from P1a (paid before any worker existed, never published) were deleted so they cannot look like a stuck confirmation to SLO-3 later.

---

### Round 8 — 2026-12-02 — P1c: simulated customers (written, not yet run in the cluster)

**Input:** "Stop the cluster and continue writing P1c." The host was needed for other work, so the cluster was stopped (`k3d cluster stop`, data kept) and P1c was written and checked without it.

**Built:** `load-tests/` (`limits.json`, `lib/config.js` cap guard, `lib/curve.js` day/night curve, `lib/customer.js` customer behaviour, `profiles/baseline.js`, `checks/egress.js` for A-06, `tests/unit.js`), `infra/k8s/base/traffic/` (k6 Deployment, default-deny + k6 egress NetworkPolicies), `scripts/traffic.sh` (`make traffic`, also run by `make up`), k6 checks in `make test` and `make status`, Prometheus remote-write receiver (D-055, D-056).

**Verified without the cluster (commands run, results observed):** `make test`: 19 Python tests passed, 22 k6 unit checks passed, `k6 inspect` of the baseline within the caps (110 VUs max, `rps` 60, 2 h). A 30-hour profile is refused at init (`limits: the profile runs 1800 min, the cap is 1440 min`). 2-minute run of `baseline.js` with k6 2.4.0 against the real api on SQLite: 1,242 requests, 134 buyer sessions, 134 orders paid, 0 sessions abandoned, 1 checkout retried after a simulated payment error. 5 sessions were dropped at start-up while k6 created VUs → `preAllocatedVUs` raised to 30 per scenario. `kubectl kustomize infra/k8s/base/traffic` renders 3 objects. The ConfigMap mapping step of `traffic.sh` was dry-run: all 6 deployed files map to a mounted path.

**Verified later the same day in R9** (see Round 9). **Not yet verified at the end of R8 (needed the cluster):** k6 pod starts with `runAsUser: 12345` and a read-only root filesystem; requests through the Traefik Service with `Host: shop.localhost` reach the journey routers; the remote-write receiver and the `k6_*` series; **A-06** (the egress check could not be tested locally: the build sandbox has no DNS or internet, so "blocked" there proves nothing); real rates per router vs D-055; resources under load (A-02); Q-16 re-measured with traffic.

---

### Round 9 — 2026-12-02 — P1c verified in the cluster, P1d: SLO rules, probes, dashboards

**Input:** "Continue to P1d, work on your own as far as you can." The host was free, so the cluster was started again and P1c was verified before P1d was built on top of it.

**P1c verified (commands run, results observed):** `make up` deployed k6 (`grafana/k6:2.4.0`, `runAsUser 12345`, read-only root filesystem) and the fence check passed. **A-06:** from the k6 pod, `http://1.1.1.1/` is refused (`dial: connection refused`), the shop api Service and the Kubernetes API too; **control:** from an api pod (no policy) the same `1.1.1.1` URLs answer (HTTP 403 from Cloudflare). The first fence check also "passed" `https://example.com/`, but only because external DNS does not resolve inside the cluster at all, so it proved nothing: the check now uses IP targets and never counts a DNS error as blocked. k6's remote-write series arrived in Prometheus (`k6_iterations_total`, `k6_faultline_expected_sessions_per_second`, …, D-056). At the edge, near the curve's noon: checkout ~1.4–1.5/s, browse ~10.5/s, 404 noise on browse ~3.6 %, exactly the D-055 plan. k6 uses 54 MiB.

**Built (P1d):** Traefik `HelmChartConfig` (router labels, buckets with an exact 0.8 s edge) + PodMonitor; IngressRoute `shop-probe` (priority 100, header `X-Faultline-Probe: 1`); postgres_exporter `v0.21.1` with the SLO-3 query; blackbox-exporter `v0.29.1` + 2 `Probe` objects; 4 rule files (19 recording rules, 5 page alerts, 5 platform alerts, 11 info/warning alerts); 17 promtool cases; Alertmanager routing by domain (D-059); 3 Grafana dashboards generated by `monitoring/grafana/build_dashboards.py`; 5 generic runbooks in `docs/runbooks/`; `make monitoring` (also part of `make up`); `make test` now also runs promtool and checks the dashboard JSON; `make status` checks k6 and the report schedule; `make green-check` reports pages, SLIs and other alerts over a window (default 24 h) for the P1e exit criterion.

**Verified (commands run, results observed):** D-048: real router names are `shop-shop-checkout-87d00cb8f64ced6617af@kubernetescrd` etc., matched by the rules' regex. `le="0.8"` bucket present. `make test`: 19 Python + k6 checks + `promtool check rules` (41 rules) + 17 promtool cases passed; a mutation (30 m clause removed) made tests A and B fail. Live: both probes `probe_success = 1`, `faultline_orders_paid_total` 876 and rising with `late_total` 0, all `sli:*` bad ratios 0, `prometheus_rule_evaluation_failures_total` +0, only `Watchdog` firing. `amtool config routes test`: shop page → learner-pager, shop warning → learner-dashboard, platform and chart defaults → platform, Watchdog → watchdog. Grafana lists the 3 dashboards; every dashboard query was run against Prometheus (empty results only where there were no failures to count).

**Problems hit and fixed:** (1) promtool needs files, the cluster's Prometheus image is distroless (no shell, no tar) → promtool runs from the same image in Docker on the host (D-057). (2) Page rules first paged the learner when SLI data was missing (`or vector(0)` in denominators) → D-058, caught by test D. (3) YAML: a block scalar whose first line was indented deeper broke parsing → `expr: |2`; promtool rejects unknown top-level keys → anchors at first use. (4) report-cron: two runs failed right after the cluster start (DNS not ready), and then **k3s' CronJob controller scheduled nothing for 1 h 40 min** although clocks were in sync; updating the CronJob unstuck it (catch-up run, then every 15 min again) → Q-17, wait-for-DB in the Job, and a schedule check in `make status`. (5) The report ran 0.7 s, too short for any scrape to see → D-061. (6) The `postgres` and `rabbitmq` StatefulSets showed `configured` on re-apply; generation unchanged, no restart (metadata-only).

**Not yet verified:** the 24 h green run (P1e, exit criterion); `PostgresSlowQueries` firing on the longer report (first run after this round); that the longer report does not move SLO-2; Prometheus memory after 24 h at a 15 s scrape interval.

**Measured (A-02):** with traffic, working set by namespace: observability 1,350 MiB (Grafana 590, Prometheus 544), shop 612 MiB, kube-system 141 MiB, traffic 54 MiB; k3d nodes ~4.3 GB of a 7.6 GB Docker VM.

---

## 5. Change summary (latest round: R4)

| Doc | Version | What changed (R4) |
|---|---|---|
| 01-vision-and-prod-feel | v0.2 · Draft | New header (D-039). §6.2: AI Diagnostics in scope, AI hints still out. §6.4: diagnostics phase. |
| 02-architecture | v0.4 · Review | **§2.4 AI Diagnostics (new)**. §2.3 `diagnostics` module + `faultline diag` commands. §3.2 `diagnostics` SA. §3.3 NetworkPolicy rows. §5.1 budget rows. §8 tech row. §9 A-09 … A-12. |
| 03-scenarios-and-oncall-flow | v0.4 · Review | **§4.4 Diagnostics expectations + calibration suite (new)**. **§6.5 AI Diagnostics is not a hint (new)**. §9 diagnostics checks. §11 Q-13 … Q-15. |
| 04-repo-and-docs-structure | v0.4 · Review | §1 layout (diagnostics manifests, calibration, dashboard, guide). §2 ownership row. §3 index row. §6 CI gates. |
| 05-iteration-log | v0.4 · Living | Round 4, D-040 … D-043, Q-13 … Q-15, A-09 … A-12, R-07, R-08 |
| guides/ai-diagnostics.md | v0.1 · Draft | **New** learner / operator guide |

**Previous round (R3):**

| Doc | Version | What changed (R3) |
|---|---|---|
| 01-vision-and-prod-feel | v0.1 | No change |
| 02-architecture | v0.3 · Review | SLI sources at the edge / DB, Traefik journey routers and buckets, blackbox probes (§2.1–2.2). §4.3.1 missing-vs-low-traffic. §4.4 domains. §4.5 PF-4 delivery budget. §4.6 Watchdog observers. §7.1.1 commit protocol. §7.2 lease state machine + learner-fix guard. §7.3 dedup layers + rollback precision. App language locked. |
| 03-scenarios-and-oncall-flow | v0.3 · Review | §1 SLIs, §1.2 page table, **§1.4 SLI math + rule expressions**. State machine: escalate from PAGED / ACKED. §2.2 pre-flight time origin + budget rule. §3 YAML timing and pool range. S1 payments-only. S2 connection budget + timing. S3 page semantics, R2 / R3 tables, DLQ metadata, new L1 + equivalence review. §6.4 escalation. §8 `mitigation-reverted`. §9 five new checks. §11 questions resolved. |
| 04-repo-and-docs-structure | v0.3 · Review | Header convention + status vocabulary (§4). Spoiler policy locked (§5). New CI gates (§6). `blackbox/` + budget script (§1). |
| 05-iteration-log | v0.3 · Living | Round 3, D-033 … D-039, D-025 … D-032 Locked, Q-01 / Q-06 / Q-12 resolved |

**Previous round (R2):**

| Doc | Version | What changed |
|---|---|---|
| 01-vision-and-prod-feel | v0.1 | No change |
| 02-architecture | v0.2 | §4 → Data flows & **Alerting Integrity** (§4.2–4.5: AI-1 sustained symptoms, AI-3 domain separation, AI-2 PF-1…PF-7 pre-flight). §7 rewritten as **Control-Plane Resilience** (CR-1 independent state, CR-2 3-layer fault TTL, CR-3 idempotency/dedup). `fault-reaper` + `faultline escalate` added. Alertmanager routing by domain. |
| 03-scenarios-and-oncall-flow | v0.2 | State machine: PAUSED / ESCALATED states, pipeline pre-flight. §2.3 **Recovery standard R1/R2/R3**. §3 schema: `standard` block, `recovery.r1–r3`, `answer_terms`, idempotency keys. §4 **S1–S3 rewritten to the 6-Question Standard**. §6 **hints rewritten** (strategy only, 3 levels, lint, escalation). §8 new signal `mitigation-reverted`. §9 new platform tests. §10 post-mortem root cause in 6-question form. |
| 04-repo-and-docs-structure | v0.2 | CI gates extended. Scenario folders get `debrief/` + three bots. |
| 05-iteration-log | — | Round 2, D-025 … D-032, Q-12 |

---

## 6. Open questions

| ID | Question | Blocks | Default if unanswered |
|---|---|---|---|
| ~~Q-01~~ | ~~App language: Python/FastAPI or Go?~~ | — | **Resolved R3 → D-036: Python / FastAPI** |
| Q-02 | Target laptop: is 16 GB RAM / Windows + WSL2 the baseline? Do we need an 8 GB "lite" profile? | P0 | 16 GB, no lite profile |
| Q-03 | Optional chat channel: Slack webhook, Discord webhook, or terminal only? | P2 | Terminal only |
| Q-04 | Who are the first 2–3 external testers, and roughly when? | P5 | — |
| Q-05 | Cloud mode: monthly budget cap and region? | Cloud mode | Cloud mode stays disabled |
| ~~Q-06~~ | ~~Spoiler policy: public repo or private scenario pack?~~ | — | **Resolved R3 → D-037: public repo with spoiler warnings** |
| Q-07 | Drill timebox: is 60 min right? | P2 | 60 min |
| Q-08 | Should status-update *quality* ever be assessed (beyond required fields)? | Post-MVP | No |
| Q-09 | S3 crashloop variant B: in MVP or later? | P3 | Later |
| Q-10 | Docs language: English only, or also Hebrew learner briefs? | — | English only |
| Q-11 | Priority of Shift Mode (multi-hour, 0–2 incidents) after MVP? | Post-MVP | After cloud mode |
| ~~Q-12~~ | ~~`faultline escalate`: from page+0 or after level 3?~~ | — | **Resolved R3 → D-038: from page+0 (PAGED and ACKED)** |
| Q-13 | Should a learning signal flag an AI suggestion that was **applied without being verified** (e.g. a mutation matching the AI text while the finding is still `unverified`)? | Post-MVP | No signal. The debrief question in 03 §6.5 covers it. |
| Q-14 | Should diagnostics be **enabled by default** (analyzers only), or opt-in? | Diagnostics phase | Enabled, `explain.backend = none` |
| Q-15 | Should the post-mortem include a "What AI Diagnostics showed vs. what I found" section by default? | P2 | Yes, when diagnostics were enabled |
| Q-17 | **k3s' CronJob controller stopped scheduling `report-cron` for 1 h 40 min after a cluster stop/start (R9)**, with node clocks in sync; an update to the CronJob unstuck it. Root cause unknown (clock jump of the Docker VM on resume is a suspect). | P1e | Watch during the 24 h run; `make status` flags a schedule older than 20 min |
| Q-16 | **S3 head-of-line blocking does not happen with the baseline's 2 workers (measured R7).** One poison message pins one consumer (~140 redeliveries/s); the other keeps confirming orders, so SLO-3 may never burn. Options: (a) S3 publishes one poison message per worker replica, (b) S3's baseline runs 1 worker, (c) the backlog only builds when traffic exceeds one worker's capacity (campaign profile). | P3 (S3) | Decide when S3 is built; re-measure with k6 traffic |

---

## 7. Assumptions register (all docs)

| ID | Assumption | Where | Validate by |
|---|---|---|---|
| A-01 | Learners know basic kubectl / Grafana / SQL | 01 §1.2 | Tester feedback |
| A-02 | 16 GB host, Windows/WSL2 supported | 01 §8, 02 §5.1 | Measure in P1. **R7, idle, no traffic:** shop pods ~530 MiB in total (estimate was ~1.5 GB); 3 k3d nodes ~3.9 GiB of a 7.6 GiB Docker VM. Re-measure under k6 load (P1c). **R9, with baseline traffic:** observability 1,350 MiB, shop 612 MiB, traffic 54 MiB; k3d nodes ~4.3 GB of 7.6 GB. Loki + Alloy deferred (D-060). Re-measure after the 24 h run. |
| A-03 | One learner, one active drill | 02 §9 | — |
| A-04 | ~~Python/FastAPI~~ → now a Locked decision (D-036) | 02 §2.1 | Resolved R3 |
| A-05 | k3d supports host-mounted apiserver audit logs | 02 §9 | **Validated R5 (P0)**: audit log works; kept in-node instead of host-mounted (D-045) |
| A-06 | k3s NetworkPolicy blocks k6 egress to the internet | 02 §9 | **Validated R9:** from the k6 pod `http://1.1.1.1/` is refused while a pod without the policy reaches it (HTTP 403); the api Service and the Kubernetes API are refused too. Re-checked by every `make traffic` (fail-safe: k6 scaled to 0). Note: external DNS does not resolve inside the cluster at all, so only IP targets prove the fence |
| A-07 | 60 min is enough for juniors with hints | 03 §11 | P5 |
| A-08 | Compressed SLO windows are acceptable for learning | 03 §11 | Tester feedback |
| A-09 | K8sGPT v0.4.41 `serve` exposes an analyze API with JSON `Result` output (kind, name, parentObject, errors, details) usable from the controller | 02 §2.4.1 | Diagnostics spike (before implementation) |
| A-10 | Grafana can show findings from Prometheus (`faultline_diag_*`) and details from Loki in one dashboard | 02 §2.4.5 | Diagnostics spike |
| A-11 | A small local model (Ollama, ~4B) fits the RAM budget next to the full stack | 02 §5.1 | Measure in the diagnostics spike |
| A-13 | A nacked + requeued message on a RabbitMQ 4.1 quorum queue blocks the consumers behind it (03 S3 trigger) | 03 S3 | **Partly refuted (R7):** it pins the consumer that holds it, but with 2 consumers the other one keeps working. See Q-16. |
| A-12 | K8sGPT analyzers work without read access to Secrets (they see the missing reference through Pod status / events) | 02 §3.2, 03 §4.4 | Calibration scenario C |

## 8. Risk register

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-01 | Realism vs reliability (randomness → flaky drills) | High | High | Seeds + reliability gate (D-015) |
| R-02 | Scenario files spoil drills | Medium | Medium | Q-06 + parameter randomization |
| R-03 | Scope creep | High | High | 01 §6.3 rules + this log |
| R-04 | Laptop resources insufficient | Medium | High | Measure in P1. Trim Plane B. |
| R-05 | Timing-sensitive alerts flaky in CI | High | Medium | CI overlay + timing budgets + tracked flakiness |
| R-06 | Cloud bill surprise | Low (disabled by default) | High | D-014 guardrails |
| R-07 | Local LLM pushes the laptop over its RAM budget | Medium | Medium | `explain.backend = none` by default. Ollama is opt-in. Measure (A-11). |
| R-08 | Learners trust AI text over evidence, or AI text names a wrong fix | High | Medium | "Possible cause (unverified)" labels, provenance classes, verify / reject in the ledger, debrief question (03 §6.5). No automatic action. |
