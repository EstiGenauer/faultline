# Runbook: BrowseAvailabilityBurnFast

**Alert:** `BrowseAvailabilityBurnFast` · **Severity:** page · **SLO-4:** 99.9 % of product page requests succeed

## What it means
More than 1.44 % of `GET /products…` requests at the edge failed (5xx or 429) over both the last 5 and the last 30 minutes. Customers cannot see the catalogue, so they cannot start a purchase either.

404s (old product links) do not count.

## Investigate
1. **Is it everything or only browse?** If checkout fails too, think shared: the api pods, the database, the edge.
2. **What changed?** Rollout history and recent events.
3. **Pods.** Are all api pods Ready? Any restarts or OOMKilled? `kubectl -n shop describe pod <name>` shows the last state.
4. **Database.** Product pages read from PostgreSQL. Is it up (`PostgresDown`), are connections exhausted?
5. **Logs** of the failing requests, by `request_id`.

## Mitigate
Roll back a change that lines up with the start, or restore the failed dependency. Capture evidence (logs, `describe`) before restarting anything.

## Recovered when
Product page success is above 99.9 % on the 5-minute view and the alert resolved.
