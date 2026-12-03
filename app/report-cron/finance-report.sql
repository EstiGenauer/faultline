-- "Finance report" (02 §2.1): a heavy, naive query run every 15 minutes by the
-- report-cron CronJob. It is background NOISE: it shows up in the Postgres slow-query
-- log (log_min_duration_statement = 500 ms) and later as a PostgresSlowQueries warning,
-- but it never hurts customers. Learners must learn to rule it out (03 S1 noise).
--
-- Bounded on purpose: it reads at most the 2000 newest order lines and re-scans them
-- 80,000 times, so its cost stays roughly constant once traffic exists: ~45 s of one
-- CPU core every 15 min (measured R9: 60,000 re-scans took 33 s). Long enough that a
-- 30 s metrics scrape always sees it (PostgresSlowQueries), short of hurting checkout.
SET statement_timeout = '120s';
SET application_name = 'finance-report';

WITH recent AS (
    SELECT o.created_at, o.coupon_code, o.total_cents, ci.qty
    FROM orders o
    JOIN cart_items ci ON ci.cart_id = o.cart_id
    ORDER BY o.created_at DESC
    LIMIT 2000
)
SELECT date_trunc('hour', r.created_at)  AS hour,
       coalesce(r.coupon_code, '-')       AS coupon,
       count(*) / 80000                   AS order_lines,
       sum(r.total_cents) / 80000         AS revenue_cents,
       sum(r.qty) / 80000                 AS items
FROM recent r
CROSS JOIN generate_series(1, 80000) AS naive_rescan
GROUP BY 1, 2
ORDER BY 1 DESC, 2
LIMIT 50;
