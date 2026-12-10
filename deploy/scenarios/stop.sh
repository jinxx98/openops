#!/usr/bin/env bash
# Stop any load generator started by a scenario.
source "$(dirname "$0")/_lib.sh"
in_server pkill -x stress-ng || true
echo "Load generators stopped on $SERVER."
