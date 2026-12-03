# Runbook: CheckoutAvailabilityBurnFast

**Alert:** `CheckoutAvailabilityBurnFast` · **Severity:** page · **SLO-1:** 99.5 % of checkouts succeed

## What it means
More than 7.2 % of `POST /checkout` requests at the edge failed (5xx or 429) over both the last 5 and the last 30 minutes, with enough traffic for the number to be real. Customers are trying to pay and cannot.

Customer errors (other 4xx, such as a cart that does not exist) do not count. They are the customer's input, not the service's health.

## Check impact
- Dashboard *SLOs & customer impact*: checkout success, failed checkouts, sim-$ at risk.
- Is it **only checkout**, or also product pages? Only checkout points to something checkout uses that browsing does not.
- When exactly did it start, and has it been getting worse, better or staying flat?

## Investigate
1. **What changed?** Rollout history and events for every shop Deployment. A rollout that started just before the errors is the first suspect.
2. **Which status codes?** *Shop overview → Errors by route and status*. 502/503/504 from the edge with pods missing means no healthy backend. 500 from the api means the api itself failed the request.
3. **Is every pod failing, or some?** Compare pods: version (`kubectl -n shop get pods -o jsonpath='{range .items[*]}{.metadata.name}{"  "}{.spec.containers[0].image}{"\n"}{end}'`), restarts, error logs.
4. **Read the error.** `kubectl -n shop logs deploy/api --since=10m | grep -i error`. Follow one failing request by its `request_id`.
5. **Dependencies.** Checkout needs the database and the payment provider. *Shop overview → Payments* and *Database* panels: did one of them change behaviour when the errors started?

## Mitigate
- If a recent change lines up with the start: **roll it back** (`kubectl -n shop rollout undo deployment/<name>`) and watch checkout success recover.
- If a dependency is failing: reduce the damage (fail fast, stop retries that add load) while it recovers.
- Do not restart pods "to see if it helps" without a reason. It destroys evidence and rarely fixes the cause.

## Recovered when
Checkout success is back above 99.5 % on the 5-minute view and the alert resolved. Then look for the root cause if the mitigation was a rollback.
