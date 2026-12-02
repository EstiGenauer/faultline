# api image versions

> ⚠️ **Spoilers:** want the real experience? Don't open `faults/`, `app/api/VERSIONS.md` or `docs/03-*` before your drill.

Maintainer-facing (04 §5, D-037). Each tag is an immutable release (D-050). Scenario versions with intentional bugs are added here when their scenario is built.

| Tag | Status | Behaviour |
|---|---|---|
| `1.7.2` | Built (P1a) | Baseline, no known bugs. Reads `PAYMENT_URL`. DB pool `DB_POOL_SIZE`, no overflow. |
| `1.7.3` | Planned (S2, P3) | See 03 S2 |
| `1.8.0` | Planned (S1, P2) | See 03 S1 |
