#!/usr/bin/env bash
# Waits up to 75 s for every demo server to deliver real, cgroup-scoped samples, then checks them.
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -f compose.demo.yaml)
query="
SELECT s.name,
       count(m.ts),
       coalesce(bool_and(m.scope = 'cgroup'), false),
       coalesce(bool_and(m.cpu_limit = 1), false),
       coalesce(bool_and(m.mem_limit_bytes = 536870912), false),
       (SELECT count(DISTINCT d.mount) FROM disk_samples d
         WHERE d.server_id = s.id AND d.mount IN ('/', '/data')),
       (SELECT coalesce(max(d.total_bytes), 0) FROM disk_samples d
         WHERE d.server_id = s.id AND d.mount = '/data'),
       (SELECT coalesce(bool_and(c.ok), false) FROM service_checks c
         WHERE c.server_id = s.id
           AND c.ts = (SELECT max(ts) FROM service_checks WHERE server_id = s.id))
FROM servers s LEFT JOIN metric_samples m ON m.server_id = s.id
GROUP BY s.id, s.name ORDER BY s.name"

deadline=$((SECONDS + 75))
while :; do
  rows="$("${compose[@]}" exec -T db psql -U openops -d openops -tA -F '|' -c "$query")"
  ready=$(printf '%s\n' "$rows" | awk -F'|' '$2 >= 2' | wc -l | tr -d ' ')
  if [ "$ready" -ge 3 ] || [ "$SECONDS" -ge "$deadline" ]; then break; fi
  sleep 5
done

printf '%s\n' "$rows" | python3 -c '
import sys
MiB = 1024 * 1024
failed = False
rows = [line.split("|") for line in sys.stdin.read().split() if line]
names = {r[0] for r in rows}
if names != {"web-01", "api-01", "db-01"}:
    print(f"FAIL servers registered: {sorted(names)}"); failed = True
for name, n, cgroup, cpu, mem, mounts, data_total, checks in rows:
    results = {
        "at least 2 samples": int(n) >= 2,
        "scope cgroup": cgroup == "t",
        "cpu_limit 1": cpu == "t",
        "mem_limit 512 MiB": mem == "t",
        "/ and /data reported": int(mounts) == 2,
        "/data about 100 MiB": 95 * MiB <= int(data_total) <= 105 * MiB,
        "latest checks ok": checks == "t",
    }
    for label, ok in results.items():
        status = "PASS" if ok else "FAIL"
        print(f"{status} {name}: {label}")
        failed |= not ok
print("Demo check failed." if failed else "All demo checks passed.")
sys.exit(1 if failed else 0)
'
