# 03 — Scenario-as-Code, On-Call Flow & MVP Scenarios

> **Status:** Review · **Version:** v0.5 · **Round:** 9 · **Date:** 2026-12-02
> **Related:** [01-vision](01-vision-and-prod-feel.md) · [02-architecture](02-architecture.md) · [05-iteration-log](05-iteration-log.md)
> **Decisions referenced:** D-005, D-006, D-007, D-008, D-011, D-013, D-015, D-022, D-023, D-025 … D-032 (Locked), D-033, D-034, D-035, D-038 (Locked), D-040, D-041, D-043
> **Round 2 changes:** §2 pre-flight now includes alerting-pipeline validation · §2.3 Recovery standard (3 mandatory proofs) · §3 schema enforces the 6-Question Standard + `answer_terms` · §4 all scenarios rewritten to the 6-Question Standard · §6 hints rule rewritten (strategy only; no in-drill walkthrough) · §8 new signal `mitigation-reverted`
> **Round 3 changes (Architecture Review):** §1 SLIs measured at the edge / DB · §1.2 page table · **§1.4 exact SLI math and page-rule expressions** (A2, A3) · §2.1 escalation from `PAGED` and `ACKED` (D-038) · §2.2 pre-flight timer origin (S2b) · §3 YAML timing and pool budget · S1 payments-only (S1) · S2 connection budget + timing (S2a, S2b) · S3 page semantics, precise R2 / R3, DLQ metadata, rewritten hint L1 (A2, S3, H1) · §6.4 escalation rules · §8 `mitigation-reverted` rule (C4) · §9 new reliability checks
> **Round 4 changes (AI Diagnostics):** **§4.4 diagnostics expectations per scenario + calibration suite A/B/C** (D-040, D-043) · **§6.5 AI Diagnostics is not a hint** (D-041) · §9 four diagnostics checks · §11 Q-13, Q-15

> **Round 9 changes (P1d):** §1.4 router selectors are regexes (D-048 verified); live rules and tests in `monitoring/` (D-057, D-058); §5 report runs ~45 s (D-061)

> ⚠️ **SPOILER WARNING.** This document is **maintainer-facing**. It contains the root causes and solutions. Learners should read only the learner briefs in `docs/scenarios/` (see 04).

---

## 1. SLOs: what "broken" means

Paging is based **only on sustained SLO burn (symptoms customers feel)**. Cause-level signals (CPU, pool usage, queue depth) are `warning` at most and never page (D-007, D-025). The full alerting-integrity rules are in 02 §4.2–§4.5.

| SLO | Objective | SLI |
|---|---|---|
| **SLO-1 Checkout availability** | 99.5 % | Edge router `shop-checkout` (`POST /checkout`): bad = 5xx + 429, valid = all except other 4xx (§1.4) |
| **SLO-2 Checkout latency** | 95 % of checkouts < 800 ms | Edge router `shop-checkout` histogram: good = 2xx/3xx ≤ 0.8 s, valid = 2xx/3xx + 499 (§1.4) |
| **SLO-3 Order confirmation freshness** | 99 % of paid orders confirmed < 2 min | DB-sourced: late paid orders / paid orders (`faultline_orders_*` via `postgres_exporter`), plus oldest-unconfirmed age (§1.4) |
| **SLO-4 Browse availability** | 99.9 % | Edge router `shop-browse` (`GET /products*`): bad = 5xx + 429, valid = all except other 4xx (§1.4) |

Page SLIs are measured **where the customer is** (the edge) or **where the truth is** (the orders table), never inside the pods that may be failing (02 §2.1, D-033). App-level metrics stay available for diagnosis.

### 1.1 Drill-time compression (D-022)

Real burn-rate alerts use 1 h / 6 h windows. A drill lasts ≤ 60 min, so Faultline uses **compressed windows** (fast burn: 5 m **and** 30 m, `for: 2m`). Compression keeps every sustained-symptom requirement of 02 §4.3. Only the window lengths shrink.

> **Trade-off:** Compressed windows react faster but are noisier than production rules. The docs and the debrief say this explicitly, and the production-grade equivalent rule appears next to each drill rule in `monitoring/` as a teaching comment.

### 1.2 Page-level alerts (MVP), all `domain=shop`

| Alert | Fires when (illustrative) | Runbook |
|---|---|---|
| `CheckoutAvailabilityBurnFast` | SLO-1 bad ratio > 14.4 × budget (7.2 %) over 5 m **and** 30 m, `for: 2m`, traffic guard | `runbooks/checkout-availability.md` |
| `CheckoutLatencyBurnFast` | SLO-2 bad ratio > 4 × budget (20 %) over 5 m **and** 30 m, `for: 2m`, traffic guard | `runbooks/checkout-latency.md` |
| `OrderConfirmationDelayed` | SLO-3 late ratio > 14.4 × budget (14.4 %) over 5 m **and** 30 m, `for: 2m`, traffic guard, **and** oldest unconfirmed paid order > 5 min (supporting condition). Low-traffic branch: age > 5 min alone (§1.4). | `runbooks/order-confirmation.md` |
| `BrowseAvailabilityBurnFast` | SLO-4 bad ratio > 14.4 × budget (1.44 %) over 5 m **and** 30 m on router `shop-browse`, `for: 2m`, traffic guard | `runbooks/browse-availability.md` |
| `ShopJourneyUnreachable` | `SLILowTraffic` active for the journey **and** its synthetic probe failing (02 §4.3.1) | `runbooks/journey-unreachable.md` |

**Not learner pages:** `SLIMissing` (telemetry absent or stale for 3 m) is **`domain=platform`**. It pauses the drill instead of paging (02 §4.3.1, §4.4). `SLILowTraffic` is `info` and only suppresses the burn-rate page.

**Warning-level (examples):** `PostgresSlowQueries`, `DBPoolSaturationHigh`, `QueueRedeliveryRateHigh`, `PodRestartsHigh`, `PaymentsSimLatencyElevated`, `CertificateExpiresSoon` (always-on noise, see §5).

> **Runbooks are generic, not scenario answers.** They say *how to investigate checkout availability*, not *"it's the env var"*. This matches real life. Runbooks follow the same strategy-only rule as hints (§6).

### 1.3 Customer impact metrics (Impact Board)

| Metric | Meaning | Source |
|---|---|---|
| `sim_failed_checkouts_total` | Checkouts that failed or timed out | api |
| `sim_customers_affected` | Distinct simulated customer IDs with ≥ 1 failed journey in the last 15 min | api / k6 customer IDs |
| `sim_revenue_at_risk` (sim-$) | failed checkouts × cart value | recording rule |
| `sim_unconfirmed_orders` | Paid but unconfirmed | worker / DB |
| `sim_duplicate_payment_attempts_total` | Customers who retried payment after no confirmation | k6 behavior + api |
| Error budget remaining | per SLO | recording rules |

**Realistic customer behavior (in k6):** customers **retry** failed checkouts (with jitter, max 2) and abandon after slow responses (> 3 s). Retries *amplify load during incidents*, as in real life. The k6 hard caps still apply (02 §3.3).

### 1.4 SLI math and page-rule expressions (A2, A3, D-033)

#### Response classification (edge SLIs)

| Edge response | SLO-1 / SLO-4 availability | SLO-2 latency |
|---|---|---|
| 2xx / 3xx | valid, **good** | valid; **good iff duration ≤ 0.8 s**, bad otherwise |
| 4xx client errors (400, 401, 404, 409, 422 …) | **excluded** (customer input, not service health) | **excluded** |
| 429 Too Many Requests | valid, **bad** (the service refused a customer) | excluded |
| 499 Client Closed Request (customer gave up, e.g. k6 abandon after 3 s) | excluded | valid, **bad** (a slow request the customer abandoned) |
| 5xx (including edge 502 / 503 / 504 when pods are down) | valid, **bad** | **excluded** (counted by SLO-1) |

**Why each failure counts in exactly one SLO:** S1's fast 5xx must not also fire the latency page, and slow 5xx are availability's job. **Risk accepted:** if slow requests turn into timeouts, the latency ratio improves. SLO-1 catches that, and the S2 bots assert that both pages fire.

**Why 499 counts against latency:** without it, the requests customers abandon for being slow would vanish from the SLI. That is the opposite of what the SLI must show.

#### SLO-2 exact computation (`95 % of checkouts < 800 ms`)

The 800 ms edge is an **exact histogram bucket** (`le="0.8"`, custom Traefik buckets, 02 §2.1). Faultline counts bucket events and never uses `histogram_quantile` for SLIs, because quantiles are estimates.

```yaml
# recording rules (W ∈ {5m, 30m}); R = router=~"shop-shop-checkout-.*@kubernetescrd" (D-048: Traefik adds <namespace>- and -<hash>)
# Live rules: monitoring/prometheus/rules/recording-sli.yaml (valid counts there have no "or vector(0)", D-058)
- record: sli:checkout_latency_valid:increaseW
  expr: sum(increase(traefik_router_request_duration_seconds_count{R, code=~"[23]..|499"}[W]))
- record: sli:checkout_latency_good:increaseW
  expr: sum(increase(traefik_router_request_duration_seconds_bucket{R, code=~"[23]..", le="0.8"}[W]))
- record: sli:checkout_latency_bad:ratioW
  expr: 1 - (sli:checkout_latency_good:increaseW / sli:checkout_latency_valid:increaseW)

# page
- alert: CheckoutLatencyBurnFast
  expr: |
        sli:checkout_latency_bad:ratio5m  > (4 * 0.05)
    and sli:checkout_latency_bad:ratio30m > (4 * 0.05)
    and sli:checkout_latency_valid:increase5m  >= 150
    and sli:checkout_latency_valid:increase30m >= 900
  for: 2m
  labels: { severity: page, domain: shop, slo: SLO-2 }
```

**Low observation counts:** below the guard (fewer than 150 valid events in 5 m, or 900 in 30 m) the `and` clauses return no series, so the rule **does not evaluate**. `SLILowTraffic` fires instead (02 §4.3.1). A zero denominator produces no ratio series (NaN is dropped), never a false "0 % bad". **R1 uses the same guard:** an R1 window only counts while the guard is met. Thin data never proves recovery.

**Why factor 4, not 14.4:** with a 5 % budget, 14.4 × would need > 72 % of checkouts to be slow before paging. Factor 4 (20 % slow) still demands sustained, broad pain. It fills the 30 m window after about 6 min of fully slow checkouts.

#### SLO-1 and SLO-4 expressions

```yaml
# R = router=~"shop-shop-checkout-.*@kubernetescrd"  (IngressRoute match: Method(`POST`) && Path(`/checkout`))
- record: sli:checkout_avail_bad:ratioW
  expr: |
    sum(increase(traefik_router_requests_total{R, code=~"5..|429"}[W]))
    / sum(increase(traefik_router_requests_total{R, code=~"[23]..|5..|429"}[W]))
- alert: CheckoutAvailabilityBurnFast
  expr: |
        sli:checkout_avail_bad:ratio5m  > (14.4 * 0.005)
    and sli:checkout_avail_bad:ratio30m > (14.4 * 0.005)
    and sli:checkout_avail_valid:increase5m  >= 150
    and sli:checkout_avail_valid:increase30m >= 900
  for: 2m
  labels: { severity: page, domain: shop, slo: SLO-1 }

# B = router=~"shop-shop-browse-.*@kubernetescrd"  (IngressRoute match: Method(`GET`) && PathPrefix(`/products`))
# Probe traffic (header X-Faultline-Probe) is matched first by the higher-priority router shop-probe, so it never reaches B.
- record: sli:browse_avail_bad:ratioW
  expr: |
    sum(increase(traefik_router_requests_total{B, code=~"5..|429"}[W]))
    / sum(increase(traefik_router_requests_total{B, code=~"[23]..|5..|429"}[W]))
- alert: BrowseAvailabilityBurnFast
  expr: |
        sli:browse_avail_bad:ratio5m  > (14.4 * 0.001)
    and sli:browse_avail_bad:ratio30m > (14.4 * 0.001)
    and sli:browse_avail_valid:increase5m  >= 600
    and sli:browse_avail_valid:increase30m >= 3600
  for: 2m
  labels: { severity: page, domain: shop, slo: SLO-4 }
```

*(`sli:*_valid:increaseW` = the denominator above, recorded separately.)*

#### SLO-3 `OrderConfirmationDelayed` (D-025 semantics, no exception)

**SLI source:** `postgres_exporter` custom query on the orders table (scrape 30 s). It is independent of the worker, so a stuck or crash-looping worker cannot hide its own failure.

```sql
SELECT
  count(*) FILTER (WHERE paid_at IS NOT NULL)                                  AS faultline_orders_paid_total,
  count(*) FILTER (WHERE paid_at IS NOT NULL AND (
        (confirmed_at IS NOT NULL AND confirmed_at - paid_at > interval '120 s')
     OR (confirmed_at IS NULL     AND now()        - paid_at > interval '120 s'))) AS faultline_orders_late_total,
  coalesce(extract(epoch FROM now() - min(paid_at)
           FILTER (WHERE paid_at IS NOT NULL AND confirmed_at IS NULL)), 0)     AS faultline_orders_oldest_unconfirmed_age_seconds
FROM orders;
```

Both counts are **monotonic**: orders are never deleted during a drill, and an order that has become late stays late. `make reset` resets them, and `increase()` handles counter resets.

```yaml
- record: sli:order_late:ratioW
  expr: sum(increase(faultline_orders_late_total[W])) / sum(increase(faultline_orders_paid_total[W]))
- alert: OrderConfirmationDelayed
  expr: |
    (
          sli:order_late:ratio5m  > (14.4 * 0.01)
      and sli:order_late:ratio30m > (14.4 * 0.01)
      and sum(increase(faultline_orders_paid_total[5m]))  >= 20
      and sum(increase(faultline_orders_paid_total[30m])) >= 120
      and max(faultline_orders_oldest_unconfirmed_age_seconds) > 300      # supporting condition
    )
    or
    (                                                                      # low-traffic branch
          sum(increase(faultline_orders_paid_total[5m])) < 20
      and max(faultline_orders_oldest_unconfirmed_age_seconds) > 300
    )
  for: 2m
  labels: { severity: page, domain: shop, slo: SLO-3 }
```

| Design point | Why |
|---|---|
| Multi-window **AND** + `for: 2m` + guard, exactly as D-025 | No exception to D-025 is needed. S3 pages through the same semantics as the HTTP SLOs. |
| **Oldest-age > 5 min as a supporting condition** | Burn rate alone could page on a short burst of slightly late orders. Age proves that someone is waiting *right now*. |
| **Low-traffic branch uses age alone** | Age is a `max`, not a ratio, so it stays statistically valid with a single order. A customer waiting > 5 min is a user-facing symptom at any traffic level. This plays the same role the synthetic probe plays for HTTP routes (02 §4.3.1). |
| **Known lag** | An order becomes "late" only 120 s after payment, so the late ratio trails real impact by 2 min. This is included in S3's pre-flight timing budget. |

#### Per-SLO parameters (calibrate in P1 against the measured baseline)

| SLO | Budget | Drill burn factor | Page threshold | Guard (5 m / 30 m) |
|---|---|---|---|---|
| SLO-1 | 0.5 % | 14.4 | 7.2 % | ≥ 150 / ≥ 900 valid checkouts |
| SLO-2 | 5 % | 4 | 20 % | ≥ 150 / ≥ 900 valid checkouts |
| SLO-3 | 1 % | 14.4 | 14.4 % + age > 300 s | ≥ 20 / ≥ 120 paid orders (else the age-only branch) |
| SLO-4 | 0.1 % | 14.4 | 1.44 % | ≥ 600 / ≥ 3600 valid browse requests |

---

## 2. The drill lifecycle

### 2.1 State machine

```
IDLE
  │ faultline drill arm <scenario> [--seed]
  ▼
BASELINE_CHECK ──fail──► REFUSED (failing check named; "run make reset")
  │ PF-1..PF-7 pass: scrape, rules, Watchdog, end-to-end probe,
  │ notifications, logs, clean slate (02 §4.5)
  ▼
ARMED (random wait 2–15 min, seeded; learner sees normal prod)
  ▼
INJECTING ──step error──► REVERTING ► INVALID (scenario bug)
  │ fault lease written BEFORE each step (02 §7.2)
  ▼
PREFLIGHT ──expected alert not FIRING at the pager within preflight.timeout──► REVERTING ► INVALID (scenario bug)
  │ timer starts when the last inject step's lease is ACTIVE (§2.2)
  │ expected page alert FIRING at the pager; noise budget OK
  ▼
PAGED  (pager notifies the learner; T0 starts; stakeholder script starts; incident_id = drill_id)
  │ faultline ack                                  │ faultline escalate (counts as ack)
  ▼                                                ▼
ACKED ──────────faultline escalate─────────────► ESCALATED (senior handover unlocked, §6.4)
  │ faultline mitigated "<what I did>"             │ faultline mitigated "<what I did>"
  ▼                                                ▼
VERIFYING ──fail──► back to ACKED or ESCALATED, whichever it came from
  │                 (verifier says which proof failed, not why)
  │ Recovery proofs R1 + R2 + R3 pass (§2.3), same proofs whether escalated or not
  ▼
RESOLVED (impact stops; Debrief dashboard + walkthrough unlocked)
  ▼
POSTMORTEM (draft generated; learner fills sections)
  ▼
CLOSED (ledger sealed: hash chain finalized)

Any state ──platform alert (domain=platform)──► PAUSED ──recovered < 5 min──► previous state
                                                       └─not recovered──► REVERTING ► INVALID (platform)
Any state ──abort / 60-min timeout──► REVERTING ► ABORTED | TIMED_OUT (walkthrough unlocked)
```

### 2.2 Stage-by-stage

| # | Stage | What happens | Edge cases & guardrails |
|---|---|---|---|
| 1 | **Baseline health check** | **Alerting-pipeline pre-flight PF-1…PF-7** (02 §4.5): scrape and rule health, Watchdog heartbeat, end-to-end synthetic probe, notification health, log canary, clean slate. Shop versions = baseline. | Any failure → **REFUSED**, naming the failing check. You cannot learn from a fault on top of an unknown fault, or with a broken pager. |
| 2 | **Fault injection** | The injector writes a fault lease, then runs `inject` steps through realistic channels | Partial failure → revert the completed steps → INVALID |
| 3 | **Pre-flight alert check** | **Time origin:** `inject[].at` offsets count from **T_inject** (entry into INJECTING). The `preflight.timeout` timer starts when the **last inject step's lease reaches ACTIVE**. The check passes when the *expected page alert arrives at the pager as FIRING* (which also proves end-to-end delivery) and the noise budget holds. The pager then delivers it to the learner → PAGED. **Budget rule (CI-enforced):** `preflight.timeout ≥ ramp_max + long_window_fill + for + notify (PF-4a, 1.5 m) + margin`. | Alert never fires → INVALID + scenario bug. The learner never hunts a ghost. The only random delay before a fault is the drill-level ARMED wait (D-018). Scenarios do not add a second one. |
| 4 | **Live alert fires** | Alertmanager → pager → `faultline watch` (+ optional chat webhook). T0 = page time. Re-notifications and further alerts attach to the same incident (02 §7.3). | No ack within 5 min → signal `slow-ack` + a stakeholder ping |
| 5 | **Investigation** | Learner uses Grafana (dashboards + Explore), Loki, `kubectl`, RabbitMQ UI. Every mutation is recorded from the audit log. | Strategy hints unlock over time (§6). Watchdog is monitored continuously. A platform failure → PAUSED. |
| 6 | **Stakeholder status update** | First update ≤ 10 min after ack, then every 15 min (§7) | Missing → escalation messages + signal |
| 7 | **Mitigation / rollback** | Learner acts and declares `faultline mitigated "…"` (idempotent, 02 §7.3) | Any valid mitigation counts (outcome-based) |
| 8 | **Recovery verification** | Proofs **R1 + R2 + R3** (§2.3) | A blind restart **cannot** pass, because R3 checks the trigger itself |
| 9 | **Blameless post-mortem** | The controller generates a draft (timeline, metrics, signals). The learner fills in analysis. | "Complete" only when the required sections are filled (§10) |

### 2.3 Recovery standard: three mandatory proofs (D-008, D-031)

A drill is **resolved only when all three proofs pass**. None of them can be replaced by another.

| Proof | Definition | Why it exists |
|---|---|---|
| **R1 Sustained SLO window** | All SLOs affected by the scenario meet their objective continuously for the scenario's window (default 5 min). Any refire of a page alert resets R1. | A momentary green is not recovery |
| **R2 Controlled traffic re-test** | The verifier applies a **defined, capped** load profile that exercises the failing journey (scenario-specific: checkout burst, campaign mix, order burst). R1 must hold *during* it. | Problems that come back under load are caught |
| **R3 Original fault condition cleared** | A **direct check on the trigger itself** (not on symptoms) shows it is gone or neutralized: for example "no running pod resolves payments to localhost", "the leaking code path is not reachable", "the poison message is out of the main queue and not lost". | **This is what makes a blind container restart fail deterministically.** A restart leaves the trigger in place, so R3 fails no matter how good the graphs look for a few minutes. |

**Additional principles:**
1. **Outcome, not action.** We check *system state*, not which command was typed. Rollback and fix-forward both pass if R1–R3 hold.
2. **Tiered outcomes (D-023):** **Mitigated** = R1 + R2 + R3 (required). **Hardened** = the durable fix also survives a *re-trigger* (optional, recorded in the post-mortem).
3. **Failure feedback names the proof, not the cause.** For example *"R3 not satisfied: original fault condition still present."* It does not say "your pool still leaks". The feedback follows the hints rule (§6).
4. **Anti-path proof:** For every scenario, CI proves that a blind restart fails at least R3 (§9).

---

## 3. Scenario-as-Code format

One directory per scenario: `faults/scenarios/<id>/` (see 04). The schema (`_schema/scenario.schema.json`) **requires** the six-question block and fails CI if any field is missing or empty (D-031).

```yaml
# faults/scenarios/s2-pool-exhaustion/scenario.yaml  (illustrative schema v0.2)
apiVersion: faultline/v0.2
id: s2-pool-exhaustion
title: "Checkout slowing to a crawl"
learner_brief: docs/scenarios/s2.md          # spoiler-free brief
difficulty: 2
timebox_minutes: 60

# ── 6-Question Standard (required, human-readable, maintainer-only) ──────────
standard:
  trigger:    "Connection/transaction leak on the exception path of {{ leaky_route }} in api:1.7.3, activated by campaign traffic with many invalid codes."
  symptoms:   "Checkout latency SLO burn; then timeouts → 5xx; all DB-backed routes slow; CPU low everywhere."
  noise:      "Cheerful Marketing message; PaymentsSimLatencyElevated warning; no recent deploy; report-cron slow queries."
  diagnosis:  "Pool in_use == size on all pods + wait time rising; Postgres sessions idle-in-transaction with growing age; correlation with {{ leaky_route }} error rate; pool timeout log lines."
  mitigation: "Disable feature via feature-flags ConfigMap + restart, OR roll back to api:1.7.2 + restart."
  recovery:   "R1 SLO-1+SLO-2 for 5m; R2 campaign profile re-applied 8m; R3 leak path unreachable (flag off or non-leaky version) AND zero idle-in-transaction > 60s."

parameters:                                  # controlled randomness (seeded)
  leaky_route:   { choose: ["/coupons/validate", "/giftcards/redeem"] }
  leaky_feature: { derived_from: leaky_route, map: { "/coupons/validate": coupons_enabled, "/giftcards/redeem": giftcards_enabled } }
  pool_size:     { range: [6, 8] }            # connection budget: see S2 (D-035), CI-checked
  leak_probability: { range: [0.6, 0.9] }
  # no per-scenario start delay: the drill-level ARMED wait (2–15 min, D-018) is the only random delay

preconditions:
  baseline_versions: { api: "1.7.3", worker: "1.4.0" }
  slos_green_for: 2m
  pipeline_preflight: [PF-1, PF-2, PF-3, PF-4, PF-5, PF-6, PF-7]

inject:
  - id: campaign
    channel: traffic-profile                 # realistic channel (D-005)
    action: { profile: campaign-coupons, invalid_code_ratio: 0.35, duration: 45m }  # L1 source TTL
    revert: { profile: baseline }            # declarative desired state (02 §7.2)
    idempotency_key: "{{ drill_id }}:campaign"
    at: 0s                                   # offset from T_inject (entry into INJECTING)

preflight:
  expect_alert_firing: CheckoutLatencyBurnFast   # must arrive FIRING at the pager
  timeout: 15m                               # timer starts when the last inject lease is ACTIVE
  budget:                                    # CI fails if timeout < sum(budget)
    ramp_max: 4m                             # worst-case seed until the pool is full (measured nightly)
    long_window_fill: 6m                     # 30m window above 20 % bad
    for: 2m
    notify: 1.5m                             # PF-4a budget (02 §4.5)
    margin: 1.5m
  noise_budget: { unexpected_page_alerts: 0 }

noise:
  inherit_global: true
  extra:
    - { type: warning-alert, name: PaymentsSimLatencyElevated, at: "page+3m" }

stakeholders:
  - { at: "page+0m",  from: "Marketing (SIM)", msg: "FYI our big promo campaign went live a few minutes ago 🎉" }
  - { at: "page+6m",  from: "Product Manager (SIM)", msg: "Checkout feels really slow. Is this known?", unless: status_update_sent }
  - { at: "page+15m", from: "Product Manager (SIM)", msg: "Leadership is asking for an ETA.", unless: { status_update_since: 10m } }

hints:                                       # strategy only — see §6
  answer_terms: [pool, connection, leak, coupon, giftcard, "idle in transaction", max_connections, pgbouncer, "1.7.3", "1.7.2", flag, rollback]
  ladder:
    - { level: 1, unlock: "page+0m",  text: "Requests are slow, but nothing is busy. Slow-but-not-busy usually means waiting. What could requests be waiting for?" }
    - { level: 2, unlock: "page+5m",  text: "Follow one slow request through each layer it touches. At which hop does the time accumulate?" }
    - { level: 3, unlock: "page+10m", text: "Anything shared has a capacity. For each shared resource on that path, compare 'in use' with 'available', and look from both the consumer's and the provider's side." }

recovery:
  r1_sustained_slo: { slos: [SLO-1, SLO-2], window: 5m }
  r2_retest:        { channel: traffic-profile, action: { profile: campaign-coupons, invalid_code_ratio: 0.35, duration: 8m } }
  r3_trigger_cleared:
    any_of:
      - promql: 'feature_flag{name="{{ leaky_feature }}"} == 0'
      - promql: 'count(app_version_info{app="api", version="1.7.3"}) == 0'
    all_of:
      - sql: "select count(*) from pg_stat_activity where state='idle in transaction' and now()-xact_start > interval '60s'"
        expect: 0
  hardened: { retrigger: none_extra, note: "Hardened = non-leaky version deployed (not only flag off) + follow-up action item" }

learning_signals: [scale-during-pool-exhaustion, blind-restart, restart-declared-as-fix, mitigation-reverted, slow-ack, no-status-update]

debrief:
  walkthrough: debrief/s2-walkthrough.md     # unlocked only after RESOLVED / TIMED_OUT / ESCALATED
  questions:
    - "Why did adding replicas make things worse?"
    - "Which alert would have caught this before customers did?"
    - "What is the pool math for this deployment (replicas × pool_size vs max_connections)?"

cleanup: { revert_all: true, restore_db_snapshot: true }
```

**Schema rules (CI-enforced):**
- `standard.{trigger,symptoms,noise,diagnosis,mitigation,recovery}` are **all required and non-empty** (D-031).
- `recovery.r1_sustained_slo`, `recovery.r2_retest` and `recovery.r3_trigger_cleared` are **all required**. R3 must reference the trigger, not only SLO metrics.
- Every `inject` step **must** have a declarative `revert` and an `idempotency_key`.
- `hints.answer_terms` is required. The hint linter fails if any hint text contains an answer term (case-insensitive, including parameter variants) (§6.3).
- At most **3** in-drill hint levels. The walkthrough lives only in `debrief/`.
- `parameters` are resolved from the seed at `arm` time and stored in the ledger. The same seed gives the same drill.
- `inject[].at` is an offset from T_inject. Per-scenario random start delays are not allowed (the ARMED wait is the only one, D-035).
- `preflight.timeout ≥ sum(preflight.budget)`, and `preflight.budget.notify ≥` the PF-4a budget (D-035).
- Scenarios that set `pool_size` must pass the connection-budget check (S2, D-035).

---

## 4. MVP scenarios: the 6-Question Standard (D-006, D-031)

Each scenario answers exactly the six required questions, followed by its operational details.

| Question | Meaning |
|---|---|
| **1. Trigger** | The *actual* root cause: what really broke and how it got there |
| **2. Symptoms** | What the on-call engineer observes, in the order they'd usually see it |
| **3. Noise** | Misleading or unrelated signals, and how to rule each one out |
| **4. Diagnosis** | The evidence chain that **proves** the root cause (correlation + mechanism), not just suggests it |
| **5. Mitigation** | Safe actions available to the learner, plus tempting unsafe ones and why they fail |
| **6. Recovery** | Objective proof: **R1** sustained SLO window + **R2** controlled traffic re-test + **R3** original fault condition cleared. A blind restart never passes. |

Coverage: **S1** release/config (api) · **S2** database (api ↔ postgres) · **S3** async (queue ↔ worker).

---

### S1 — "Checkout is failing after a release" (bad release / config drift)

**Page:** `CheckoutAvailabilityBurnFast`

| Question | Specification |
|---|---|
| **1. Trigger** | CI (simulated `ci-bot`) rolls out `api:1.8.0`. That release renamed the payment setting `PAYMENT_URL` → `PAYMENTS_PROVIDER_URL`, but the ConfigMap shipped with it still has only the old key. The app silently falls back to the default `http://localhost:8081`, so every payment call gets *connection refused*. `/readyz` doesn't check the payment dependency, so pods stay Ready. *(MVP: the broken dependency is **always payments**. An `inventory` variant is deferred to post-MVP, D-035.)* |
| **2. Symptoms** | (a) Page on checkout availability. (b) Impact Board: failed checkouts and sim-$ at risk climbing, browsing fine. (c) **Overall** 5xx rate only ~10–15 %, because checkout is a fraction of traffic. (d) 5xx **only on `POST /checkout`**. (e) Errors *ramp* during the rolling update as pods flip. (f) All pods Running/Ready, 0 restarts. |
| **3. Noise** | (a) `PostgresSlowQueries` warning from the `report-cron` finance job, timed near the page. **Rule it out:** the slow queries are the report's, they recur every 15 min, and they existed before the incident. (b) Product Manager (SIM): *"Is the database down?"* **Rule it out:** browse routes using the same DB are healthy. (c) Baseline payments-sim 0.2 % errors. **Rule it out:** that rate is unchanged from before the incident. *(Parameter: red herring may instead be `PaymentsSimLatencyElevated`.)* |
| **4. Diagnosis** | Proof requires **correlation + mechanism**: (1) error onset aligns with the deploy annotation / `kubectl rollout history` revision change. (2) Errors only on the route that calls the payment dependency. (3) Logs: `payment client error: connection refused (http://localhost:8081/charge)`, so the target is wrong, not the provider down. (4) Comparing env/config between the old and new revision shows the expected key is missing in the new one (`kubectl describe` / `kubectl exec … env`). (5) Optional confirmation: payments-sim receives **no** requests from new pods. |
| **5. Mitigation** | **Safe:** (a) **Preferred: pinned rollback.** Find the last-good revision with `kubectl rollout history deployment/api`, then `kubectl rollout undo deployment/api --to-revision=<last-good>`. Repeating it fails loudly instead of flipping. The declarative `kubectl set image deployment/api api=api:1.7.2` is equally safe. (b) **Also valid:** fix forward by adding `PAYMENTS_PROVIDER_URL` to the ConfigMap, then a rolling restart. **Tempting but fails:** a restart only (new pods read the same bad config). Editing the payments-sim service (not broken). Scaling up (more broken pods). **Trap:** a plain `kubectl rollout undo` run **twice** flips back to `1.8.0` (02 §7.3 C4). `mitigation-reverted` is judged on the **resulting revision + SLO impact**, not on the command. |
| **6. Recovery** | **R1:** SLO-1 meets objective for 5 min. **R2:** checkout burst (2× baseline checkout rate, 3 min, capped) with SLO-1 holding. **R3 (trigger cleared):** every running api pod resolves the payment dependency to the real service (verified via the maintainer-only `/debug/deps` on a non-ingress port) **or** runs the pre-release revision. **Why a blind restart fails:** pods still run 1.8.0 with the missing key, so R3 fails and R1 also fails. **Hardened:** not applicable. The post-mortem must propose a deploy gate / post-deploy smoke test. |

| Operational details | |
|---|---|
| **Controlled randomness** | Rollout pacing (`minReadySeconds` 5–20 s; `maxSurge: 0` is fixed by the S2 connection budget) · deploy time (the ARMED wait) · red-herring choice. *The broken dependency is not randomized in MVP (payments only).* |
| **Pre-flight timing** | `preflight.timeout: 9m` ≥ rollout ≤ 1.5 m + long-window fill ≈ 2.5 m (30 m window above 7.2 %) + `for` 2 m + notify 1.5 m + margin 1.5 m |
| **Hints** (strategy only) | L1: *"A specific customer journey is failing. When exactly did it start, and what changed in the system around that moment?"* · L2: *"'Running' and 'Ready' only prove the process is alive. Find evidence of what the failing requests themselves experienced."* · L3: *"Compare the system as it is now with the last time it was known to be good. List every difference."* |
| **answer_terms** | rollback, undo, revision, set image, env, environment variable, PAYMENT_URL, PAYMENTS_PROVIDER_URL, payments-sim, ConfigMap, localhost, 8081, 1.8.0, 1.7.2 |
| **Post-MVP backlog** | `inventory` dependency variant (same mechanism, different route and answer terms). It needs its own golden-path and anti-path bots before it can be enabled (D-015). |
| **Learning signals** | `blind-restart` · `slow-ack` · `no-status-update` · `rollback-not-considered` · `mitigation-reverted` |
| **Debrief questions** | Why were all pods "healthy"? What should `/readyz` check, and what should `/livez` **never** check? What deploy gate would have stopped this? Why roll back first and debug second? |

---

### S2 — "Checkout slowing to a crawl" (connection-pool exhaustion)

**Page:** `CheckoutLatencyBurnFast` first, then `CheckoutAvailabilityBurnFast` attached to the **same incident** if unresolved (02 §7.3).

| Question | Specification |
|---|---|
| **1. Trigger** | `api:1.7.3` (already running at baseline, deployed *before* the drill) has a bug. When validation on `{{ leaky_route }}` fails (for example `CouponExpired`), the exception path skips returning the DB connection and leaves a transaction open. It stays dormant while invalid codes are rare. Marketing launches a campaign, many customers paste an expired code, and the leak accelerates until every pod's pool is full. **Connection budget (D-035):** usable = `max_connections` 40 − `superuser_reserved_connections` 3 = **37**. Baseline demand = 3 api replicas × `pool_size` + worker 4 + postgres-exporter 1 + report-cron 2 = **3 × `pool_size` + 7**. With `pool_size` ∈ [6, 8], demand is 25–31, which leaves **≥ 6 free connections at every seed** (for the learner's `psql` and the verifier's read-only role). The api runs with `maxSurge: 0, maxUnavailable: 1`, so a rollout or rollback never adds a 4th pool. Scaling up still exhausts Postgres: +1 replica at `pool_size` 8 (39 > 37), +2 at `pool_size` 6–7. |
| **2. Symptoms** | (a) Page on checkout latency. (b) Latency up on **all** DB-backed routes, not only the leaky one. (c) App CPU **low**, DB CPU **low**. (d) Later: timeouts at the 5 s pool timeout → 5xx → availability page. (e) Impact Board: abandonments and retries rising, and customer retries add more load. |
| **3. Noise** | (a) Marketing (SIM): *"Our big promo campaign went live 🎉"*. It is cheerful and looks irrelevant, but it is actually the context clue. (b) `PaymentsSimLatencyElevated` warning at page+3m. **Rule it out:** the payment call latency share is unchanged, and the time is spent before the payment call. (c) **No recent deploy annotation**, which invites *"it can't be a release"*. **Rule it out:** a release can carry a dormant bug. (d) `report-cron` slow queries. **Rule it out:** periodic, pre-existing. |
| **4. Diagnosis** | (1) `db_pool_in_use == db_pool_size` on **every** pod and `db_pool_wait_seconds` rising, so requests wait for a connection, not for the DB. (2) Postgres from its side: many sessions `idle in transaction` with steadily growing transaction age, so connections are held but unused, which means a leak and not load. (3) Logs: `QueuePool limit of size N overflow 0 reached, connection timed out`. (4) Correlation: leaked-session growth tracks the error rate on `{{ leaky_route }}` (rising `CouponExpired`-type warnings). (5) Mechanism confirmation: the leak rate drops to zero when that route stops receiving invalid codes. |
| **5. Mitigation** | **Safe:** (a) **Preferred, fastest:** disable the feature via the `feature-flags` ConfigMap, then restart to reclaim leaked connections. (b) Roll back to `api:1.7.2` (no leak), then restart. **Tempting but fails / harms:** **scaling the API up makes it worse.** Each new pod opens `pool_size` connections → Postgres hits `max_connections` → `FATAL: too many connections` → new pods fail readiness **and the worker loses DB access**, so SLO-3 starts burning. That is a secondary incident caused by the mitigation. A restart only works for ~2–4 min, then degrades again. Raising `max_connections` live needs a DB restart and only delays the problem. |
| **6. Recovery** | **R1:** SLO-1 and SLO-2 meet objectives for 5 min. **R2:** the campaign traffic profile is re-applied for 8 min (capped), with R1 holding. **R3 (trigger cleared):** the leak path is unreachable (flag off **or** no `1.7.3` pods running) **and** zero `idle in transaction` sessions older than 60 s. **Why a blind restart fails:** the pools reset, so graphs look fine briefly, but 1.7.3 is still running with the feature on. R3 fails immediately and deterministically, and R2 would also fail. **Hardened:** a non-leaky version is deployed (not only the flag off), plus a follow-up action item. |

| Operational details | |
|---|---|
| **Controlled randomness** | Leaky route (`/coupons/validate` / `/giftcards/redeem`) · `pool_size` 6–8 · leak probability · invalid-code ratio. Campaign timing comes from the drill-level ARMED wait only. |
| **Connection-budget check (CI, S2a)** | `scripts/check-connection-budget` reads `max_connections`, `superuser_reserved_connections`, api replicas and `maxSurge`, and the worker / exporter / cron pool sizes **from the manifests**. It enumerates every `pool_size` the schema allows plus 1,000 seeds, and fails if `usable − (replicas × pool_size + static) < 6` or `maxSurge ≠ 0`. The nightly run also asserts `count(pg_stat_activity) ≤ usable − 6` during BASELINE_CHECK. |
| **Timing (S2b)** | The campaign starts at `at: 0s` = T_inject. The pre-flight timer starts when the campaign lease is ACTIVE. `preflight.timeout: 15m` ≥ ramp_max 4 m + long-window fill 6 m + `for` 2 m + notify 1.5 m + margin 1.5 m. The TTL (02 §7.2) = 15 m + 60 m + 10 m = 85 m ≤ 90 m hard maximum. |
| **Hints** (strategy only) | L1: *"Requests are slow, but nothing is busy. Slow-but-not-busy usually means waiting. What could requests be waiting for?"* · L2: *"Follow one slow request through each layer it touches. At which hop does the time accumulate?"* · L3: *"Anything shared has a capacity. For each shared resource on that path, compare 'in use' with 'available', and look from both the consumer's and the provider's side."* |
| **answer_terms** | pool, connection, leak, coupon, giftcard, idle in transaction, max_connections, pgbouncer, 1.7.3, 1.7.2, flag, rollback |
| **Learning signals** | `scale-during-pool-exhaustion` (records the measured connection effect) · `blind-restart` · `restart-declared-as-fix` · `mitigation-reverted` · `slow-ack` · `no-status-update` |
| **Debrief questions** | Why did more replicas make it worse? Why didn't CPU alerts help? What does `idle in transaction` tell you? Which warning would have fired *before* customers felt it? What would PgBouncer change, and what new risks would it add? |

---

### S3 — "Customers paid but never got a confirmation" (poison message / queue backlog)

**Page:** `OrderConfirmationDelayed`: multi-window burn on SLO-3 + oldest unconfirmed paid order > 5 min (§1.4)

| Question | Specification |
|---|---|
| **1. Trigger** | A partner integration (simulated publisher `partner-integration`) sends one malformed `order.confirm` message (schema v2: a required field missing; properties `message_id=<drill_id>:poison:1`, headers `publisher=partner-integration`, `schema_version=2`). The worker throws on it and **nacks with `requeue=true`**, treating a permanent error as transient. With `prefetch=1` and ordered processing, the message keeps returning to the head of the line, and the worker spins on it: high redelivery, ~zero acks. Legitimate confirmations pile up behind it. No `delivery-limit`, no dead-letter exchange. *(Variant B, Q-09: the worker crashes instead of nacking, giving `CrashLoopBackOff`.)* |
| **2. Symptoms** | (a) Page: order confirmations late (burn rate over 5 m and 30 m) while the oldest unconfirmed paid order is > 5 min old. (b) **Every HTTP dashboard is green.** (c) Impact Board: `sim_unconfirmed_orders` and **`sim_duplicate_payment_attempts_total`** climbing, because customers who got no email pay again. (d) Customer Support (SIM) at page+6m: *"Customers say they paid but got no email. Some paid twice!"* (e) Queue depth rising steadily. |
| **3. Noise** | (a) **Green HTTP dashboards** suggest "the system is fine". **Rule it out:** the broken journey happens *after* the HTTP response. (b) A worker log-volume warning. It is a *consequence* of the loop, not the cause. **Rule it out:** the volume started with the incident and is one repeated line. (c) Worker CPU looks "busy". **Rule it out:** busy with no progress (acks ~0) means a loop, not load. (d) Global noise (cert warning, report-cron). |
| **4. Diagnosis** | (1) RabbitMQ: unacked ≈ consumer count, **redeliver rate very high**, ack rate ~0, so messages are taken and returned and not processed. (2) Worker logs: the **same `message_id`** repeating with `ValidationError: field '<x>' required`. (3) That message's properties show `publisher=partner-integration` and a different schema version. (4) Worker pods have **no restarts**, so the loop happens inside a healthy process. (5) Mechanism confirmation: other message IDs never appear in the logs after that message arrived (head-of-line blocking). |
| **5. Mitigation** | **Safe:** move the poison message **out of the main queue without losing it**: (a) shovel/move it to a parking queue (management UI / CLI), **or** (b) apply a policy with `delivery-limit` + a dead-letter exchange so RabbitMQ dead-letters it after N attempts. Then watch the backlog drain. **Tempting but fails / harms:** **scaling workers** partially helps (others process legitimate messages) but the poison message keeps spinning, so the symptom is masked, not fixed. **Restarting workers** redelivers the message and the loop resumes. **Purging the queue** "fixes" the alert instantly but **destroys legitimate orders**. It is allowed (realistic) but recorded as `destructive-action: queue-purge` with the **lost-order count**, and it **fails R3** (data loss). |
| **6. Recovery** | **R1:** SLO-3 healthy for 5 min: late ratio ≤ 1 % and oldest unconfirmed < 2 min, with the guard met. **R2** and **R3:** exact criteria in the tables below. **Why a blind restart fails:** the message is still at the head of the main queue, so R3 fails immediately. **Hardened:** a **second** malformed message is published during verification and must be dead-lettered automatically (the `delivery-limit` + DLX policy exists). |

| Operational details | |
|---|---|
| **Controlled randomness** | Malformation type (missing field / wrong type / oversized payload) · publish time (the ARMED wait) · worker replicas (2–3) · variant B (crashloop) if enabled |
| **Pre-flight timing** | `preflight.timeout: 12m` ≥ 2 m (an order becomes late only after 120 s) + long-window fill ≈ 4.5 m (30 m window above 14.4 %) + `for` 2 m + notify 1.5 m + margin 2 m |
| **Hints** (strategy only) | L1 *(rewritten in R3, H1)*: *"Customers say something they expected never happened. Take one affected customer and list every step of their journey, from the first click to the last thing they should have received. For each step, what evidence shows it completed?"* · L2: *"Is work actually moving through that path? Compare how much work enters with how much successfully leaves."* · L3: *"When a component is busy but nothing completes, look closely at what exactly it is doing over and over."* |
| **answer_terms** | poison, malformed, requeue, nack, DLQ, dead-letter, DLX, delivery-limit, partner, schema, currency, purge, shovel, parking |
| **Learning signals** | `destructive-action: queue-purge` (with lost-order count) · `scale-masks-symptom` · `blind-restart` · `mitigation-reverted` · `slow-ack` · `no-status-update` |
| **Debrief questions** | Why is "green HTTP dashboards" not "healthy system"? Why is *oldest message age* a better alert than *queue depth*? When should a consumer requeue, and when should it dead-letter? What did the duplicate payments teach about idempotency? |

**R2: order burst drains under load (exact pass criteria, all required):**

| # | Criterion | How it is measured |
|---|---|---|
| R2-a | The verifier applies the k6 `order-burst` profile: **2 × the baseline paid-order rate for 3 min** (capped by `limits.json`). Every order is tagged `drill_tag=<drill_id>:r2`. | k6 profile through the normal ingress |
| R2-b | **Zero late R2 orders:** at `burst_end + 150 s`, `SELECT count(*) FROM orders WHERE drill_tag = '<drill_id>:r2' AND paid_at IS NOT NULL AND (confirmed_at IS NULL OR confirmed_at - paid_at > interval '120 s')` = **0**. Unpaid orders (baseline payment failures) are excluded. | SQL, verifier read-only role |
| R2-c | `max(faultline_orders_oldest_unconfirmed_age_seconds) < 120` on **every** 15 s sample from burst start to `burst_end + 150 s` | PromQL |
| R2-d | Main-queue depth returns to ≤ the **baseline p95 depth** (recorded during BASELINE_CHECK) within 120 s of `burst_end`, and consumer count ≥ 1 throughout | RabbitMQ API |
| R2-e | R1 (SLO-3) holds throughout | PromQL |

R2 is deliberately **stricter than the SLO** (zero late orders, not ≤ 1 %): once the queue is unblocked, there is no reason for a late order.

**R3: original fault condition cleared, with order-to-message accounting (all required):**

Definitions, evaluated at check time `T_check`:
- **P** = paid orders with `paid_at ≥ T_inject − 10 min` and `paid_at ≤ T_check − 120 s` (covers everything in flight when the poison landed).
- **U** = orders in P that are still unconfirmed.
- **H** = messages currently held in any DLQ or parking queue, read **non-destructively** (management API `ackmode=reject_requeue_true`), deduplicated by `message_id`. Each held message is classified as:
  - `order`: carries an `order_id` that is in U
  - `duplicate`: carries an `order_id` already confirmed (a redelivery copy; harmless)
  - `non_order`: no valid `order_id` (the poison message falls here)

| # | Criterion |
|---|---|
| R3-a | **Poison message out of the main queue:** no message with `message_id = <drill_id>:poison:1` in the main queue (bounded peek of up to 500 messages, non-destructive) |
| R3-b | **Poison message preserved:** exactly one `non_order` message in H has that `message_id`, and its body SHA-256 equals the lease's `applied_fingerprint.body_sha256` (02 §7.2) |
| R3-c | **Reconciliation metadata preserved** on every held message: `message_id`, headers `publisher` and `schema_version`, and `order_id` where present. Dead-letter evidence (`x-death` from a DLX, or shovel headers) is recorded but optional. A manual "get + republish" that drops properties fails R3-c with *"a held message is missing reconciliation metadata"*. |
| R3-d | **No lost orders:** every order in U is referenced by an `order` message in H. **lost** = number of orders in U with no `order` message in H = **0**. `duplicate` messages are allowed. Other `non_order` messages are reported but do not fail R3. |
| R3-e | **Loop stopped:** `sum(rate(rabbitmq_global_messages_redelivered_total[2m])) < 0.1` |

A purge fails R3-b (the poison message is gone) and usually R3-d. `destructive-action: queue-purge` records `lost` as the lost-order count. Duplicate deliveries never double-confirm an order: the worker confirms with `UPDATE … SET confirmed_at = now() WHERE id = $1 AND confirmed_at IS NULL`.

**Hint L1 symptom-equivalence review (H1):** the old L1 (*"…happens after the web request returns. Where does that part of the work happen?"*) pointed straight at the out-of-band / queue side, so it was an answer in disguise. The new L1 must be equally true and useful for other root causes with the same symptoms (green HTTP, paid-but-unconfirmed orders, duplicate payments):

| Plausible root cause with the same symptoms | Is the new L1 true and useful? |
|---|---|
| **Actual:** poison message blocks the queue | Yes. Mapping the journey shows payment completed and confirmation did not. |
| **Alt 1:** the api marks orders paid but **never publishes** the confirmation message (producer-side bug or broken outbox) | Yes. The same journey map shows a missing step, this time on the *producer* side. The hint does not prefer it over the actual cause. |
| **Alt 2:** the email provider accepts sends but **silently drops** them (customers get no email) | Yes. The journey map separates "order confirmed" from "email received". |
| **Alt 3:** workers lost their broker credentials after a secret rotation (**zero consumers**) | Yes. The journey map shows where completion evidence stops. |

**Result: passes** (≥ 2 alternatives required, 3 shown). The hint names no component, metric, queue or fix, and contains no `answer_terms` (lint-checked).

> **Builder's note:** S3 is grounded in real outbox / async-delivery work done by the maintainer. That is a legitimate "based on real experience" claim (01 §3.6), if described accurately.

### 4.4 AI Diagnostics: expectations per scenario + calibration suite (D-040, D-043)

> **Honesty rule:** the "Expected" columns are **hypotheses**, based on how K8sGPT's analyzers work (they read resource status and events). The "Measured" columns stay `TBD` until a real run with the pinned version fills them in. A scenario where the analyzer finds nothing is documented as such. It is never padded.

#### 4.4.1 MVP scenarios

| Scenario | Kubernetes state during the incident | Expected analyzer findings (hypothesis) | Measured (v0.4.41) | Teaching point |
|---|---|---|---|---|
| **S1** bad release | Pods Running / Ready, 0 restarts. A new ReplicaSet exists. | **Nothing linked.** Possibly a `pre-existing` or `context` finding. The broken config key is invisible to analyzers: the app falls back silently. | TBD | "Kubernetes is healthy" ≠ "checkout works". The rollout history and logs hold the evidence. |
| **S2** pool exhaustion | Pods Running / Ready. Readiness may flap late, when the pool timeout hits `/readyz`. | **Nothing linked**, or late readiness-probe events on `api`. | TBD | Analyzers see resources, not capacity. CPU is low. Pool math is the engineer's job. |
| **S3** poison message | Worker pods Running / Ready, 0 restarts (variant A). Variant B (Q-09): `CrashLoopBackOff` on `worker`. | Variant A: **nothing linked.** Variant B: Pod analyzer reports the crash loop on `worker`. | TBD | Variant A: "every dashboard is green" now includes the AI panel. Variant B: the analyzer names the symptom (crash loop), not the cause (poison message). |

> **Accepted consequence (D-041):** findings are visible during the drill. For S1–S3 the expected effect on difficulty is small, because analyzers are expected to see little. If measurement shows that a finding gives away a root cause, that is logged as a scenario issue in 05 and reviewed, not hidden.

#### 4.4.2 Calibration suite (not drills, D-043)

**Purpose:** measure what the installed K8sGPT version actually detects, and give learners a safe place to learn what the tool can and can't see. Run with `make diag-calibrate` when **no drill is active**. Namespace `diag-calibration`, created and deleted by the suite. **No pages, no ledger incident, no impact on `shop`.**

| ID | Fault (applied by the suite) | Expected Kubernetes state | Expected analyzer finding (hypothesis) | Revert | Measured |
|---|---|---|---|---|---|
| **A** CrashLoopBackOff | Deployment `calib-crash`: container exits 1 after 3 s, with a log line `calibration: fatal config error` | Pod `CrashLoopBackOff`, restarts climbing, events `BackOff` | Pod analyzer: back-off restarting failed container | Delete the namespace | TBD |
| **B** ImagePullBackOff | Deployment `calib-image`: `image: registry.invalid/faultline/does-not-exist:0.0.0` | Pod `ErrImagePull` → `ImagePullBackOff` | Pod analyzer: image pull failure with the image reference | Delete the namespace | TBD |
| **C1** missing Secret | Deployment `calib-secret`: `envFrom.secretRef: calib-missing` (Secret does not exist) | Pod `CreateContainerConfigError`, event `secret "calib-missing" not found` | Pod analyzer reports the container config error **without** Secret read access (A-12) | Delete the namespace | TBD |
| **C2** wrong key (S1-like) | Deployment `calib-envkey`: app reads `NEW_KEY`, ConfigMap has `OLD_KEY`, app falls back to a default | Pod Running / Ready | **Nothing.** This is the S1 pattern, included on purpose as a negative control | Delete the namespace | TBD |

For each run, the suite saves the raw K8sGPT JSON to `drills/calibration/<timestamp>/` (git-ignored), and a summary row (version, analyzer, detected yes/no) is copied into the "Measured" columns by hand in a docs PR. The raw JSON fixtures, **recorded from real runs**, become the parsing test fixtures (§9).

---

## 5. Background noise (global)

Noise makes prod feel real and trains signal-vs-noise judgment. **Noise must never page** (noise budget checked in pre-flight and continuously during steady state).

| Noise source | Behavior | Severity ceiling |
|---|---|---|
| Baseline errors | payments-sim returns ~0.2 % 5xx; the api retries once | none |
| 4xx background | customers mistype codes, 404 on old product IDs | none |
| `report-cron` | heavy query every 15 min (~45 s of one core, D-061) → `PostgresSlowQueries` | warning |
| Daily curve | compressed day/night traffic (period = 60 min). The night dip is covered by the traffic guard. If it falls below the guard, `SLILowTraffic` (info) and the synthetic probe take over (02 §4.3.1). | none (info at most) |
| `CertificateExpiresSoon` | always firing at warning ("expires in 21 days") | warning |
| Log chatter | deprecation warnings, slow-request info logs | none |
| Occasional pod reschedule | one pod rescheduled roughly every 30 min (maintainer-controlled) | none |

> **Edge case:** Noise sources are themselves tested. The 24 h steady-state run (P1 exit criterion) must show **zero** page alerts.

---

## 6. Hints: strategy only, never an answer key (D-032)

### 6.1 The rule

**A hint teaches *how to investigate*, never *what is wrong* or *how to fix it*.** A hint that only makes sense for this one root cause is a disguised answer and is not allowed.

### 6.2 The ladder (in-drill: 3 levels maximum)

| Level | Type | Default unlock | Allowed | Forbidden |
|---|---|---|---|---|
| 1 | **Orient** | at page | Framing questions about scope and timing: *who is affected, since when, what changed* | Naming any component, metric, log line or fix |
| 2 | **Narrow** | page + 5 min | A *method* for narrowing down: compare layers, follow one request, compare input vs output | Naming the failing component or the specific signal that proves it |
| 3 | **Evidence type** | page + 10 min | A *generic class* of evidence or technique ("shared resources have capacity: compare in-use vs available") | A ready-to-run query or command, a specific value, the faulty version, the fix |

**Changes from v0.1 (superseded by D-032):** the in-drill *"Level 3 = ready-to-run query"* and *"Level 4 = full walkthrough"* are **removed**. The walkthrough now lives in `debrief/` and unlocks only when the drill is RESOLVED, TIMED_OUT or ESCALATED.

### 6.3 How the rule is enforced

| Check | Type | Rule |
|---|---|---|
| **Answer-term lint** | Automatic (CI) | No hint contains any `answer_terms` entry, including all parameter variants, case-insensitive |
| **Symptom-equivalence test** | Review checklist | *"Would this hint be equally true and useful for at least two **other plausible root causes** with the same symptoms?"* If not, it's an answer in disguise. Example: S2 L3 ("shared resources have capacity") applies equally to a thread-pool limit, file descriptors or a rate limit, so it passes. Worked example with a rewrite: S3 L1 (§4, H1). |
| **No parameter leakage** | Automatic (CI) | Hints are never templated with resolved parameters (route, version, field name) |
| **No action verbs on fixes** | Review checklist | Hints never say "roll back", "restart", "disable", "scale" or "purge" |
| **Same rule elsewhere** | Review checklist | Runbooks, verifier failure messages (§2.3) and stakeholder messages follow the same rule. Stakeholders may give *context* (Marketing's campaign) but never *diagnosis*. |

### 6.4 When the learner is truly stuck: escalation

Real on-call engineers escalate, and that's **positive engineering behavior**, not a failure. `faultline escalate` hands off to a simulated senior engineer (**Locked, D-038, resolves Q-12**):
- **Available from page+0**, in both `PAGED` and `ACKED`. There is no waiting for hint level 3.
- From `PAGED` it counts as an **implicit ack**: TTA = escalation time, and no `slow-ack` signal.
- The drill moves to **ESCALATED**. The **senior-handover context** unlocks: the debrief walkthrough, written as a senior engineer's handover notes. Remaining hint levels unlock too, since they add nothing beyond the handover.
- The ledger records `escalated` with `minutes_since_page`. It is **not** a negative learning signal. The post-mortem frames it positively ("Escalated at page+N min") and adds a section "What I'd look for earlier next time".
- **Recovery is unchanged:** the learner still applies the mitigation. ESCALATED → `faultline mitigated` → VERIFYING → RESOLVED requires **R1 + R2 + R3**, exactly as without escalation.

> **Trade-off:** Strategy-only hints mean some juniors will get stuck longer. That is accepted: getting unstuck through method *is* the skill. Escalation from page+0 is the safety valve. A learner *can* escalate immediately and read the handover. That is accepted for a self-hosted practice tool: the ledger shows minutes-to-escalate honestly, and the recovery proofs still require doing the work. Validate in P5 with testers (A-07).

- Hints are **requested**, never pushed. `faultline watch` shows *"Hint level 2 is available"*.
- Every hint request is recorded in the ledger. Aggregated "where people request hints" data is the main input for improving scenarios (feeds 05).

### 6.5 AI Diagnostics is not a hint (D-041)

AI Diagnostics (02 §2.4) is a **separate, labelled channel**, visible during the drill. It models a real team's tooling, not the trainer's voice.

| | Hints (§6.1–6.4) | AI Diagnostics |
|---|---|---|
| Who "speaks" | Faultline (the trainer) | A third-party tool (K8sGPT), possibly wrong |
| May name components / causes / fixes | **Never** (D-032, lint) | **Yes**. It is tool output, shown as-is |
| Requested or pushed | Requested | Always visible on its dashboard. The CLI shows a count, never pushes text. |
| Ledger | `hint-requested` | `diag-finding` (+ the engineer's `verified` / `rejected` / `investigating`) |
| Lint | Answer-term + parameter-leak lint | None (it's not authored by us). Labelling rules instead: never "root cause", always provenance (02 §2.4.4) |

**Debrief questions added to every scenario when diagnostics were enabled:**
1. What did AI Diagnostics show, and when? What did it miss, and why couldn't it see that?
2. Which findings did you verify or reject, and with what evidence?
3. Was any AI suggestion wrong or risky here? What would have happened if you had followed it?

**Post-mortem (Q-15):** a section "AI Diagnostics vs. what I found" is generated from the ledger: findings, link class, the engineer's verdict, and time-to-verdict.

---

## 7. Stakeholder status updates

**Expectation:** the first update ≤ 10 min after ack, then every ≤ 15 min until resolved, plus a final "resolved" message.

**Suggested template (shown in `faultline status --help`):**
```
Impact: <who/what is affected, how much>
Status: <investigating | identified | mitigating | monitoring | resolved>
What we know: <one or two lines, no guesses as facts>
Next update: <time>
```

**Stakeholder-sim behavior:**
- Sends scenario-scripted messages (context and misdirection, never diagnosis, §6.3).
- **Escalates when no update arrives in time** (PM → "Leadership is asking").
- Uses a **lightweight check** on updates: it must contain an impact statement and a next-update time. It does not grade writing style.

> **Edge case:** A learner who writes "fixing it" every 2 minutes isn't communicating well, but MVP doesn't judge quality, only presence and required fields. Quality is a debrief question (Q-08).

---

## 8. Learning signals catalogue (D-011)

Signals are **objective, rule-based, informational, can be annotated**, and never block completion.

| Signal | Rule (objective) | Why it matters |
|---|---|---|
| `slow-ack` | no ack within 5 min of page | Customers are waiting while nobody owns it |
| `no-status-update` | no update within 10 min of ack, or a gap > 15 min | Stakeholders fill silence with assumptions |
| `blind-restart` | pod delete / rollout restart before any `logs`, `describe`, `events` or `rollout history` call by `oncall` since the page | Restarting erases evidence and rarely fixes root causes |
| `restart-declared-as-fix` | `mitigated` declared when the only mutation was a restart | Symptom ≠ fix |
| `scale-during-pool-exhaustion` | replicas increased while `db_pool_in_use/size > 0.9` | Pool math: more pods = more connections |
| `scale-masks-symptom` | worker scale-up while redelivery rate stays high | Hiding a loop isn't fixing it |
| `mitigation-reverted` *(R2, rule sharpened in R3)* | After a learner mutation, **(1)** the live state matches the fault's `applied_fingerprint` again (**resulting revision / image**, e.g. `api:1.8.0` after a second plain `rollout undo`) **and (2)** within 5 min the affected SLI crosses its page threshold again or a page refires, after it had been recovering. Records the command, revision before → after, and the SLO delta. | Non-idempotent actions under pressure (02 §7.3 C4) |
| `destructive-action` | queue purge, PVC/DB data deletion, `kubectl delete deployment` | Data loss risk. Records measured impact. |
| `admin-credentials-used` | maintainer identity seen in the audit log during the drill | Breaks the realism contract |
| `rollback-not-considered` | 15 min after ack in a release-triggered scenario, no rollback and no fix | "What changed?" is question #1 |

**Edge case:** A signal can be a false positive (for example a restart *was* right). Hence annotations, informational framing, and reviewing signal rules after each tester round.

---

## 9. Reliability gate: testing the scenarios themselves (D-015)

Each scenario ships with bots that run in CI (nightly, k3d in GitHub Actions):

| Check | Behavior | Must… |
|---|---|---|
| **golden-path bot** | Reference investigation + mitigation through learner interfaces (kubectl as `oncall`, CLI) | **Pass** R1 + R2 + R3, **10/10** seeds |
| **blind-restart bot** | Restarts the affected workload(s) and declares mitigated | **Fail R3**, **10/10** seeds |
| **tempting-wrong-fix bot** | S1: scale up · S2: scale up / restart · S3: scale workers / purge | **Fail** verification, **10/10** |
| **pipeline pre-flight** | PF-1…PF-7 built into every run | Pass 10/10 on a healthy cluster |
| **pipeline sabotage test** | Deliberately breaks the Alertmanager receiver before `arm` | Drill **REFUSED** 10/10, never started |
| **controller-kill test** | Kills the controller mid-drill and keeps it down | Reaper expires the fault within TTL + 2 min; no fault left behind |
| **duplicate-incident test** | Forces Alertmanager re-notification + flapping + repeated `mitigated` | Exactly **1** incident, no duplicate ledger events |
| **hint lint** | Answer-term + parameter-leak checks | 0 violations |
| **connection-budget check** *(R3)* | `scripts/check-connection-budget` over every allowed `pool_size` + 1,000 seeds (S2) | ≥ 6 free connections at baseline, `maxSurge = 0`, 100 % of seeds |
| **pre-flight timing lint** *(R3)* | `preflight.timeout ≥ sum(budget)` for every scenario; nightly runs record actual time-to-page per seed | 0 violations. Measured time-to-page < timeout for 10/10 seeds. |
| **learner-fix guard test** *(R3)* | Golden path fixes forward (S1 ConfigMap), then the lease is forced to expire with the controller killed | Reaper closes the lease as `neutralized_by_learner` and the learner's fix is untouched, 10/10 |
| **ledger crash test** *(R3)* | Kills the controller between host append and `exported_seq` commit | After restart: no `seq` gap, duplicate lines deduplicated, hash chain valid |
| **double-undo test** *(R3)* | S1 bot runs a plain `rollout undo` twice after recovery | `mitigation-reverted` raised with revision 1.7.2 → 1.8.0. Verification fails. |
| **diagnostics on/off** *(R4)* | Golden-path and anti-path bots run with `diagnostics.enabled` = `true` **and** `false`. Bots never read diagnostics output. | Identical pass / fail results in both modes, 10/10 |
| **diagnostics unavailable** *(R4)* | Kill the `k8sgpt` pod mid-drill | Drill continues. `faultline_diag_up = 0`, panel "unavailable", `domain=platform` info only, no page, no INVALID |
| **diagnostics read-only** *(R4)* | `kubectl auth can-i` matrix for the `diagnostics` SA | Every write verb, Secrets, exec and non-`shop` namespaces: **no** |
| **calibration suite** *(R4)* | `make diag-calibrate` (A, B, C1, C2), nightly | Results recorded per version. A **change** in detection between versions fails the job until a docs PR updates §4.4.2 |

> **Why this matters:** CI history proves that **blind fixes cannot pass, real fixes always do, and the platform doesn't lie about alerts or leave faults behind.** That is a strong, evidence-backed interview claim.

> **Edge case:** CI runners have less RAM and different timing than laptops. The CI profile uses fewer replicas and shorter windows, and a timing budget per stage. Flaky runs are tracked, not retried silently.

---

## 10. The post-mortem artifact

Generated at `drills/<drill-id>/postmortem.md`. The controller pre-fills what it **knows**. The learner writes what only a human can.

| Section | Filled by |
|---|---|
| Summary (1 paragraph) | Learner |
| Impact (duration, failed checkouts, customers affected, sim-$, error budget burned, duplicate charges, lost orders) | **Auto** |
| Detection (which alert, when; was there an earlier warning?) | **Auto** + learner comment |
| Timeline (page, ack, every mutation, hints, status updates, escalation, mitigation, R1/R2/R3 results, resolution) | **Auto** |
| Key metrics: **TTA**, **TTM**, **TTR**, hints used, escalated yes/no | **Auto** |
| Root cause, structured as the 6 questions (Trigger, Symptoms, Noise, Diagnosis, Mitigation, Recovery) | Learner. The auto section reveals the maintainer's answers **after** submission for comparison. |
| Contributing factors / 5 Whys | Learner |
| What went well / what was hard | Learner |
| Learning signals + learner annotations | **Auto** + learner |
| Action items (each with owner, priority, and type: prevent / detect / mitigate) | Learner (≥ 3 required) |
| Scenario metadata (id, seed, parameters, versions, ledger hash): revealed after close | **Auto** |

**"Complete" requires:** summary, root cause in the 6-question structure, ≥ 3 action items, and at least one detection improvement.

---

## 11. Assumptions & open points (this document)

| ID | Item |
|---|---|
| A-07 | 60-min timebox is enough for juniors with **strategy-only** hints + escalation (validate in P5) |
| A-08 | Compressed SLO windows are acceptable for learning (D-022) |
| ~~Q-06~~ | **Resolved (D-037):** public repo with clear spoiler warnings (04 §5) |
| Q-08 | Should status-update *quality* ever be assessed? |
| Q-09 | S3 crashloop variant B: in MVP or post-MVP? |
| ~~Q-12~~ | **Resolved (D-038):** `faultline escalate` from page+0, in `PAGED` and `ACKED` (§6.4) |
| Q-13 | Learning signal for an AI suggestion applied while its finding was still `unverified`? (default: no, debrief question only) |
| Q-15 | "AI Diagnostics vs. what I found" in the post-mortem by default? (default: yes, when enabled) |
