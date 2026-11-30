---
name: faultline-docs-sync
description: Use after ANY change to the Faultline project (code, config, manifests, scenarios, decisions, phase progress) to update the root README and the right docs before committing. Also use when Esther asks to update Faultline documentation.
---

# Keep Faultline's README and docs in sync

Run this every time something in the repo changes, before the commit. Docs are the source of truth (01 §6.3 rule 4: "docs before code").

## 1. Find what changed
`git status` and `git diff`. Classify each change by the folder it touches.

## 2. Update the right place

| Change | Update |
|---|---|
| A phase moved forward (P0…P5) | Root `README.md` → "Project status" table. Mark ✅ only when the phase's **exit criterion** (01 §6.4) was actually met and checked. |
| New or changed component (`app/`, `faults/`, `incident/`, `monitoring/`, `infra/`, `load-tests/`) | That folder's `README.md`, using the template in 04 §2.1 (Purpose, Interfaces, Configuration, How to run & test, Failure modes, Related decisions). Create it if missing. |
| New `make` target or setup step | Root `README.md` quickstart / prerequisites, and `docs/guides/setup-*.md` |
| A decision was made or reversed | `docs/05-iteration-log.md`: new D-entry (next free D-NNN), never delete an old one; supersede it. Then apply it to the affected doc and bump that doc's header (version, round, date, "Round N changes" line). |
| New doc or folder under `docs/` | `docs/README.md` index table |
| An assumption (A-NN) was validated or a risk (R-NN) changed | 05 §7 / §8 |
| New scenario files | Spoiler banner at the top (04 §5). Learner docs must never link to them. |

## 3. Rules
- **Honesty:** the README describes only what exists and was run. Planned things say "Planned". No "tested locally" wording. Never claim a phase is done without its exit criterion.
- English in all repo docs (Q-10). Answer Esther in Hebrew.
- Keep the header block format from 04 §4 on every doc in `docs/`.
- Commit docs in the **same commit** as the change they describe.
