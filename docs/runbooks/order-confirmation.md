# Runbook: OrderConfirmationDelayed

**Alert:** `OrderConfirmationDelayed` · **Severity:** page · **SLO-3:** 99 % of paid orders are confirmed within 2 minutes

## What it means
Customers paid, but their order confirmation did not arrive in time, and at least one customer has been waiting more than 5 minutes. The numbers come straight from the orders table, so they are true even if the components that confirm orders report nothing.

At night, when there are too few orders for a percentage, the alert fires on the age of the oldest waiting order alone.

## How confirmation works
`POST /checkout` marks the order paid and publishes a message to RabbitMQ (queue `order.confirm`). Workers consume the messages, send the confirmation email (email-sim) and mark the order confirmed.

## Investigate
1. **Is the work arriving?** Messages published by the api (*Shop overview*), queue depth in RabbitMQ (http://rabbitmq.localhost:8080 or the *Queue* panels).
2. **Is the work being done?** Consumers connected to the queue, worker pods Ready, messages processed per second, unacked messages.
3. **Is the work succeeding?** Worker logs (`kubectl -n shop logs deploy/worker --since=10m`), failed messages, redeliveries per second.
4. **Downstream.** The email provider and the database are part of every confirmation.
5. **What changed?** Rollouts, config, recent events.

## Mitigate
Get confirmations flowing again for the customers who are waiting, without losing any order. Before you change anything in a queue, write down what you change and why.

## Recovered when
The oldest waiting order is younger than 2 minutes, the late share is back under 1 %, and the alert resolved.
