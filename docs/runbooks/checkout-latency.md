# Runbook: CheckoutLatencyBurnFast

**Alert:** `CheckoutLatencyBurnFast` · **Severity:** page · **SLO-2:** 95 % of checkouts answer within 800 ms

## What it means
More than 20 % of checkouts took longer than 800 ms at the edge, or the customer gave up waiting (HTTP 499), over both the last 5 and the last 30 minutes. Slow checkouts lose sales, and customers who give up often try again, which adds load.

## Check impact
- Dashboard *SLOs & customer impact*: checkouts under 800 ms, and the 5 m / 30 m lines against the dashed threshold.
- Is checkout also **failing** (SLO-1)? Slow and failing together often means something is waiting on a limited resource until it times out.

## Investigate
1. **What changed?** Rollouts, config changes, a change in the traffic mix (*Traffic* row: more checkouts than usual?).
2. **Where is the time spent?** *Shop overview*: p95 duration by route. Then the parts of a checkout:
   - waiting for a **database connection** (pool in use, pool wait p95)
   - the **database** itself (long transactions, connections by state)
   - the **payment provider** (payment call p95)
3. **Saturation.** A full pool, full queues or CPU throttling make every request wait. Which resource is at its limit, and since when?
4. **Logs.** Slow requests are logged with their `duration_ms`. Look for errors that appear together with the slowness.

## Mitigate
- Roll back a change that lines up with the start.
- Relieve the resource that is saturated. Before scaling anything, check that the extra capacity does not depend on the same limited resource.

## Recovered when
More than 95 % of checkouts are under 800 ms again on the 5-minute view and the alert resolved.
