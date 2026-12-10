#!/usr/bin/env bash
source "$(dirname "$0")/_lib.sh"
"${compose[@]}" start "$SERVER"
echo "$SERVER started."
