#!/usr/bin/env bash
# Real CPU load: two busy workers for 120 s against a 1-CPU limit.
source "$(dirname "$0")/_lib.sh"
"${compose[@]}" exec -d "$SERVER" stress-ng --cpu 2 --timeout 120s
echo "CPU load started on $SERVER for 120 s (stop early: make scenario-stop SERVER=$SERVER)."
