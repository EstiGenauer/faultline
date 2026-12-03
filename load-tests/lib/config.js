// Shared settings and the hard-cap guard for every profile (02 §3.3).
//
// Every profile must pass its options through withLimits(). It throws during k6's
// init phase, so a profile that exceeds limits.json never sends a single request.
// The NetworkPolicy in ns traffic is the second, independent guard: even a
// broken script can only reach the shop ingress.

// Where customers send requests. In the cluster this is the Traefik service, and
// SHOP_HOST sets the Host header so the request matches the shop's routes.
export const BASE_URL = (__ENV.BASE_URL || 'http://shop.localhost:8080').replace(/\/$/, '');
export const SHOP_HOST = __ENV.SHOP_HOST || '';

// Labels sent with every metric. The default set includes the full URL, which
// would create one Prometheus series per product id. `name` holds the route
// template instead (see lib/customer.js).
const SYSTEM_TAGS = ['method', 'name', 'status', 'scenario', 'expected_response', 'error_code'];

const UNIT_SECONDS = { ms: 0.001, s: 1, m: 60, h: 3600 };

// "1h30m" -> 5400. Accepts k6 duration strings and plain seconds.
export function durationSeconds(value) {
  if (value === undefined || value === null || value === '') return 0;
  if (typeof value === 'number') return value;
  const parts = String(value).match(/(\d+(?:\.\d+)?)(ms|s|m|h)/g);
  if (!parts || parts.join('') !== String(value)) {
    throw new Error(`limits: cannot parse duration "${value}"`);
  }
  return parts.reduce((sum, part) => {
    const [, n, unit] = part.match(/(\d+(?:\.\d+)?)(ms|s|m|h)/);
    return sum + Number(n) * UNIT_SECONDS[unit];
  }, 0);
}

function scenarioSeconds(name, s) {
  let seconds;
  switch (s.executor) {
    case 'ramping-arrival-rate':
    case 'ramping-vus':
      seconds = (s.stages || []).reduce((sum, st) => sum + durationSeconds(st.duration), 0);
      break;
    case 'constant-arrival-rate':
    case 'constant-vus':
      seconds = durationSeconds(s.duration);
      break;
    default:
      // per-vu-iterations / shared-iterations can run without an end. Not allowed.
      throw new Error(`limits: scenario "${name}" uses executor "${s.executor}"; use an arrival-rate or *-vus executor with a fixed duration`);
  }
  if (!(seconds > 0)) throw new Error(`limits: scenario "${name}" has no duration`);
  return durationSeconds(s.startTime) + seconds;
}

function scenarioVUs(s) {
  if (s.executor.endsWith('arrival-rate')) return Math.max(s.preAllocatedVUs || 0, s.maxVUs || 0);
  if (s.executor === 'ramping-vus') {
    return Math.max(s.startVUs || 0, ...(s.stages || []).map((st) => st.target || 0));
  }
  return s.vus || 1;
}

// Checks a profile's options against limits.json and fills in the shared defaults.
// Returns the options so a profile can write: export const options = withLimits({...}, limits).
export function withLimits(options, limits) {
  for (const key of ['maxVUs', 'maxRPS', 'maxDurationMinutes']) {
    if (limits[key] === undefined) throw new Error(`limits: limits.json has no "${key}"`);
  }
  if (options.vus || options.duration || options.stages || options.iterations) {
    throw new Error('limits: define the load in options.scenarios, not with top-level vus/duration/stages/iterations');
  }
  const scenarios = options.scenarios || {};
  const names = Object.keys(scenarios);
  if (names.length === 0) throw new Error('limits: the profile defines no scenarios');

  let totalVUs = 0;
  let longest = 0;
  for (const name of names) {
    const s = scenarios[name];
    if (s.executor.endsWith('arrival-rate') && !s.maxVUs) {
      throw new Error(`limits: scenario "${name}" must set maxVUs`);
    }
    totalVUs += scenarioVUs(s);
    longest = Math.max(longest, scenarioSeconds(name, s));
  }
  if (totalVUs > limits.maxVUs) {
    throw new Error(`limits: scenarios use up to ${totalVUs} VUs, the cap is ${limits.maxVUs}`);
  }
  if (longest > limits.maxDurationMinutes * 60) {
    throw new Error(`limits: the profile runs ${Math.round(longest / 60)} min, the cap is ${limits.maxDurationMinutes} min`);
  }
  if (options.rps !== undefined && options.rps > limits.maxRPS) {
    throw new Error(`limits: rps ${options.rps} is above the cap ${limits.maxRPS}`);
  }

  return Object.assign({
    systemTags: SYSTEM_TAGS,
    discardResponseBodies: true, // a request that needs its body asks for it (lib/customer.js)
    noConnectionReuse: false,
  }, options, {
    rps: Math.min(options.rps || limits.maxRPS, limits.maxRPS), // k6 enforces this across all VUs
  });
}
