#!/usr/bin/env bash
# make traffic — deploy the simulated customers (k6 baseline) into ns: traffic and
# prove the network fence: k6 reaches the shop's edge and nothing else (A-06).
# Safe to run again. A change under load-tests/ restarts k6 with the new scripts.
source "$(dirname "$0")/lib.sh"

require_tools
cluster_exists || fail "no cluster. Run 'make up' first."
kc -n shop get deployment/api >/dev/null 2>&1 || fail "the shop is not deployed. Run 'make shop' first."

# 1. Every script must be mounted. ConfigMap keys cannot hold "/", so
#    load-tests/lib/curve.js becomes the key lib.curve.js; k6.yaml maps it back.
files=()
while IFS= read -r f; do files+=("$f"); done < <(cd load-tests && find . -type f \( -name '*.js' -o -name '*.json' \) -not -path './tests/*' | sed 's|^\./||' | sort)
from_file=()
for f in "${files[@]}"; do
  key="${f//\//.}"
  grep -q "key: ${key}, path: ${f} }" infra/k8s/base/traffic/k6.yaml \
    || fail "load-tests/${f} is not mounted: add '- { key: ${key}, path: ${f} }' to infra/k8s/base/traffic/k6.yaml"
  from_file+=("--from-file=${key}=load-tests/${f}")
done

# 2. Scripts ConfigMap, then the policies and the Deployment.
log "deploying simulated customers (ns: traffic)"
kc -n traffic create configmap k6-scripts "${from_file[@]}" --dry-run=client -o yaml | kc apply -f - >/dev/null
kc apply -k infra/k8s/base/traffic >/dev/null

# A ConfigMap change alone does not restart a pod. Stamp the scripts' hash on the
# pod template: a new hash means a rollout, the same hash changes nothing.
sha="$(cat "${files[@]/#/load-tests/}" | sha256sum | cut -c1-16)"
kc -n traffic patch deployment/k6 --type merge \
  -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"faultline.dev/scripts-sha\":\"${sha}\"}}}}}" >/dev/null
kc -n traffic rollout status deployment/k6 --timeout=300s >/dev/null \
  || fail "k6 not ready. Try: kubectl -n traffic logs deploy/k6"
ok "k6 baseline running (scripts ${sha})"

# 3. A-06: the fence must hold. Runs a second, tiny k6 inside the same pod, so it
#    is subject to exactly the same NetworkPolicy.
log "checking the network fence (k6 -> shop only)"
if kc -n traffic exec deploy/k6 -- k6 run --no-usage-report -q /scripts/checks/egress.js; then
  ok "k6 reaches the shop edge and nothing else"
else
  # Fail safe: customers that can reach more than the shop do not keep running.
  kc -n traffic scale deployment/k6 --replicas=0 >/dev/null
  fail "network fence check failed (see the checks above). k6 was scaled to 0; fix the policy, then run 'make traffic' again"
fi
