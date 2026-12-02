# api image versions

> ⚠️ **Spoilers:** want the real experience? Don't open `faults/`, `app/api/VERSIONS.md` or `docs/03-*` before your drill.

Maintainer-facing (04 §5, D-037). Each tag is an immutable release (D-050). Scenario versions with intentional bugs are added here when their scenario is built.

| Tag | Status | Behaviour |
|---|---|---|
| `1.7.2` | Built (P1a), rebuilt once in P1b before release (D-053) | Baseline, no known bugs. Reads `PAYMENT_URL`. DB pool `DB_POOL_SIZE`, no overflow. Publishes `order.confirm` when `AMQP_URL` is set. |
| `1.7.3` | Planned (S2, P3) | See 03 S2 |
| `1.8.0` | Planned (S1, P2) | See 03 S1 |

## worker

| Tag | Status | Behaviour |
|---|---|---|
| `1.4.0` | Built (P1b) | Baseline. `prefetch=1`; **every processing error is nacked with `requeue=true`**, so a message that can never be processed loops forever. This is the dormant flaw S3 exposes (D-052); together with the queue's `x-delivery-limit: -1` (D-051) nothing ever removes it. Idempotent confirmation. The code comments stay neutral on purpose: the image is readable with `kubectl exec` during a drill. |
