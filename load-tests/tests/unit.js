// Offline unit tests for the cap guard and the day/night curve. No network.
//   k6 run --no-usage-report -q load-tests/tests/unit.js   (make test runs it if k6 is installed)
// Not deployed to the cluster (scripts/traffic.sh skips tests/).

import { check } from 'k6';
import { durationSeconds, withLimits } from '../lib/config.js';
import { dayFactor, dayNightStages, expectedPerSecond, phaseAt } from '../lib/curve.js';

export const options = {
  iterations: 1,
  thresholds: { checks: ['rate==1'] },
};

const LIMITS = { maxVUs: 120, maxRPS: 60, maxDurationMinutes: 1440 };

const arrival = (over = {}) => Object.assign({
  executor: 'constant-arrival-rate', rate: 10, timeUnit: '1s', duration: '10m', preAllocatedVUs: 5, maxVUs: 10,
}, over);

const throws = (fn, text) => {
  try { fn(); } catch (e) { return String(e.message || e).includes(text); }
  return false;
};

const near = (a, b) => Math.abs(a - b) < 1e-9;

export default function () {
  check(null, {
    'duration: 1h30m = 5400 s': () => durationSeconds('1h30m') === 5400,
    'duration: 2m30s = 150 s': () => durationSeconds('2m30s') === 150,
    'duration: garbage is rejected': () => throws(() => durationSeconds('10 minutes'), 'cannot parse'),

    'caps: a valid profile passes and gets rps = maxRPS': () =>
      withLimits({ scenarios: { a: arrival() } }, LIMITS).rps === 60,
    'caps: systemTags drop the url tag': () =>
      !withLimits({ scenarios: { a: arrival() } }, LIMITS).systemTags.includes('url'),
    'caps: too many VUs in total': () =>
      throws(() => withLimits({ scenarios: { a: arrival({ maxVUs: 70 }), b: arrival({ maxVUs: 60 }) } }, LIMITS), 'VUs'),
    'caps: too long': () =>
      throws(() => withLimits({ scenarios: { a: arrival({ duration: '25h' }) } }, LIMITS), 'cap is 1440 min'),
    'caps: startTime counts towards the length': () =>
      throws(() => withLimits({ scenarios: { a: arrival({ duration: '20h', startTime: '5h' }) } }, LIMITS), 'cap is 1440 min'),
    'caps: rps above the cap': () =>
      throws(() => withLimits({ rps: 500, scenarios: { a: arrival() } }, LIMITS), 'rps 500'),
    'caps: a lower rps is kept': () =>
      withLimits({ rps: 20, scenarios: { a: arrival() } }, LIMITS).rps === 20,
    'caps: arrival-rate without maxVUs': () =>
      throws(() => withLimits({ scenarios: { a: arrival({ maxVUs: undefined }) } }, LIMITS), 'must set maxVUs'),
    'caps: open-ended executor refused': () =>
      throws(() => withLimits({ scenarios: { a: { executor: 'per-vu-iterations', vus: 1, iterations: 1e9 } } }, LIMITS), 'fixed duration'),
    'caps: top-level vus refused': () =>
      throws(() => withLimits({ vus: 5, duration: '1m', scenarios: { a: arrival() } }, LIMITS), 'options.scenarios'),
    'caps: missing limits key refused': () =>
      throws(() => withLimits({ scenarios: { a: arrival() } }, { maxVUs: 1, maxRPS: 1 }), 'maxDurationMinutes'),

    'curve: midnight = trough': () => near(dayFactor(0, 0.4), 0.4),
    'curve: noon = peak': () => near(dayFactor(0.5, 0.4), 1),
    'curve: phase follows the wall clock': () => near(phaseAt(90 * 60 * 1000, 60), 0.5),
    'curve: expected rate at noon': () => near(expectedPerSecond(96, 0.4, 60, 30 * 60 * 1000), 1.6),
    'curve: one day of 2-min stages = 30 stages': () =>
      dayNightStages({ peakPerMinute: 96, trough: 0.4, periodMinutes: 60, cycles: 1, stepMinutes: 2, startMs: 0 }).stages.length === 30,
    'curve: starts at the trough at midnight': () =>
      dayNightStages({ peakPerMinute: 100, trough: 0.4, periodMinutes: 60, cycles: 1, stepMinutes: 2, startMs: 0 }).startRate === 40,
    'curve: peak stage reaches the peak': () =>
      Math.max(...dayNightStages({ peakPerMinute: 100, trough: 0.4, periodMinutes: 60, cycles: 1, stepMinutes: 2, startMs: 0 }).stages.map((s) => s.target)) === 100,
    // The traffic guard (03 §1.4): checkout >= 150 per 5 min even at midnight.
    'curve: baseline checkout at midnight stays above the guard': () =>
      expectedPerSecond(96, 0.4, 60, 0) * 300 >= 150 * 1.2,
  });
}
