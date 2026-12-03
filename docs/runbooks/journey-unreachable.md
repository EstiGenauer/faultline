# Runbook: ShopJourneyUnreachable

**Alert:** `ShopJourneyUnreachable{journey=checkout|browse}` · **Severity:** page

## What it means
There are too few customers right now for error percentages to mean anything (a quiet hour), **and** the synthetic probe for this journey has been failing for 3 minutes. The probe goes through the same edge as customers, every 15 seconds. When it keeps failing, the next real customer will fail too.

## Investigate
1. **Reproduce like a customer:** `curl -i http://shop.localhost:8080/products?limit=1` (browse). For checkout, `POST /checkout` with a cart id that does not exist must answer `404 CartNotFound`. Anything else (5xx, timeout) means checkout is broken.
2. **Edge → Service → Pods:** `kubectl -n shop get ingressroute`, `kubectl -n shop get endpoints api`, `kubectl -n shop get pods`. No ready endpoints means nothing can answer.
3. **What changed?** Rollouts and events, exactly as for the burn-rate pages.

## Mitigate and recover
As for [checkout availability](checkout-availability.md) or [browse availability](browse-availability.md). Recovered when the probe has succeeded for 3 minutes and the alert resolved.
