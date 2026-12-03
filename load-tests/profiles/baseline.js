// Baseline: the shop's normal customers, always on (01 §4 P1, 03 §5).
//
// Two kinds of visitors follow a compressed day/night curve (one "day" = 60 min):
//   browsers - look at the catalogue and a few products, then leave
//   buyers   - browse, build a cart, maybe try a coupon, and pay
//
// Rates are sized for the SLO traffic guards (03 §1.4): at "midnight" checkout must
// stay above 150 requests per 5 min and browse above 600 per 5 min, so the night dip
// never silences a burn-rate page by accident.
//
//   per second           midnight    noon
//   buyer sessions         0.64      1.6     -> POST /checkout
//   browser sessions       1.0       2.5
//   GET /products*        ~4.5     ~11       (browse journey)
//   all requests          ~6       ~15
//
// The run lasts CYCLES days, then k6 exits and Kubernetes starts it again. Short runs
// keep k6's memory flat. The curve follows the wall clock, so a restart is seamless.

import { Gauge } from 'k6/metrics';
import { withLimits } from '../lib/config.js';
import { dayNightStages, expectedPerSecond } from '../lib/curve.js';
import { Customer, randInt } from '../lib/customer.js';

const limits = JSON.parse(open('../limits.json'));

const PERIOD_MINUTES = Number(__ENV.DAY_PERIOD_MINUTES || 60);
const CYCLES = Number(__ENV.CYCLES || 2);
const STEP_MINUTES = Number(__ENV.STEP_MINUTES || 2);
const TROUGH = 0.4; // midnight traffic as a share of noon
const BUYERS_PEAK_PER_MIN = 96; // 1.6 sessions/s at noon
const BROWSERS_PEAK_PER_MIN = 150; // 2.5 sessions/s at noon
const START_MS = Date.now();

const curve = (peakPerMinute) => dayNightStages({
  peakPerMinute,
  trough: TROUGH,
  periodMinutes: PERIOD_MINUTES,
  cycles: CYCLES,
  stepMinutes: STEP_MINUTES,
  startMs: START_MS,
});

export const options = withLimits({
  scenarios: {
    // Sessions last ~5-18 s (think time). Measured locally: ~35 VUs busy at noon in total.
    // Pre-allocating them avoids dropped sessions while k6 creates VUs on the fly.
    buyers: {
      executor: 'ramping-arrival-rate',
      exec: 'buyer',
      timeUnit: '1m',
      ...curve(BUYERS_PEAK_PER_MIN),
      preAllocatedVUs: 30,
      maxVUs: 60,
    },
    browsers: {
      executor: 'ramping-arrival-rate',
      exec: 'browser',
      timeUnit: '1m',
      ...curve(BROWSERS_PEAK_PER_MIN),
      preAllocatedVUs: 30,
      maxVUs: 50,
    },
  },
  // The baseline never fails on its own numbers. Alerting on the shop is Prometheus' job.
  thresholds: {},
}, limits);

// What the curve expects right now, in sessions per second. Prometheus compares it
// with what k6 actually started (TrafficGeneratorDegraded, 02 §4.3.1).
const expectedSessions = new Gauge('faultline_expected_sessions_per_second');

function recordExpected() {
  const now = Date.now();
  expectedSessions.add(
    expectedPerSecond(BUYERS_PEAK_PER_MIN, TROUGH, PERIOD_MINUTES, now)
    + expectedPerSecond(BROWSERS_PEAK_PER_MIN, TROUGH, PERIOD_MINUTES, now),
  );
}

export function buyer() {
  recordExpected();
  new Customer().buy({ couponRate: 0.3, badCouponRate: 0.2 });
}

export function browser() {
  recordExpected();
  new Customer().browse(randInt(1, 3));
}
