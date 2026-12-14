#!/usr/bin/env bash
source "$(dirname "$0")/_lib.sh"
in_server rm -f /data/fill
echo "/data cleared on $SERVER."
