# 01 — Product Vision & "Real PROD" Experience

> **Status:** Draft · **Version:** v0.2 · **Round:** 4 · **Date:** 2026-11-25
> **Related:** [02-architecture](02-architecture.md) · [03-scenarios-and-oncall-flow](03-scenarios-and-oncall-flow.md) · [05-iteration-log](05-iteration-log.md) · [guides/ai-diagnostics](guides/ai-diagnostics.md)
> **Decisions referenced:** D-001, D-011, D-012, D-013, D-018, D-040, D-041, D-043
> **Round 4 changes (AI Diagnostics):** header aligned with D-039 · §6.1 AI Diagnostics (K8sGPT) in scope, optional · §6.2 AI-generated hints stay out, AI Diagnostics row added · §6.4 diagnostics phase

---

## 1. Vision

**Faultline gives early-career DevOps engineers a production system that breaks the way real systems break. It pages them the way a real on-call rotation does, shows them the customer impact as it happens, and leaves them with a blameless post-mortem they can show and defend.**

Faultline is not a quiz and not a tutorial. It is a small, always-running shop. Customers (simulated) are using it, stakeholders (simulated) are waiting on it, and something is about to go wrong.

### 1.1 Who it is for

| Audience | Why they use it |
|---|---|
| **Primary:** junior DevOps engineers and people moving into DevOps | They practice on-call without a real pager and without risk to anyone. |
| **Secondary:** the builder (portfolio) | It shows systems thinking, observability and incident handling, and it can be demoed live. |
| **Secondary:** mentors / team leads | They run a repeatable drill for a junior and review the post-mortem. |

**Not for (MVP):** experienced SREs (it is too guided for them), or teaching Kubernetes from zero.

### 1.2 Assumed learner prerequisites

- Can run `kubectl get / describe / logs / rollout`.
- Can read a time-series graph and a basic Grafana dashboard.
- Can read a basic SQL query.
- Has heard of SLOs. Faultline teaches the rest.

> **Assumption A-01:** We do not teach these prerequisites. The README links to external primers.

---

## 2. The seven pillars of "real PROD feeling"

Every feature has to strengthen at least one of these pillars. If it strengthens none, it is out of scope (see §6).

| # | Pillar | What the learner experiences | How Faultline implements it | Guardrail |
|---|---|---|---|---|
| P1 | **Always-on traffic** | The shop is never idle. Requests flow, background jobs run, and there is a daily rhythm. | A continuous k6 baseline profile with a compressed day/night curve, mixed endpoints, a CronJob report, and customer retries. | Hard VU/RPS caps. k6 can reach only the shop (NetworkPolicy). |
| P2 | **Real alerts** | A page arrives without warning, from SLO burn-rate rules, with severity and a runbook link. | Prometheus rules → Alertmanager → Faultline pager (terminal + optional chat webhook). | Alert rules are unit-tested (`promtool`). Noise must never page (§4). |
| P3 | **Customer-facing symptoms** | Learners hear "checkout is slow", "customers paid but got no email" and "people are paying twice", not "pod X failed". | Symptoms are expressed as user journeys. An **Impact Board** dashboard is the first thing linked from every page. | Each impact number comes from a real simulated metric. Nothing is invented for drama. |
| P4 | **Stakeholder pressure** | A PM, Support and Marketing ping the learner, ask questions, and escalate if nobody answers. | The stakeholder simulator posts scripted, labelled messages. It reacts to whether status updates were sent. | Every message is prefixed `[SIM]`. No real person is ever messaged. |
| P5 | **Noise and ambiguity** | Not every red graph is the incident. There is a baseline error rate, unrelated warnings and red herrings. | Background noise sources (see 03 §5) plus one scenario-specific misdirection. | A noise budget is checked in pre-flight. Noise may warn but never page. |
| P6 | **Visible blast radius** | The learner can see which journeys, how many customers and how much money is affected, and whether it is growing. | The Impact Board shows affected journeys, simulated customers affected, simulated revenue at risk (`sim-$`) and error budget burned. | Values are labelled *simulated*. |
| P7 | **Transparent record** | Everything that happened is on the record: alerts, actions, hints, status updates and mistakes. | The append-only **Incident Ledger** feeds the timeline and the pre-filled post-mortem. | Entries cannot be edited or deleted. The learner can add annotations. Blameless framing (§5). |

### 2.1 The "unannounced page"

A real on-call engineer does not know *when* something will break. Faultline copies that:

1. The learner **arms** a drill (`faultline drill arm`). They know an incident *will* happen but not *when*.
2. The fault starts at a random moment inside a window (default 2–15 min, seeded).
3. Until then the learner sees normal production: traffic, noise and unrelated warnings.

> **Trade-off:** The learner still knows that *something* is coming. A later **Shift Mode** (out of MVP scope) arms a 1–2 h shift with 0–2 incidents, including shifts with *no* incident, so anticipation stops working as a strategy.

---

## 3. Honesty rules ("no fake claims")

Faultline is portfolio material. It has to survive scrutiny from a skeptical hiring manager.

1. **Everything simulated is labelled as simulated.** Dashboards carry a `SIMULATED ENVIRONMENT` banner, stakeholder messages are prefixed `[SIM]`, and money is shown as `sim-$`.
2. **The shop is fictional.** It is called *Faultline Demo Shop* and has no real brands, companies or people. Stakeholders are roles ("Product Manager"), not named personas.
3. **No real customers, payments or emails.** `payments-sim` and `email-sim` are stubs.
4. **No real human is paged** except the learner, and only through channels the learner configured (opt-in).
5. **Portfolio claims use measured data only.** For example: "3 testers ran 9 drills; median time-to-mitigate was 14 min." Never "used by 50 engineers" unless that is true.
6. **"Based on a real incident" only when true.** Otherwise scenarios are described as "modeled on common industry failure patterns".

---

## 4. Safety rules ("no unsafe actions")

| Risk | Rule |
|---|---|
| Load generator attacks something real | k6 runs in its own namespace. A NetworkPolicy allows egress **only** to the shop ingress. There is no external egress (see 02 §3.3). |
| Faults leak outside the drill | The injector's ServiceAccount can write **only** to `shop` and `traffic`. Every injection step has a revert step and a maximum lifetime (dead-man switch). |
| Faultline breaks itself | The learner role has **no** write access to `observability` or `faultline-system`. The monitoring stack cannot be the victim of a drill (MVP). |
| Real secrets in scenarios | Forbidden. All credentials are generated, local and throwaway. A secret-scanning CI check runs on every PR. |
| Cloud bill | Local-first by default. Cloud mode has a TTL self-destruct and a budget alarm (02 §6). |
| Destructive learner actions (purge a queue, delete a PVC) | **Allowed**, because that is realistic. They are **recorded** as learning signals with their simulated impact, and `make reset` restores state. |

---

## 5. Mistakes tracked transparently, blameless by design

Real teams record what happened, including mistakes, *in order to learn*, not to punish. Faultline does the same.

- The **Incident Ledger** records objective events: alert fired, kubectl action (from the Kubernetes audit log), hint requested, status update sent, mitigation declared and verification result.
- **Learning signals** are flagged automatically from objective rules. Examples: "scaled the API during connection-pool exhaustion", "purged a queue holding legitimate orders", "no status update 10 min after ack". The full catalogue is in 03 §8.
- Each signal shows **what happened, why it matters and what a seasoned engineer would usually do**. The signal is about the action, never the person.
- The learner can **annotate** a signal (for example "intentional, I was testing a hypothesis"). Annotations are shown next to the signal, and the original stays.
- **No numeric score, no leaderboard in MVP (D-011).** Scores push people to optimize for the number instead of for good incident handling.

> **Edge case:** Heuristic signals can be wrong. For example, a restart can be the *right* call. That is why signals are informational, can be annotated, and never block completion.

---

## 6. Scope discipline: keeping this finishable

### 6.1 MVP is IN

- One fictional shop: `api`, `worker`, `payments-sim`, `email-sim`, PostgreSQL, RabbitMQ.
- Observability: Prometheus, Grafana, Loki, Alertmanager.
- Drill engine: arm → inject → pre-flight → page → verify → post-mortem.
- **Exactly 3 deep scenarios:** bad release (S1), connection-pool exhaustion (S2), poison message / queue backlog (S3).
- `faultline` CLI: ack, status update, hint, declare mitigated, post-mortem.
- Incident Ledger + generated post-mortem draft.
- Local runtime: **k3d only** (D-002).
- **AI Diagnostics (optional, D-040):** K8sGPT analyzers (+ optional local LLM) shown next to the evidence as a *possible cause*, never acting on the cluster. It serves **P5** (one more ambiguous signal to weigh) and **P7** (every finding and the engineer's verdict is on the record). Built after P2.

### 6.2 MVP is explicitly OUT (non-goals)

| Out of scope | Why | Revisit when |
|---|---|---|
| Web console UI | Grafana + CLI cover it. A UI is a whole second project. | After P5 tester feedback |
| Docker Compose mode | Two runtimes means two of everything. Kubernetes signals (OOMKilled, readiness, rollouts) are part of the learning. | Only if testers can't run k3d |
| Multi-learner / multi-tenant | Isolation and auth complexity | Post-MVP |
| Chaos Mesh / Litmus | Faults come through *realistic channels* (D-005), not a chaos tool. | When infra-level faults are added |
| Service mesh, multi-region | Not needed for the 3 scenarios | Never for MVP |
| More than 3 scenarios | Depth over breadth | When all 3 pass the reliability gate |
| AI-generated hints | Hints must be deterministic and reviewed (D-032). *Not the same as AI Diagnostics, which is in scope as a separate, labelled tool channel (D-041).* | Post-MVP experiment |
| AI auto-remediation | The engineer must decide and act. Faultline teaches judgement, not delegation. | Never for MVP |
| Scores / leaderboards | See §5 | Possibly never |
| Cloud as default | Cost and safety | Optional mode after P4 |

### 6.3 Discipline rules

1. **Reliability gate (D-015):** A scenario is "done" only when its *golden-path bot* passes 10/10 and its *blind-restart bot* fails 10/10 in CI (see 03 §9). No new scenario starts before the previous one passes the gate.
2. **Pillar test:** Every new feature request names the pillar (P1–P7) it serves. If it serves none, it goes to the backlog.
3. **Steady state first:** Nothing breaks on purpose until the shop has run green for 24 h with zero noise-induced pages.
4. **Docs before code:** Every component gets a README that states its purpose, interfaces, how to test it and its failure modes before its code is merged (see 04).

### 6.4 Phases (no dates; you set the pace)

| Phase | Goal | Exit criterion |
|---|---|---|
| **P0 Foundations** | Repo, docs, `make up` creates the k3d cluster | One command → empty cluster + Grafana reachable |
| **P1 Steady state** | Shop + traffic + dashboards + SLO alerts | 24 h green run with no page from noise |
| **P2 First drill** | Drill engine + S1 end-to-end + post-mortem | S1 completes manually with a generated post-mortem |
| **P3 Depth** | S2 + S3 | Both complete manually |
| **P3b AI Diagnostics** *(D-040)* | Diagnostics spike (A-09 … A-12) → K8sGPT + dashboard + CLI + calibration suite | Calibration A/B/C/C2 measured and recorded. S1–S3 "Measured" columns filled in (03 §4.4). Drills pass with diagnostics on and off. |
| **P4 Reliability** | Golden-path + anti-path bots in CI | 10/10 for all 3 scenarios |
| **P5 Real users** | 2–3 external junior testers | Feedback logged in 05, at least one iteration shipped |
| **Later** | Cloud mode, Shift Mode, console, new scenarios (traffic spike, memory leak, disk full, egress/NAT loss, cert expiry) | Driven by the backlog |

---

## 7. Success metrics (for Faultline itself)

| Metric | Target | How measured |
|---|---|---|
| Clone → first page | ≤ 20 min on a 16 GB laptop | Timed by testers |
| Scenario reliability | 10/10 golden-path pass, 10/10 anti-path fail | CI reliability job |
| Steady-state noise | 0 pages in 24 h | Ledger |
| Realism | Tester rating ≥ 4/5 for "felt like real on-call" | Post-drill survey |
| Artifact | 100 % of completed drills produce a post-mortem | Ledger |

---

## 8. Assumptions & risks (this document)

| ID | Assumption / risk | Mitigation |
|---|---|---|
| A-01 | Learners already know basic kubectl / Grafana | Prerequisites section in the README |
| A-02 | Target laptop has 16 GB RAM, Docker Desktop (WSL2 on Windows) | Resource budget in 02 §5. Measure in P1. |
| R-01 | Realism vs reliability: more randomness feels real but makes runs flaky | Seeded randomness + reliability gate |
| R-02 | Scenario files are visible in the repo, which spoils them | Spoiler policy (open question Q-06 in 05) |
| R-03 | Scope creep from "one more cool scenario" | §6.3 rules + iteration log |
