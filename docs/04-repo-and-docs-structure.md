# 04 — Repository Blueprint & Documentation Index

> **Status:** Review · **Version:** v0.5 · **Round:** 9 · **Date:** 2026-12-02
> **Related:** [01](01-vision-and-prod-feel.md) · [02](02-architecture.md) · [03](03-scenarios-and-oncall-flow.md) · [05](05-iteration-log.md) · [guides/ai-diagnostics](guides/ai-diagnostics.md)
> **Decisions referenced:** D-015, D-017, D-024, D-035, D-037, D-039 (Locked), D-040, D-042, D-043
> **Round 2 changes:** §6 CI gates extended (6-question schema, hint lint, alert-integrity tests, platform resilience tests) · `debrief/` folder added to each scenario
> **Round 3 changes (Architecture Review):** §4 header convention and status vocabulary aligned with 05 (D-039) · §5 spoiler policy locked: public repo + spoiler warnings (D-037) · §6 new CI gates (connection budget, pre-flight timing, SLI-source lint) · §1 `blackbox/` and budget script added
> **Round 4 changes (AI Diagnostics):** §1 diagnostics manifests, calibration suite, dashboard, guide · §2 ownership row · §3 index row · §6 diagnostics CI gates (D-040, D-042, D-043)
> **Round 9 changes (P1c, P1d built):** §1 layout matches what exists: `load-tests/checks|tests`, `monitoring/postgres-exporter`, `monitoring/grafana/build_dashboards.py`, `infra/k8s/base/{edge,observability,traffic}` (D-057)

---

## 1. Repository layout

```
faultline/
├── README.md                    # What it is, prerequisites, quickstart (make up → first drill)
├── Makefile                     # up · down · reset · status · drill · test · lint · cloud-*
├── LICENSE
├── .gitignore                   # drills/, *.tfstate*, .env*, kubeconfigs
│
├── docs/                        # ← documentation-first: the source of truth
│   ├── README.md                # Documentation index (§3)
│   ├── 01-vision-and-prod-feel.md
│   ├── 02-architecture.md
│   ├── 03-scenarios-and-oncall-flow.md
│   ├── 04-repo-and-docs-structure.md
│   ├── 05-iteration-log.md
│   ├── adr/                     # Architecture Decision Records for big decisions (ADR-0001…)
│   ├── scenarios/               # LEARNER-FACING briefs: spoiler-free (s1.md, s2.md, s3.md)
│   ├── runbooks/                # Generic on-call runbooks linked from alerts
│   ├── guides/                  # setup-windows.md, setup-macos.md, troubleshooting.md, ai-diagnostics.md (R4)
│   ├── postmortems/examples/    # Curated, anonymized example post-mortems (portfolio)
│   └── diagrams/                # Source files for diagrams (Mermaid / Excalidraw)
│
├── app/                         # PLANE A — Simulated Production code
│   ├── README.md
│   ├── api/                     # Shop API (src/, tests/, Dockerfile, VERSIONS.md*)
│   ├── worker/                  # order.confirm consumer
│   ├── payments-sim/            # Simulated payment provider
│   ├── email-sim/               # Simulated email provider
│   └── db/                      # Schema migrations, seed data, snapshot for reset
│
├── load-tests/                  # Simulated customers (k6) — deployed to ns: traffic
│   ├── README.md
│   ├── lib/                     # Customer behaviors: browse, cart, checkout, retry, abandon
│   ├── profiles/                # baseline.js (R8); later: campaign-coupons.js, checkout-burst.js
│   ├── checks/                  # egress.js: the network fence check (A-06, R8)
│   ├── tests/                   # unit.js: offline tests for caps and curve (not deployed)
│   └── limits.json              # Hard caps (max VUs, max RPS, max duration) read by every profile
│
├── faults/                      # PLANE C — Drill engine + scenario definitions
│   ├── README.md
│   ├── controller/              # faultline-controller: runner, injector, verifier, hints, stakeholder-sim, pager
│   ├── scenarios/               # MAINTAINER-ONLY specs (spoilers)
│   │   ├── _schema/             # scenario.schema.json (validated in CI)
│   │   ├── s1-bad-release/      # scenario.yaml, payloads/, bots/{golden,blind-restart,wrong-fix}.sh, debrief/, README.md
│   │   ├── s2-pool-exhaustion/
│   │   └── s3-poison-message/
│   ├── noise/                   # Global background-noise definitions
│   └── calibration/k8sgpt/      # AI Diagnostics calibration suite A/B/C1/C2 (NOT drills, not spoilers, D-043)
│
├── incident/                    # PLANE B (incident half) — ledger, timeline, post-mortem, CLI  (D-017)
│   ├── README.md
│   ├── ledger/                  # Event schema, append-only store, learning-signal rules
│   ├── postmortem/              # Template + generator
│   └── cli/                     # `faultline` learner CLI
│
├── monitoring/                  # PLANE B (observability half) — all as code
│   ├── README.md
│   ├── prometheus/
│   │   ├── rules/               # slo-*.yaml (page), warnings-*.yaml, recording-*.yaml
│   │   └── tests/               # promtool unit tests for every rule
│   ├── alertmanager/            # Routing: page vs warning; receivers (pager, optional chat)
│   ├── blackbox/                # Synthetic journey probes (02 §4.3.1)
│   ├── postgres-exporter/       # queries.yaml: the SLO-3 query on the orders table (R9)
│   ├── grafana/build_dashboards.py  # generates grafana/dashboards/*.json (R9)
│   ├── grafana/dashboards/      # slo.json (impact board), shop.json, platform.json (R9); later: debrief.json, ai-diagnostics.json (R4)
│   └── loki/                    # Loki + Alloy config
│
├── infra/                       # How everything is deployed
│   ├── README.md
│   ├── k3d/                     # Cluster config, audit-policy.yaml, registry
│   ├── k8s/
│   │   ├── base/                # Kustomize: namespaces, RBAC, NetworkPolicies, workloads
│   │   │   ├── shop/ traffic/   # Plane A workloads; traffic = k6 + NetworkPolicies (R8)
│   │   │   ├── edge/            # Traefik HelmChartConfig: router metrics, SLO buckets (R9)
│   │   │   ├── observability/   # blackbox-exporter + Probe objects (R9)
│   │   │   └── diagnostics/     # k8sgpt serve + optional ollama, diagnostics SA (read-only), NetworkPolicies (D-040)
│   │   └── overlays/            # local/, ci/ (smaller), aws/
│   ├── helm-values/             # kube-prometheus-stack, loki, rabbitmq (pinned versions)
│   └── terraform/aws/           # Optional cloud mode (single EC2 + k3s) — guardrails in 02 §6
│
├── scripts/                     # Thin helpers used by the Makefile (bootstrap, reset, verify-cloud-clean, check-connection-budget)
│
├── drills/                      # RUNTIME OUTPUT (git-ignored): <drill-id>/ledger.json, postmortem.md
│
└── .github/
    ├── workflows/
    │   ├── ci.yml               # On PR: lint, unit tests, schema validation, promtool, kubeconform, secret scan, image build
    │   ├── scenario-reliability.yml  # Nightly: k3d in CI, golden-path 10/10 pass, anti-path 10/10 fail (D-015)
    │   ├── docs.yml             # Markdown lint + link check + "doc header present" check
    │   └── cloud-reaper.yml     # Scheduled: destroy expired `project=faultline` resources (cloud mode only)
    ├── pull_request_template.md # Includes "docs updated?" and "iteration-log entry?" checkboxes
    └── CODEOWNERS
```

`*` `app/api/VERSIONS.md` lists each image tag and its intended behavior. It is **maintainer-facing**, because scenario tags contain deliberate bugs. See the spoiler policy (§5).

### 1.1 Deviations from the requested layout (flagged)

| Change | Reason |
|---|---|
| **Added `incident/`** (D-017) | The ledger, post-mortem generator and CLI are neither faults nor monitoring config. Putting them in `faults/` would mix "the answers" with "the record". |
| **Added `drills/`** (git-ignored) | A clear home for runtime artifacts. Keeps learners' post-mortems out of git by default. |
| **Added `scripts/`** | Keeps the Makefile readable. Logic in scripts gets tested. |
| `faults/` holds the **controller** too | The injector, verifier and hints are one control plane (D-021). Splitting them across folders would hide that. |

---

## 2. Ownership: every component has a home and a doc

Solo project for now, so "owner" means *the place where the truth lives*. When contributors join, `CODEOWNERS` maps these paths to people.

| Path | Plane | Owns | Primary doc | Tested by |
|---|---|---|---|---|
| `app/` | A | Shop behavior, versions, metrics, logs | `app/README.md`, `app/api/VERSIONS.md` | Unit tests, image build |
| `load-tests/` | A (hidden) | Customer behavior, traffic profiles, hard caps | `load-tests/README.md` | k6 lint, caps check in CI |
| `faults/` | C | Drill lifecycle, injection, verification, hints, stakeholders | `faults/README.md`, 03 | Schema validation, bots |
| `faults/controller/diagnostics` + `infra/k8s/base/diagnostics/` + `faults/calibration/k8sgpt/` | C (read-only on A) | AI Diagnostics: K8sGPT runs, correlation, provenance, dashboard export, calibration (D-040) | 02 §2.4, `guides/ai-diagnostics.md` | Unit tests on recorded fixtures, on/off bots, RBAC matrix, calibration job |
| `incident/` | B | Ledger, signals, post-mortem, CLI | `incident/README.md` | Unit tests on signal rules |
| `monitoring/` | B | SLOs, alerts, dashboards, log pipeline | `monitoring/README.md`, 03 §1 | `promtool test rules` |
| `infra/` | all | Cluster, RBAC, NetworkPolicy, cloud | `infra/README.md`, 02 | kubeconform, NetworkPolicy negative tests |
| `docs/` | — | Decisions, vision, specs | `docs/README.md` | docs.yml |

### 2.1 Component README template (required before code is merged)

```markdown
# <component>
**Plane:** A | B | C   **Status:** draft | stable
## Purpose            — one paragraph
## Interfaces         — ports, endpoints, metrics, logs, events it emits/consumes
## Configuration      — env vars / config files, defaults, which are scenario-relevant
## How to run & test  — commands
## Failure modes      — how this component fails, and how that shows up in signals
## Related decisions  — D-xxx links to 05-iteration-log
```

---

## 3. Documentation index (`docs/README.md`)

| Doc | Audience | Answers |
|---|---|---|
| `01-vision-and-prod-feel.md` | Everyone | Why Faultline exists, what "real prod feeling" means, scope |
| `02-architecture.md` | Builders / reviewers | How it's built, isolation, runtime, cloud guardrails |
| `03-scenarios-and-oncall-flow.md` | **Maintainers only (spoilers)** | Drill lifecycle, SLOs, alerts, scenario specs, signals, reliability gate |
| `04-repo-and-docs-structure.md` | Builders / contributors | Where everything lives and who owns it |
| `05-iteration-log.md` | Everyone | Every decision, what changed, why, open questions |
| `scenarios/s*.md` | **Learners** | The spoiler-free brief: "You're on call for Faultline Demo Shop…" |
| `runbooks/*.md` | Learners (during drills) | Generic investigation steps per alert |
| `guides/*.md` | Learners | Setup and troubleshooting |
| `guides/ai-diagnostics.md` | Learners + operators | What AI Diagnostics is, how to read and judge it, config, limits, security, how to disable it |
| `adr/*.md` | Builders / interviewers | Deep rationale for the biggest decisions |
| `postmortems/examples/` | Interviewers / learners | What a good post-mortem looks like |

**Suggested reading paths:**
- *Learner:* README → `guides/setup-*` → `scenarios/s1.md` → run a drill → `runbooks/` during it
- *Interviewer / reviewer:* README → 01 → 02 → `postmortems/examples/` → `adr/`
- *Contributor:* 01 → 02 → 04 → 05 → component READMEs → 03

---

## 4. Documentation conventions

| Convention | Rule |
|---|---|
| **Header** | Every doc starts with the same block, in this order (D-039):<br>`> **Status:** <Draft · Review · Locked · Living> · **Version:** vX.Y · **Round:** N · **Date:** YYYY-MM-DD`<br>`> **Related:** …`<br>`> **Decisions referenced:** D-… (status in brackets if Locked)`<br>`> **Round N changes:** …` (one line per round that changed the doc, newest last) |
| **Doc status vs. decision status** | *Doc* statuses: **Draft** (being written) → **Review** (complete, awaiting sign-off) → **Locked** (signed off; changes only via a superseding D-entry). **Living** is used only by 05, which is append-only. *Decision* statuses are defined in 05 §1.1: Proposed → Accepted → Locked, or Superseded / Rejected. A doc can be **Locked** only when every decision it references is Locked. |
| **Locked docs** | A *Locked* section changes only through a new D-entry in 05 that supersedes the old one |
| **Versioning** | `v0.x` while drafting. `v1.0` when the MVP is complete. Bump the minor version on every round that changes the doc. |
| **IDs** | Decisions `D-NNN` · Assumptions `A-NN` · Risks `R-NN` · Open questions `Q-NN` · Scenarios `sN-<slug>` · ADRs `ADR-NNNN` |
| **Diagrams** | Mermaid or ASCII in Markdown (diffable). Excalidraw sources in `docs/diagrams/` for presentation versions. |
| **ADR vs D-entry** | Every decision gets a D-entry. Only decisions that are hard to reverse or contested also get an ADR (context, options, decision, consequences). |
| **Language** | English (Q-10) |
| **Spoilers** | Maintainer docs carry the ⚠️ SPOILER banner. Learner docs must never link to them. |
| **Definition of Done (any PR)** | Code + tests + component README updated + 05 entry if a decision changed + docs CI green |

---

## 5. Spoiler policy (Locked, D-037, resolves Q-06)

**Decision:** for the self-hosted MVP the repository is **public and complete**, with **clear spoiler warnings**. There is no private scenario pack in MVP.

The problem it accepts: a public repo means learners *can* read `faults/scenarios/`, `app/api/VERSIONS.md` and `03`.

**Policy:**
1. **README, first screen:** *"⚠️ Spoilers: want the real experience? Don't open `faults/`, `app/api/VERSIONS.md` or `docs/03-*` before your drill."*
2. **Spoiler banners** (the same ⚠️ text) at the top of `docs/03-*`, `faults/README.md`, `faults/scenarios/README.md`, every `faults/scenarios/*/README.md` and `app/api/VERSIONS.md`.
3. Learner docs (`docs/scenarios/`, `runbooks/`, `guides/`) **never link** to maintainer docs. `docs.yml` enforces both rules (§6).
4. Randomized parameters (03 §3) mean that knowing the scenario ≠ knowing *this run's* specifics.
5. Recovery proofs R1–R3 still require doing the work. Reading the answer does not make a drill pass by itself.

> **Trade-off (explicit, accepted):** anyone can read the answers. A self-hosted learner who reads ahead spoils only their own drill. In return the portfolio repo is complete for reviewers and interviewers. Warnings, seeded parameters and outcome-based recovery reduce the damage but do not prevent it. A private scenario pack stays a post-MVP option and would need a superseding decision.

---

## 6. CI overview (`.github/workflows/`)

| Workflow | Trigger | Gates |
|---|---|---|
| `ci.yml` | PR, push to main | lint (code, YAML, k6), unit tests, `scenario.schema.json` validation (6-Question Standard present, R1/R2/R3 defined, every inject has a declarative revert + idempotency key), **hint lint** (answer terms, parameter leakage), `promtool check` + `promtool test rules` (incl. "single spike does not page", `SLIMissing` → platform, `SLILowTraffic` + probe, and "pods down → availability page" cases, 02 §4.3), page-rule linter (02 §4.3: page rules use only edge/DB SLI series, multi-window AND, `for ≥ 2m`, guard present), **connection-budget check** (`scripts/check-connection-budget`, 03 S2), **pre-flight timing lint** (`preflight.timeout ≥ sum(budget)`, 03 §3), `kubeconform`, secret scan, `limits.json` caps present in every k6 profile, image builds |
| `scenario-reliability.yml` | nightly + manual | k3d in CI (`overlays/ci`): for each scenario, 10 seeds × golden-path (must pass), blind-restart and tempting-wrong-fix bots (must fail), plus the platform tests: pipeline sabotage, controller-kill, duplicate-incident, learner-fix guard, ledger crash, double-undo (03 §9). Publishes a reliability report artifact. |
| `docs.yml` | PR touching `docs/` or any README | markdownlint, link check, **header check** (the §4 block, in order, with a valid status), "no learner doc links to a spoiler doc" check, **spoiler-banner check** (§5) |
| `cloud-reaper.yml` | schedule (cloud mode only) | OIDC role. Destroys expired tagged resources. Posts a summary. |
| `ci.yml` (diagnostics gates, R4) | PR | Unit tests for the `diagnostics` module: parsing **recorded** K8sGPT JSON fixtures (never hand-written), empty result, malformed result, K8sGPT unreachable / timeout, LLM missing, dedup key stability, correlation link classes, provenance labelling (no "root cause" string in any rendered output), secret redaction. Dashboard JSON lint + a rendering test for every panel state (02 §2.4.5). Pinned-version check (`k8sgpt`, Ollama model digest). |
| `scenario-reliability.yml` (diagnostics, R4) | nightly | Bots with diagnostics on **and** off, diagnostics-unavailable test, read-only RBAC matrix, calibration suite (03 §9) |

**Branching (D-024):** trunk-based. Short-lived branches, PR into `main` even when working solo, so CI history and PR descriptions become part of the portfolio evidence.
