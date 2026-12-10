#!/usr/bin/env bash
# Real network traffic: web-01 downloads 50 MB payloads from api-01 for 60 s.
source "$(dirname "$0")/_lib.sh"
"${compose[@]}" exec -d web-01 sh -c \
  'end=$(($(date +%s) + 60)); while [ "$(date +%s)" -lt "$end" ]; do curl -s -o /dev/null "http://api-01:8080/payload?size=50000000"; done'
echo "web-01 is downloading from api-01 for 60 s."
