# load-tests

**Plane:** A (hidden from the learner, D-019)   **Status:** draft (P1c), running in the cluster since R9; 24 h run pending (P1e)

## Purpose
Simulated customers. A k6 process in ns `traffic` keeps the shop busy around the clock, the way real customers would: browsing, building carts, trying coupons, paying, retrying failed payments, and giving up on slow pages. Without it there is nothing for SLOs to measure and nothing for a drill to disturb.

## What exists today

| Path | What it does |
|---|---|
| `limits.json` | Hard caps for every profile: 120 VUs, 60 requests/s, 24 h. |
| `lib/config.js` | `withLimits()`: refuses to start a profile that breaks a cap. Sets k6's global `rps` cap. Drops the `url` tag so Prometheus does not get one series per product. |
| `lib/curve.js` | Compressed day/night curve (one simulated day = 60 min), following the wall clock so a restarted k6 continues where the old one stopped. |
| `lib/customer.js` | Customer behaviour: browse, cart, coupon, pay. Retries a failed payment up to 2 times with jitter. Gives up after 3 s (the edge logs 499). Background 4xx: old product links, mistyped and expired coupons. Browser-like User-Agents. |
| `profiles/baseline.js` | The always-on profile: buyers and browsers on the day/night curve. |
| `checks/egress.js` | A-06 network fence check, run inside the k6 pod by `make traffic`. |
| `tests/unit.js` | Offline unit tests for the caps and the curve (`make test`, not deployed). |

Planned: overlay profiles used by drills and the verifier's R2 re-tests (P2/P3).

### Baseline rates

Sized so the night dip stays above the SLO traffic guards (03 §1.4: checkout ≥ 150 and browse ≥ 600 valid requests per 5 min).

| per second | midnight | noon |
|---|---|---|
| buyer sessions → `POST /checkout` | 0.64 | 1.6 |
| browser sessions | 1.0 | 2.5 |
| `GET /products*` (browse journey) | ~4.5 | ~11 |
| all requests | ~6 | ~15 |

At midnight checkout gets ~190 requests per 5 min, a 25 % margin over the guard.

## Interfaces

- **Out:** HTTP to the Traefik Service in `kube-system` with `Host: shop.localhost`, so every request goes through the per-journey edge routers that the SLIs measure.
- **Metrics:** pushed to Prometheus with remote write (`k6_*` series, D-056). Custom series:
  - `k6_faultline_expected_sessions_per_second`: what the curve expects now.
  - `k6_faultline_orders_paid_total`
  - `k6_faultline_checkout_retries_total`
  - `k6_faultline_duplicate_payment_attempts_total` (retry after no answer, same idempotency key)
  - `k6_faultline_checkouts_given_up_total`
  - `k6_faultline_sessions_abandoned_total`
- **Network:** NetworkPolicy allows only DNS, Traefik (port 8000) and Prometheus (port 9090). Everything else is dropped (`infra/k8s/base/traffic/networkpolicy.yaml`).

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `BASE_URL` | `http://shop.localhost:8080` | Where requests go. In the cluster: `http://traefik.kube-system.svc.cluster.local` |
| `SHOP_HOST` | (none) | Host header to send, when `BASE_URL` is not the shop's own name |
| `CYCLES` | `2` | Simulated days per k6 run. k6 then exits and Kubernetes restarts it, which keeps its memory flat |
| `DAY_PERIOD_MINUTES` | `60` | Length of one simulated day |
| `STEP_MINUTES` | `2` | Curve resolution |
| `CUSTOMER_PATIENCE` | `3s` | How long a customer waits for an answer |

## How to run & test

```bash
make test        # offline: tests/unit.js + every profile checked against limits.json (needs k6 installed)
make traffic     # deploy to ns traffic, then run the network fence check (also part of make up)
make status      # includes "k6 baseline running"

# Against a shop you run yourself (2-minute compressed day):
BASE_URL=http://127.0.0.1:8000 DAY_PERIOD_MINUTES=2 STEP_MINUTES=1 CYCLES=1 k6 run profiles/baseline.js
```

Measured locally (k6 2.4.0, api on SQLite, 2-minute day): 1,242 requests, 134 buyer sessions, 134 orders paid, 0 sessions abandoned, ~35 VUs busy at the peak.

Measured in the cluster (R9, near the curve's noon): checkout ~1.4–1.5/s and browse ~10.5/s at the edge, ~3.6 % 404 noise on browse, k6 pod 54 MiB. Fence (A-06): `http://1.1.1.1/` refused from the k6 pod, reachable from a pod without the policy.

## Failure modes

| Symptom | Cause | Fix |
|---|---|---|
| k6 exits at start with `limits: …` | A profile breaks `limits.json` | Lower the profile's VUs, rate or duration. Raising a cap is a reviewed decision |
| `make traffic` fails "is not mounted" | A new file under `load-tests/` is not in the ConfigMap item list | Add the line the error prints to `infra/k8s/base/traffic/k6.yaml` |
| The fence check warns "DNS failed, so this check cannot prove the fence" | External names do not resolve inside the k3d cluster | Expected; the IP-based checks are the proof |
| `make traffic` fails the fence check, k6 scaled to 0 | The NetworkPolicy does not hold (A-06) | Do not run traffic until fixed. Check that k3s' network policy controller is on and the policy labels match |
| k6 logs `Failed to send the time series data` | Prometheus remote-write receiver off, or Prometheus down | `make up` applies the Helm values that enable the receiver. k6 keeps sending requests meanwhile |
| A pod restart every 2 h in ns traffic | Expected: one k6 run = `CYCLES` simulated days | none |

## Related decisions
D-019 (hidden traffic namespace), D-055 (baseline rates and curve), D-056 (k6 metrics via remote write), 02 §3.3 (NetworkPolicy), 03 §1.3 (customer behaviour), 03 §1.4 (traffic guards), 03 §5 (noise), A-06.
