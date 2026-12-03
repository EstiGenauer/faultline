// Simulated customer behaviour (03 §1.3, §5).
//
// Customers browse, build a cart, sometimes try a coupon, and pay. Like real people
// they make mistakes (old product links, mistyped or expired coupons: background 4xx),
// give up on a slow page after 3 s (the edge records 499), and retry a failed payment
// up to twice with a random pause. Retries add load during an incident, as in real life.

import http from 'k6/http';
import { sleep } from 'k6';
import { Counter } from 'k6/metrics';
import { BASE_URL, SHOP_HOST } from './config.js';

// A customer stops waiting after this long (03 §1.3). Not a safety cap: limits.json holds those.
export const PATIENCE = __ENV.CUSTOMER_PATIENCE || '3s';

const sessionsAbandoned = new Counter('faultline_sessions_abandoned');
const checkoutRetries = new Counter('faultline_checkout_retries');
const duplicatePaymentAttempts = new Counter('faultline_duplicate_payment_attempts');
const checkoutsGivenUp = new Counter('faultline_checkouts_given_up');
const ordersPaid = new Counter('faultline_orders_paid');

// What the catalogue looks like from outside (app/db/schema.sql).
const PRODUCT_IDS = Array.from({ length: 24 }, (_, i) => i + 1);
const RETIRED_PRODUCT_IDS = [301, 302, 317, 340, 355, 402, 415]; // old links from search engines -> 404
const VALID_COUPONS = ['WELCOME10', 'ONCALL15', 'NIGHTOWL20'];
const EXPIRED_COUPONS = ['SUMMER25', 'LAUNCH30', 'SPRING15'];
const MISTYPED_COUPONS = ['WELCOM10', 'ONCAL15', 'NIGHTOWL2O', 'SUMER25', 'welcome 10'];

// Customers arrive with ordinary browsers. The shop never sees the word "k6".
const USER_AGENTS = [
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15',
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1',
  'Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36',
  'Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0',
];

// 4xx is a normal answer (a missing product, an expired coupon), not a failed request.
const EXPECTED = http.expectedStatuses({ min: 200, max: 499 });

export const randInt = (min, max) => min + Math.floor(Math.random() * (max - min + 1));
export const pick = (list) => list[Math.floor(Math.random() * list.length)];
export const chance = (p) => Math.random() < p;
const think = (minS, maxS) => sleep(minS + Math.random() * (maxS - minS));
const randomKey = () => Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('');

// Status 0 means no answer: the customer gave up waiting, or the connection failed.
const noAnswer = (res) => res.status === 0;
const serverError = (res) => res.status >= 500 || res.status === 429 || res.status === 0;

export class Customer {
  constructor(population = 5000) {
    this.id = `cust-${randInt(1, population)}`;
    this.userAgent = pick(USER_AGENTS);
  }

  // name = the route template, so metrics group /products/7 and /products/12 together.
  request(method, path, name, body = null, wantBody = false) {
    const headers = { 'User-Agent': this.userAgent, Accept: 'application/json' };
    if (SHOP_HOST) headers.Host = SHOP_HOST;
    if (body !== null) headers['Content-Type'] = 'application/json';
    const params = {
      headers,
      timeout: PATIENCE,
      tags: { name },
      responseCallback: EXPECTED,
      responseType: wantBody ? 'text' : 'none',
    };
    return http.request(method, `${BASE_URL}${path}`, body === null ? null : JSON.stringify(body), params);
  }

  // Look at the catalogue and a few products. Returns false if the customer left.
  browse(productViews) {
    const list = this.request('GET', `/products?limit=${pick([12, 24, 24, 50])}`, '/products');
    if (noAnswer(list)) return this.leave();
    think(1, 4);
    for (let i = 0; i < productViews; i++) {
      const id = chance(0.04) ? pick(RETIRED_PRODUCT_IDS) : pick(PRODUCT_IDS);
      const res = this.request('GET', `/products/${id}`, '/products/{id}');
      if (noAnswer(res)) return this.leave();
      think(1, 5);
    }
    return true;
  }

  // Build a cart, maybe apply a coupon, and pay.
  buy({ couponRate = 0.3, badCouponRate = 0.2 } = {}) {
    if (!this.browse(randInt(1, 2))) return;

    const used = new Set();
    const items = [];
    for (let i = randInt(1, 3); i > 0; i--) {
      const id = pick(PRODUCT_IDS);
      if (!used.has(id)) { used.add(id); items.push({ product_id: id, qty: randInt(1, 2) }); }
    }
    const cart = this.request('POST', '/cart', '/cart', { customer_id: this.id, items }, true);
    if (cart.status !== 201) return this.leave();
    const cartId = cart.json('cart_id');
    think(1, 3);

    let coupon = null;
    if (chance(couponRate)) {
      const code = chance(badCouponRate) ? pick(chance(0.5) ? EXPIRED_COUPONS : MISTYPED_COUPONS) : pick(VALID_COUPONS);
      const res = this.request('POST', '/coupons/validate', '/coupons/validate', { code });
      if (noAnswer(res)) return this.leave();
      if (res.status === 200) coupon = code;
      else if (chance(0.3)) return this.leave(); // no discount, no purchase
      think(1, 3);
    }

    this.pay(cartId, coupon);
  }

  // Pay, retrying up to twice. A definite failure (5xx) is a new attempt with a new
  // idempotency key. No answer at all means the customer does not know whether they
  // were charged: they press "Pay" again with the same key (a duplicate attempt).
  pay(cartId, coupon) {
    let key = randomKey();
    for (let attempt = 0; ; attempt++) {
      const body = { cart_id: cartId, idempotency_key: key };
      if (coupon) body.coupon_code = coupon;
      const res = this.request('POST', '/checkout', '/checkout', body, true);
      if (res.status === 200 || res.status === 201) {
        if (res.json('status') === 'paid') ordersPaid.add(1);
        return;
      }
      if (!serverError(res)) return; // 4xx: the customer's own problem, no retry
      if (attempt >= 2) { checkoutsGivenUp.add(1); return; }
      checkoutRetries.add(1);
      if (noAnswer(res)) duplicatePaymentAttempts.add(1);
      else key = randomKey();
      think(1, 4); // jitter: people do not all press "Pay" again at the same moment
    }
  }

  leave() {
    sessionsAbandoned.add(1);
    return false;
  }
}
