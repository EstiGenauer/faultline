# Faultline Documentation Index

> **Status:** Living · **Version:** v0.2 · **Round:** 9 · **Date:** 2026-12-02
> **Related:** [01](01-vision-and-prod-feel.md) · [02](02-architecture.md) · [03](03-scenarios-and-oncall-flow.md) · [04](04-repo-and-docs-structure.md) · [05](05-iteration-log.md)
> **Decisions referenced:** D-037, D-039

| Doc | Audience | Answers |
|---|---|---|
| [01-vision-and-prod-feel.md](01-vision-and-prod-feel.md) | Everyone | Why Faultline exists, what "real prod feeling" means, scope |
| [02-architecture.md](02-architecture.md) | Builders / reviewers | How it's built, isolation, runtime, cloud guardrails |
| [03-scenarios-and-oncall-flow.md](03-scenarios-and-oncall-flow.md) | ⚠️ **Maintainers only (spoilers)** | Drill lifecycle, SLOs, alerts, scenario specs, signals, reliability gate |
| [04-repo-and-docs-structure.md](04-repo-and-docs-structure.md) | Builders / contributors | Where everything lives and who owns it |
| [05-iteration-log.md](05-iteration-log.md) | Everyone | Every decision, what changed, why, open questions |
| [guides/ai-diagnostics.md](guides/ai-diagnostics.md) | Learners + operators | What AI Diagnostics is and how to judge its findings |
| [runbooks/](runbooks/README.md) | Learners (on call) | How to investigate each page. Generic, never a scenario answer |

Folders still to be created as phases land: `adr/`, `scenarios/`, `postmortems/examples/`, `diagrams/`, more `guides/` (see [04 §1](04-repo-and-docs-structure.md)).

**Reading paths**
- *Interviewer / reviewer:* [root README](../README.md) → 01 → 02 → 05
- *Contributor:* 01 → 02 → 04 → 05 → component READMEs → 03
