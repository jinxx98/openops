#!/usr/bin/env bash
# Verifies that the agent detects cgroup v2 limits and reports container-scoped values.
#   Case 1: --cpus 0.5 --memory 512m under CPU and memory load -> cgroup scope, values within limits.
#   Case 2: --cpus 0.5 with a 25 % single-core load -> about 50 % of the limit (proves normalisation;
#           a clamped full load alone could hide a wrong divisor).
#   Case 3: no limits -> host scope (no false positive).
# Set STRESS=0 to run case 1 without load (the CPU and memory assertions must then fail).
set -euo pipefail

cd "$(dirname "$0")/.."
IMAGE=openops-agent-verify
LIMITED=openops-verify-limited
PARTIAL=openops-verify-partial
UNLIMITED=openops-verify-unlimited
STRESS="${STRESS:-1}"

cleanup() { docker rm -f "$LIMITED" "$PARTIAL" "$UNLIMITED" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup

docker build --quiet --file Dockerfile.verify --tag "$IMAGE" . >/dev/null

echo "== Case 1: limited container (--cpus 0.5 --memory 512m), stress=$STRESS"
docker run --detach --name "$LIMITED" --cpus 0.5 --memory 512m "$IMAGE" >/dev/null
if [ "$STRESS" = "1" ]; then
  docker exec --detach "$LIMITED" stress-ng --cpu 2 --timeout 30s
  docker exec --detach "$LIMITED" stress-ng --vm 1 --vm-bytes 256M --vm-keep --timeout 30s
fi
sleep 5
echo "cgroup files inside the container: cpu.max=[$(docker exec "$LIMITED" cat /sys/fs/cgroup/cpu.max)] memory.max=[$(docker exec "$LIMITED" cat /sys/fs/cgroup/memory.max)]"
limited_json="$(docker exec "$LIMITED" openops-agent collect --once --interval 3)"
echo "$limited_json"
python3 - "$limited_json" <<'PY'
import json, sys
s = json.loads(sys.argv[1])
MiB = 1024 * 1024
checks = {
    "scope is cgroup": s["scope"] == "cgroup",
    "cpu_limit is 0.5 from the cgroup": s["cpu_limit"] == 0.5 and s["cpu_limit_source"] == "cgroup",
    "85 <= cpu_pct <= 100": s["cpu_pct"] is not None and 85 <= s["cpu_pct"] <= 100,
    "mem_limit is 512 MiB from the cgroup": s["mem_limit_bytes"] == 512 * MiB and s["mem_limit_source"] == "cgroup",
    "200 MiB <= mem_used <= 512 MiB": s["mem_used_bytes"] is not None and 200 * MiB <= s["mem_used_bytes"] <= 512 * MiB,
    "init_uptime < 120 s": s["init_uptime_s"] is not None and s["init_uptime_s"] < 120,
    "init_uptime < host_uptime": s["init_uptime_s"] < s["host_uptime_s"],
    "no errors": s["errors"] == {},
}
for name, ok in checks.items():
    print(("PASS " if ok else "FAIL ") + name)
sys.exit(0 if all(checks.values()) else 1)
PY

echo "== Case 2: partial load (--cpus 0.5, one worker at 25 % of a core)"
docker run --detach --name "$PARTIAL" --cpus 0.5 "$IMAGE" >/dev/null
docker exec --detach "$PARTIAL" stress-ng --cpu 1 --cpu-load 25 --timeout 30s
sleep 5
partial_json="$(docker exec "$PARTIAL" openops-agent collect --once --interval 5)"
python3 - "$partial_json" <<'PY'
import json, sys
s = json.loads(sys.argv[1])
print(f"cpu_pct={s['cpu_pct']} cpu_limit={s['cpu_limit']} mem_limit_source={s['mem_limit_source']}")
checks = {
    "35 <= cpu_pct <= 65 (25 % of a core = 50 % of 0.5 CPU)": s["cpu_pct"] is not None and 35 <= s["cpu_pct"] <= 65,
    "memory limit marked as host fallback": s["mem_limit_source"] == "host",
}
for name, ok in checks.items():
    print(("PASS " if ok else "FAIL ") + name)
sys.exit(0 if all(checks.values()) else 1)
PY

echo "== Case 3: unlimited container"
docker run --detach --name "$UNLIMITED" "$IMAGE" >/dev/null
echo "cgroup files inside the container: cpu.max=[$(docker exec "$UNLIMITED" cat /sys/fs/cgroup/cpu.max)] memory.max=[$(docker exec "$UNLIMITED" cat /sys/fs/cgroup/memory.max)]"
unlimited_json="$(docker exec "$UNLIMITED" openops-agent collect --once --interval 1)"
python3 - "$unlimited_json" <<'PY'
import json, sys
s = json.loads(sys.argv[1])
checks = {
    "scope is host": s["scope"] == "host",
    "cpu_limit is null": s["cpu_limit"] is None,
    "memory limit is the host total": s["mem_limit_source"] == "host",
    "cpu_pct measured": s["cpu_pct"] is not None,
    "no errors": s["errors"] == {},
}
for name, ok in checks.items():
    print(("PASS " if ok else "FAIL ") + name)
sys.exit(0 if all(checks.values()) else 1)
PY
echo "All container checks passed."
