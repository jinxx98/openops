#!/usr/bin/env bash
# Fill the 100 MiB /data tmpfs to about 95 %. Undo with: make scenario-disk-clear SERVER=...
source "$(dirname "$0")/_lib.sh"
in_server fallocate -l 95M /data/fill
in_server df -h /data | tail -1
