#!/usr/bin/env bash
# Stop the whole server (service and agent). Undo with scenario-online.
source "$(dirname "$0")/_lib.sh"
"${compose[@]}" stop "$SERVER"
echo "$SERVER stopped: it sends nothing until scenario-online."
