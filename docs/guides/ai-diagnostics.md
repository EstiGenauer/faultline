# AI Diagnostics (K8sGPT): Learner & Operator Guide

> **Status:** Draft · **Version:** v0.1 · **Round:** 4 · **Date:** 2026-11-25
> **Related:** [02-architecture §2.4](../02-architecture.md) · [05-iteration-log](../05-iteration-log.md)
> **Decisions referenced:** D-040, D-041, D-042, D-043
> **Round 4 changes:** created

> **Design stage.** This feature is specified but **not yet built or tested**. Commands and screens below describe the intended behavior.

---

## 1. What it is

During a drill, Faultline can show you what **[K8sGPT](https://github.com/k8sgpt-ai/k8sgpt)**, an open-source Kubernetes diagnostic tool (CNCF Sandbox), finds in the shop's namespace.

- K8sGPT's **analyzers** read Kubernetes resources and events and report problems such as crash loops, image pull failures, pending pods or unbound volumes. This part is deterministic: it involves no AI.
- Optionally, an **LLM** (a local model by default) writes an explanation of each finding.

Think of it as a tool your team installed. It is sometimes useful and sometimes wrong. It cannot see everything.

## 2. What it is not

- **It is not the answer.** It shows *possible causes*, never a confirmed root cause.
- **It does not act.** It cannot restart, scale, roll back or edit anything. You do the fix.
- **It is not a hint.** Faultline's hints (`faultline hint`) are written by the trainer and teach method. AI Diagnostics is tool output, shown as-is.
- **"No findings" does not mean "healthy".** Analyzers see broken *resources*. Customers feel broken *journeys*. A system can fail customers while every pod is Running and Ready.

## 3. Reading the dashboard

Open **Grafana → AI Diagnostics** (also linked from the Impact Board).

| Label | Meaning | How much to trust it |
|---|---|---|
| **Fact** | A value Faultline measured (restart count, alert value, error rate, rollout revision) | Data. Check the query if in doubt. |
| **Analyzer finding** | K8sGPT analyzer output, e.g. a Pod's back-off message | Accurate about the *resource state*. Says nothing about *why*. |
| **AI explanation** | LLM text, with the backend and model shown | **Unverified.** It can be wrong, generic or risky. |
| **Link: linked / context / pre-existing** | Whether the resource is on a workload behind the paging journey, elsewhere in the shop, or was already there before the drill | `pre-existing` findings are usually noise |
| **Status** | Your verdict: `unverified` → `investigating` / `verified` / `rejected` | Yours |

## 4. Your actions (CLI)

Grafana is read-only, so you record your judgement with the CLI:

```bash
faultline diag                          # list findings for the active incident
faultline diag show <id>                # one finding with its evidence and references
faultline diag investigating <id>       # you're looking into it
faultline diag verify <id> "evidence"   # you confirmed it, with the evidence you used
faultline diag reject <id> "reason"     # you ruled it out, and why
faultline diag rerun                    # run diagnostics again (max once per 60 s)
```

Every action goes into the Incident Ledger and appears in your post-mortem under **"AI Diagnostics vs. what I found"**.

**Good habit:** before you `verify`, write down the evidence you checked yourself (logs, events, metrics, rollout history). Before you follow an AI suggestion, ask: *what would this change break?*

## 5. Configuration (operators)

Set in `infra/k8s/overlays/local/diagnostics.yaml`:

| Key | Default | Options |
|---|---|---|
| `diagnostics.enabled` | `true` | `false` turns everything off |
| `diagnostics.k8sgpt.version` | `v0.4.41` | pinned |
| `diagnostics.explain.backend` | `none` | `none` (analyzers only) · `ollama` (local LLM) · remote provider (opt-in) |
| `diagnostics.explain.model` | `qwen3:4b-instruct` | used with `ollama`, pinned by digest |
| `diagnostics.anonymize` | `true` | always forced on for remote providers |

**Local development, no paid API needed:**

```bash
make up                         # analyzers only (default)
make up DIAG_EXPLAIN=ollama     # + local LLM: needs ≥ 12 GB RAM for Docker
make up DIAG=off                # disable AI Diagnostics completely
make diag-calibrate             # run the calibration suite (only when no drill is active)
```

## 6. Calibration suite

`make diag-calibrate` creates a temporary namespace `diag-calibration` with a few deliberately broken workloads (a crash loop, a bad image, a missing Secret, and a wrong config key that Kubernetes can't see). It records exactly what K8sGPT reports for each, then deletes the namespace. Use it to learn what the tool can and cannot detect **before** you rely on it in a drill. It never pages and never touches the shop.

## 7. Security

- Read-only access to the `shop` namespace only. **No access to Secrets**, no `exec`, no write permissions.
- The default setup sends **no data off your laptop** (`none` or a local `ollama`).
- A remote LLM provider is opt-in, always anonymized, and its API key is stored in a Kubernetes Secret. It is never shown in Grafana, the CLI or logs.

## 8. Known limitations

- Analyzers report resource state, not application behavior: silent config fallbacks, connection-pool exhaustion and message loops are typically invisible to them.
- The AI explanation and its suggested steps come as one text. Faultline labels the whole text as unverified and does not split it.
- LLM output is non-deterministic: two runs may explain the same finding differently.
- A small local model gives more generic explanations than large hosted models.
- The calibration results apply to the pinned K8sGPT version only. They are re-measured on every upgrade.
