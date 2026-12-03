# Runbooks

**Audience:** the on-call engineer (you, during a drill). **Status:** draft (P1d)

Every page links to one of these. They describe **how to investigate**, the way a real team's runbooks do. They do not contain the answer to any drill, because real runbooks don't know what broke today either.

| Alert | Runbook |
|---|---|
| `CheckoutAvailabilityBurnFast` | [checkout-availability.md](checkout-availability.md) |
| `CheckoutLatencyBurnFast` | [checkout-latency.md](checkout-latency.md) |
| `BrowseAvailabilityBurnFast` | [browse-availability.md](browse-availability.md) |
| `OrderConfirmationDelayed` | [order-confirmation.md](order-confirmation.md) |
| `ShopJourneyUnreachable` | [journey-unreachable.md](journey-unreachable.md) |

## The first five minutes (every page)

1. **Acknowledge** the page, so others know someone owns it.
2. **Confirm customer impact** on the dashboard *Faultline / SLOs & customer impact*: which journey, how bad, since when. A page means customers are hurting *now* and it did not go away by itself.
3. **Ask "what changed?"** Most incidents follow a change: a deploy, a config change, a traffic change, new input data.
   - `kubectl -n shop rollout history deployment/<name>`
   - `kubectl -n shop get events --sort-by=.lastTimestamp | tail -30`
   - `kubectl -n shop get pods -o wide` (restarts, age, which version)
4. **Mitigate before you fix.** Stopping the customer pain (roll back, scale, disable) comes before finding the root cause. Write down what you did and when.
5. **Communicate.** A short status update every 15–30 minutes: impact, what you know, what you are doing next.

## Noise you will see on a normal day

Warnings are not pages. A warning on a dashboard is a clue at most, and sometimes just background noise. If it was already firing before the page started, it probably did not cause it. Check its history before you chase it.

## Useful views

| Where | What |
|---|---|
| Grafana → *Faultline / SLOs & customer impact* | Symptoms: what customers feel, against the page thresholds |
| Grafana → *Faultline / Shop overview* | Causes: per-route errors and latency, DB pool, payments, queue, restarts |
| `kubectl -n shop logs deploy/<name> --since=15m` | Logs (JSON, one line per request with `request_id`) |
| http://rabbitmq.localhost:8080 | Queues and consumers |
