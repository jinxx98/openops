#!/usr/bin/env bash
# Stop the backend for 45 s: agents buffer samples and deliver the backlog afterwards.
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -f compose.demo.yaml)
"${compose[@]}" stop backend
echo "Backend stopped; waiting 45 s while agents buffer..."
sleep 45
"${compose[@]}" start backend
echo "Backend started; agents deliver their backlog at their next retry."
