"""Dashboards as code: writes monitoring/grafana/dashboards/*.json.

    python monitoring/grafana/build_dashboards.py

Run it after editing this file and commit the JSON too (`make monitoring` loads the
JSON into Grafana; `make test` fails if the JSON is out of date). Standard library only.

Dashboards (02 §2.2):
  faultline-slo        SLOs & customer impact: what customers feel, against the page thresholds
  faultline-shop       Shop overview: RED per route, pool, payments, queue, database (diagnosis)
  faultline-platform   Faultline itself: SLI sources, simulated customers, alerts by domain
                       (maintainer view; the traffic generator is hidden from learners, D-019)
"""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "dashboards"
DS = {"type": "prometheus", "uid": "prometheus"}

GREEN, YELLOW, RED, BLUE, GREY = "green", "#EAB839", "red", "blue", "#8e8e8e"


# ---------- panel helpers ----------

def target(expr: str, legend: str = "", ref: str = "A") -> dict:
    return {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref, "range": True}


def thresholds(*steps) -> dict:
    """steps: (color, value) with the first value None (base)."""
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in steps]}


def stat(title, expr, unit, x, y, w=4, h=4, steps=None, decimals=None, desc=""):
    p = {
        "type": "stat", "title": title, "description": desc, "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(expr)],
        "fieldConfig": {"defaults": {"unit": unit, "thresholds": thresholds(*(steps or [(GREEN, None)])),
                                     "color": {"mode": "thresholds"}, "noValue": "no data"},
                        "overrides": []},
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                    "colorMode": "background", "graphMode": "area", "textMode": "value",
                    "justifyMode": "center", "orientation": "auto"},
    }
    if decimals is not None:
        p["fieldConfig"]["defaults"]["decimals"] = decimals
    return p


def timeseries(title, targets, unit, x, y, w=12, h=8, desc="", threshold_line=None, stack=False, min0=True):
    defaults = {
        "unit": unit,
        "custom": {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 10, "showPoints": "never",
                   "spanNulls": False, "stacking": {"mode": "normal" if stack else "none"}},
        "color": {"mode": "palette-classic"},
    }
    if min0:
        defaults["min"] = 0
    if threshold_line is not None:
        defaults["thresholds"] = thresholds((GREEN, None), (RED, threshold_line))
        defaults["custom"]["thresholdsStyle"] = {"mode": "dashed"}
    return {
        "type": "timeseries", "title": title, "description": desc, "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(e, l, chr(65 + i)) for i, (e, l) in enumerate(targets)],
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {"legend": {"displayMode": "list", "placement": "bottom"},
                    "tooltip": {"mode": "multi", "sort": "desc"}},
    }


def row(title, y):
    return {"type": "row", "title": title, "collapsed": False, "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}, "panels": []}


def text(content, x, y, w=24, h=3):
    return {"type": "text", "title": "", "gridPos": {"x": x, "y": y, "w": w, "h": h},
            "options": {"mode": "markdown", "content": content}}


def dashboard(uid, title, panels, tags, refresh="30s", time_from="now-1h", desc=""):
    for i, p in enumerate(panels, start=1):
        p["id"] = i
    return {
        "uid": uid, "title": title, "description": desc, "tags": tags,
        "timezone": "browser", "editable": False, "graphTooltip": 1,
        "refresh": refresh, "time": {"from": time_from, "to": "now"},
        "schemaVersion": 39, "version": 1, "panels": panels,
        "templating": {"list": []}, "annotations": {"list": []},
    }


# ---------- dashboards ----------

def slo_dashboard() -> dict:
    p = []
    p.append(text(
        "**What customers feel right now.** Every number here is measured where the customer is "
        "(the edge) or where the truth is (the orders table). Pages fire only on *sustained* burn "
        "over both the 5-minute and the 30-minute window. Simulated shop: money is `sim-$`.", 0, 0, h=2))

    y = 2
    p.append(row("Service level objectives (last 5 minutes)", y)); y += 1
    pct = [(RED, None), (YELLOW, 0.95), (GREEN, 0.995)]
    p.append(stat("Checkout success", "1 - sli:checkout_avail_bad:ratio5m", "percentunit", 0, y, w=6,
                  steps=[(RED, None), (YELLOW, 0.95), (GREEN, 0.995)], decimals=2,
                  desc="SLO-1: 99.5 % of checkouts succeed (5xx and 429 count as failed; other 4xx are the customer's own error)."))
    p.append(stat("Checkouts under 800 ms", "1 - sli:checkout_latency_bad:ratio5m", "percentunit", 6, y, w=6,
                  steps=[(RED, None), (YELLOW, 0.8), (GREEN, 0.95)], decimals=1,
                  desc="SLO-2: 95 % of checkouts answer within 800 ms. Customers who gave up (499) count as slow."))
    p.append(stat("Product pages success", "1 - sli:browse_avail_bad:ratio5m", "percentunit", 12, y, w=6,
                  steps=[(RED, None), (YELLOW, 0.99), (GREEN, 0.999)], decimals=2,
                  desc="SLO-4: 99.9 % of product page requests succeed."))
    p.append(stat("Orders confirmed in time", "1 - sli:order_late:ratio5m", "percentunit", 18, y, w=6,
                  steps=[(RED, None), (YELLOW, 0.9), (GREEN, 0.99)], decimals=1,
                  desc="SLO-3: 99 % of paid orders are confirmed within 2 minutes (measured in the database)."))
    y += 4

    p.append(row("Customer impact", y)); y += 1
    p.append(stat("Oldest order waiting for confirmation", "sli:order_oldest_unconfirmed_age:seconds", "s", 0, y, w=6,
                  steps=[(GREEN, None), (YELLOW, 120), (RED, 300)],
                  desc="How long the customer who has waited longest has been waiting (0 = nobody waiting)."))
    p.append(stat("Paid orders waiting now", "sum(faultline_orders_unconfirmed)", "short", 6, y, w=6,
                  steps=[(GREEN, None), (YELLOW, 20), (RED, 100)]))
    p.append(stat("Failed checkouts (15 min)", "sum(increase(sim_failed_checkouts_total[15m])) or vector(0)", "short", 12, y, w=6,
                  steps=[(GREEN, None), (YELLOW, 5), (RED, 50)], decimals=0,
                  desc="Checkouts the shop could not complete (payment failed after the retry)."))
    p.append(stat("sim-$ at risk (15 min)", "(sum(increase(sim_failed_checkout_value_cents_total[15m])) or vector(0)) / 100", "currencyUSD", 18, y, w=6,
                  steps=[(GREEN, None), (YELLOW, 100), (RED, 1000)], decimals=0,
                  desc="SIMULATED money: value of the failed checkouts. Not real revenue."))
    y += 4

    p.append(row("Burn: bad share vs the page threshold (5 m and 30 m windows)", y)); y += 1
    p.append(timeseries("Checkout failures", [
        ("sli:checkout_avail_bad:ratio5m", "5 m"), ("sli:checkout_avail_bad:ratio30m", "30 m")],
        "percentunit", 0, y, threshold_line=0.072,
        desc="Page when both lines stay above the dashed line (7.2 %) for 2 minutes, with enough traffic."))
    p.append(timeseries("Slow checkouts (> 800 ms or abandoned)", [
        ("sli:checkout_latency_bad:ratio5m", "5 m"), ("sli:checkout_latency_bad:ratio30m", "30 m")],
        "percentunit", 12, y, threshold_line=0.2, desc="Page threshold 20 %."))
    y += 8
    p.append(timeseries("Product page failures", [
        ("sli:browse_avail_bad:ratio5m", "5 m"), ("sli:browse_avail_bad:ratio30m", "30 m")],
        "percentunit", 0, y, threshold_line=0.0144, desc="Page threshold 1.44 %."))
    p.append(timeseries("Late order confirmations", [
        ("sli:order_late:ratio5m", "5 m"), ("sli:order_late:ratio30m", "30 m")],
        "percentunit", 12, y, threshold_line=0.144, desc="Page threshold 14.4 %, and someone waiting > 5 min."))
    y += 8

    p.append(row("Traffic (is there enough for valid statistics?)", y)); y += 1
    p.append(timeseries("Checkouts per 5 min", [("sli:checkout_avail_valid:increase5m", "checkouts")],
                        "short", 0, y, w=8, threshold_line=150,
                        desc="Below 150 per 5 min burn-rate pages are suspended (SLILowTraffic) and the synthetic probe decides."))
    p.append(timeseries("Product page requests per 5 min", [("sli:browse_avail_valid:increase5m", "requests")],
                        "short", 8, y, w=8, threshold_line=600))
    p.append(timeseries("Paid orders per 5 min", [("sli:order_paid:increase5m", "orders")],
                        "short", 16, y, w=8, threshold_line=20))
    y += 8
    p.append(timeseries("Synthetic journey probes (1 = reachable)", [
        ("max by (journey) (probe_success)", "{{journey}}")], "short", 0, y, w=24, h=6))
    return dashboard("faultline-slo", "Faultline / SLOs & customer impact", p, ["faultline", "slo"],
                     desc="What customers feel, measured at the edge and in the database.")


def shop_dashboard() -> dict:
    p = []
    y = 0
    p.append(row("API: requests, errors, duration (from the api pods)", y)); y += 1
    p.append(timeseries("Requests per second by route", [
        ('sum by (route, method) (rate(http_requests_total{namespace="shop"}[2m]))', "{{method}} {{route}}")],
        "reqps", 0, y))
    p.append(timeseries("Errors per second by route and status", [
        ('sum by (route, code) (rate(http_requests_total{namespace="shop", code=~"5.."}[2m]))', "{{route}} {{code}}"),
        ('sum by (route, code) (rate(http_requests_total{namespace="shop", code=~"4.."}[2m]))', "{{route}} {{code}}")],
        "reqps", 12, y))
    y += 8
    p.append(timeseries("p95 duration by route", [
        ('histogram_quantile(0.95, sum by (le, route) (rate(http_request_duration_seconds_bucket{namespace="shop"}[5m])))', "{{route}}")],
        "s", 0, y))
    p.append(timeseries("Edge (Traefik) requests per second by router and status", [
        ('sum by (router, code) (rate(traefik_router_requests_total{router=~"shop-.*"}[2m]))', "{{router}} {{code}}")],
        "reqps", 12, y, desc="What customers see. Router names: shop-<namespace>-<route>-<hash>."))
    y += 8

    p.append(row("Database connections and pool", y)); y += 1
    p.append(timeseries("Pool in use per api pod", [
        ('db_pool_in_use{namespace="shop"}', "{{pod}}"),
        ('max(db_pool_size{namespace="shop"})', "pool size")], "short", 0, y))
    p.append(timeseries("Pool wait p95 per api pod", [
        ('histogram_quantile(0.95, sum by (le, pod) (rate(db_pool_wait_seconds_bucket{namespace="shop"}[5m])))', "{{pod}}")],
        "s", 12, y))
    y += 8
    p.append(timeseries("PostgreSQL connections by state", [
        ('sum by (state) (pg_stat_activity_count{datname="shop"})', "{{state}}")], "short", 0, y,
        desc="max_connections 40, 37 usable by the shop.", stack=True))
    p.append(timeseries("Longest transaction by state", [
        ('max by (state) (pg_stat_activity_max_tx_duration{datname="shop"})', "{{state}}")], "s", 12, y))
    y += 8

    p.append(row("Payments (simulated provider)", y)); y += 1
    p.append(timeseries("Payment calls by result", [
        ('sum by (outcome) (rate(payment_requests_total{namespace="shop"}[2m]))', "{{outcome}}")], "reqps", 0, y))
    p.append(timeseries("Payment call p95", [
        ('histogram_quantile(0.95, sum by (le) (rate(payment_request_duration_seconds_bucket{namespace="shop"}[5m])))', "p95")],
        "s", 12, y))
    y += 8

    p.append(row("Order confirmation queue", y)); y += 1
    p.append(timeseries("Confirmations published by the api", [
        ('sum by (outcome) (rate(order_confirm_published_total{namespace="shop"}[2m]))', "{{outcome}}")],
        "short", 0, y, w=24, h=6))
    y += 6
    p.append(timeseries("Queue depth", [
        ('sum by (queue) (rabbitmq_queue_messages_ready{namespace="shop"})', "{{queue}} ready"),
        ('sum by (queue) (rabbitmq_queue_messages_unacked{namespace="shop"})', "{{queue}} unacked")], "short", 0, y, w=8))
    p.append(timeseries("Redeliveries per second", [
        ('sum by (queue) (rate(rabbitmq_queue_messages_redelivered_total{namespace="shop"}[2m]))', "{{queue}}")],
        "short", 8, y, w=8))
    p.append(timeseries("Worker messages per second", [
        ('sum by (result) (rate(messages_processed_total{namespace="shop"}[2m]))', "processed {{result}}"),
        ('sum by (reason) (rate(messages_failed_total{namespace="shop"}[2m]))', "failed {{reason}}")],
        "short", 16, y, w=8))
    y += 8

    p.append(row("Workloads", y)); y += 1
    p.append(timeseries("Container restarts (30 min)", [
        ('sum by (pod) (increase(kube_pod_container_status_restarts_total{namespace="shop"}[30m])) > 0', "{{pod}}")],
        "short", 0, y, w=8))
    p.append(timeseries("Memory by pod", [
        ('sum by (pod) (container_memory_working_set_bytes{namespace="shop", container!=""})', "{{pod}}")],
        "bytes", 8, y, w=8))
    p.append(timeseries("CPU by pod", [
        ('sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="shop", container!=""}[2m]))', "{{pod}}")],
        "short", 16, y, w=8))
    p.append(stat("Running versions", 'count by (app, version) (app_version_info{namespace="shop"})', "short", 0, y + 8, w=24, h=3))
    p[-1]["options"]["textMode"] = "name"
    p[-1]["targets"][0]["legendFormat"] = "{{app}} {{version}}"
    return dashboard("faultline-shop", "Faultline / Shop overview", p, ["faultline", "shop"],
                     desc="Diagnosis view: what the shop's components are doing.")


def platform_dashboard() -> dict:
    p = []
    p.append(text(
        "**Maintainer view.** Faultline's own health. Anything here that breaks is `domain=platform`: "
        "it pauses a drill and is never the learner's incident (02 §4.4).", 0, 0, h=2))
    y = 2
    p.append(row("Alerts by domain", y)); y += 1
    p.append(timeseries("Firing alerts", [
        ('count by (domain, severity) (ALERTS{alertstate="firing", domain!=""})', "{{domain}} {{severity}}"),
        ('count(ALERTS{alertstate="firing", domain=""})', "no domain (chart defaults, routed as platform)")],
        "short", 0, y, w=24, h=7))
    y += 7
    p.append(row("SLI sources", y)); y += 1
    p.append(stat("Traefik scraped", 'max(up{job="kube-system/traefik"})', "short", 0, y, w=6,
                  steps=[(RED, None), (GREEN, 1)]))
    p.append(stat("postgres_exporter scraped", 'max(up{job="postgres-exporter"})', "short", 6, y, w=6,
                  steps=[(RED, None), (GREEN, 1)]))
    p.append(stat("Probes scraped", 'min(up{job=~"probe/.*"})', "short", 12, y, w=6,
                  steps=[(RED, None), (GREEN, 1)]))
    p.append(stat("Rule evaluation failures (15 min)", "sum(increase(prometheus_rule_evaluation_failures_total[15m]))",
                  "short", 18, y, w=6, steps=[(GREEN, None), (RED, 1)], decimals=0))
    y += 4
    p.append(row("Simulated customers (ns traffic)", y)); y += 1
    p.append(timeseries("Sessions per second: expected vs started", [
        ("max(k6_faultline_expected_sessions_per_second)", "expected (curve)"),
        ("sum(rate(k6_iterations_total[2m]))", "started")], "short", 0, y,
        desc="TrafficGeneratorDegraded fires when started < 50 % of expected for 2 minutes."))
    p.append(timeseries("Customer behaviour per minute", [
        ("sum(rate(k6_faultline_checkout_retries_total[5m])) * 60", "payment retries"),
        ("sum(rate(k6_faultline_duplicate_payment_attempts_total[5m])) * 60", "retries after no answer"),
        ("sum(rate(k6_faultline_checkouts_given_up_total[5m])) * 60", "gave up paying"),
        ("sum(rate(k6_faultline_sessions_abandoned_total[5m])) * 60", "sessions abandoned")], "short", 12, y))
    y += 8
    p.append(timeseries("k6 VUs", [("sum(k6_vus)", "busy"), ("sum(k6_vus_max)", "allocated")], "short", 0, y, w=12, h=6))
    p.append(timeseries("Requests per second sent by k6", [("sum(rate(k6_http_reqs_total[2m]))", "requests")],
                        "reqps", 12, y, w=12, h=6))
    return dashboard("faultline-platform", "Faultline / Platform health", p, ["faultline", "platform"],
                     desc="Faultline's own monitoring and the simulated customers.")


def render() -> dict[str, str]:
    return {name: json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
            for name, build in (("slo", slo_dashboard), ("shop", shop_dashboard), ("platform", platform_dashboard))}


if __name__ == "__main__":
    import sys
    OUT.mkdir(exist_ok=True)
    stale = []
    for name, content in render().items():
        path = OUT / f"{name}.json"
        if "--check" in sys.argv:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(path.name)
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
            print(f"wrote {path.relative_to(OUT.parent.parent.parent)}")
    if stale:
        sys.exit(f"dashboards out of date: {', '.join(stale)}. Run: python monitoring/grafana/build_dashboards.py")
