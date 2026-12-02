-- Faultline Demo Shop: schema and seed data.
-- Runs once, when the Postgres data volume is empty (docker-entrypoint-initdb.d).
-- Table definitions must match app/api/src/faultline_api/db.py.

CREATE TABLE products (
    id           integer PRIMARY KEY,
    sku          varchar(32)  NOT NULL UNIQUE,
    name         varchar(200) NOT NULL,
    price_cents  integer      NOT NULL CHECK (price_cents > 0)
);

CREATE TABLE coupons (
    code         varchar(40) PRIMARY KEY,
    percent_off  integer     NOT NULL CHECK (percent_off BETWEEN 1 AND 90),
    expires_at   timestamptz NOT NULL
);

CREATE TABLE carts (
    id           varchar(36) PRIMARY KEY,
    customer_id  varchar(64) NOT NULL,
    total_cents  integer     NOT NULL,
    created_at   timestamptz NOT NULL
);

CREATE TABLE cart_items (
    cart_id          varchar(36) NOT NULL REFERENCES carts(id),
    product_id       integer     NOT NULL REFERENCES products(id),
    qty              integer     NOT NULL CHECK (qty > 0),
    unit_price_cents integer     NOT NULL,
    PRIMARY KEY (cart_id, product_id)
);

CREATE TABLE orders (
    id               varchar(36) PRIMARY KEY,
    cart_id          varchar(36) NOT NULL REFERENCES carts(id),
    customer_id      varchar(64) NOT NULL,
    idempotency_key  varchar(64) UNIQUE,
    coupon_code      varchar(40),
    total_cents      integer     NOT NULL,
    status           varchar(20) NOT NULL,
    payment_id       varchar(64),
    created_at       timestamptz NOT NULL,
    paid_at          timestamptz,
    confirmed_at     timestamptz
);

-- SLO-3 reads paid-but-unconfirmed orders constantly (03 §1.4).
CREATE INDEX orders_unconfirmed_idx ON orders (paid_at) WHERE paid_at IS NOT NULL AND confirmed_at IS NULL;
CREATE INDEX orders_paid_at_idx     ON orders (paid_at);

INSERT INTO products (id, sku, name, price_cents) VALUES
  (1,  'MUG-001',  'Faultline Mug: "It works on my machine"',     1490),
  (2,  'MUG-002',  'Pager Duty Mug (holds 3 coffees)',             1690),
  (3,  'TEE-001',  'T-shirt: "I survived the 3 AM page"',          2490),
  (4,  'TEE-002',  'T-shirt: "Blameless, not clueless"',           2490),
  (5,  'HOOD-001', 'Hoodie: kubectl get coffee',                   5490),
  (6,  'STK-001',  'Sticker pack: HTTP status codes',               690),
  (7,  'STK-002',  'Sticker: "Have you tried rolling back?"',       390),
  (8,  'BOOK-001', 'Notebook for post-mortem drafts',              1290),
  (9,  'BOOK-002', 'Runbook binder (empty, sadly)',                1990),
  (10, 'DESK-001', 'Desk lamp for night shifts',                   3990),
  (11, 'DESK-002', 'Rubber duck, senior edition',                   990),
  (12, 'DESK-003', 'Noise-cancelling headphones (simulated)',     19900),
  (13, 'BAG-001',  'On-call go-bag',                               7490),
  (14, 'CAP-001',  'Cap: "SLO-conscious"',                         1990),
  (15, 'SOCK-001', 'Socks: green dashboards',                       890),
  (16, 'SOCK-002', 'Socks: red dashboards',                         890),
  (17, 'POST-001', 'Poster: the four golden signals',              1490),
  (18, 'POST-002', 'Poster: blast radius chart',                   1490),
  (19, 'KEY-001',  'Mechanical keyboard (very loud)',             12900),
  (20, 'MOUSE-001','Mouse pad: error budget burn-down',            1190),
  (21, 'GIFT-025', 'Gift card 25',                                 2500),
  (22, 'GIFT-050', 'Gift card 50',                                 5000),
  (23, 'COF-001',  'Coffee beans, incident roast',                 1890),
  (24, 'TEA-001',  'Herbal tea for after the incident',             990);

INSERT INTO coupons (code, percent_off, expires_at) VALUES
  ('WELCOME10',   10, now() + interval '10 years'),
  ('ONCALL15',    15, now() + interval '10 years'),
  ('NIGHTOWL20',  20, now() + interval '10 years'),
  ('SUMMER25',    25, now() - interval '120 days'),
  ('LAUNCH30',    30, now() - interval '400 days'),
  ('SPRING15',    15, now() - interval '200 days');
