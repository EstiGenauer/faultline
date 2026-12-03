// A-06 negative test: from inside the k6 pod, the shop ingress must answer and
// everything else must be unreachable (02 §3.3). Run by scripts/traffic.sh:
//   kubectl -n traffic exec deploy/k6 -- k6 run -q /scripts/checks/egress.js
// Exits non-zero if any check fails.
// Control measured in R8: from a pod without this policy, both 1.1.1.1 URLs answer (HTTP 403).

import http from 'k6/http';
import { check } from 'k6';
import { BASE_URL, SHOP_HOST } from '../lib/config.js';

export const options = {
  iterations: 1,
  // Without this an allowed Kubernetes API would still fail on its self-signed
  // certificate and look "blocked".
  insecureSkipTLSVerify: true,
  thresholds: { checks: ['rate==1'] },
};

// "Blocked" must mean the connection itself was stopped (refused or timed out by the
// NetworkPolicy). A DNS failure (k6 error codes 1100-1199) proves nothing about the
// fence, so it never counts as blocked: targets below are IP addresses or in-cluster
// names that always resolve.
const blocked = (url) => {
  const res = http.get(url, { timeout: '5s', responseCallback: http.expectedStatuses(0) });
  const dnsError = res.error_code >= 1100 && res.error_code < 1200;
  if (res.status === 0 && dnsError) console.warn(`${url}: DNS failed, so this check cannot prove the fence`);
  return res.status === 0 && !dnsError;
};

export default function () {
  const shop = http.get(`${BASE_URL}/products?limit=1`, {
    timeout: '5s',
    headers: SHOP_HOST ? { Host: SHOP_HOST } : {},
  });
  check(shop, { 'shop ingress answers': (r) => r.status === 200 });

  check(null, {
    'internet (https by IP) is blocked': () => blocked('https://1.1.1.1/'),
    'internet (http by IP) is blocked': () => blocked('http://1.1.1.1/'),
    // Each target below answers HTTP if it is reachable, so "no answer" really means blocked.
    'shop api Service directly is blocked': () => blocked('http://api.shop.svc.cluster.local/products?limit=1'),
    'Kubernetes API is blocked': () => blocked('https://kubernetes.default.svc/version'),
  });
}
