#!/usr/bin/env bash
# Real memory pressure sized from the container's actual headroom, so the OOM killer
# never has to pick the service: load = min(300 MiB, limit - current - 128 MiB margin).
source "$(dirname "$0")/_lib.sh"
current=$(in_server cat /sys/fs/cgroup/memory.current)
limit=$(in_server cat /sys/fs/cgroup/memory.max)
mib=$((1024 * 1024))
headroom=$(((limit - current) / mib - 128))
load=$((headroom < 300 ? headroom : 300))
if [ "$load" -lt 150 ]; then
  echo "Only $headroom MiB of headroom on $SERVER: not starting, to avoid an OOM kill." >&2
  exit 1
fi
"${compose[@]}" exec -d "$SERVER" stress-ng --vm 1 --vm-bytes "${load}M" --vm-keep --timeout 120s
echo "Memory load of ${load} MiB started on $SERVER for 120 s (in use before: $((current / mib)) MiB of $((limit / mib)) MiB)."
