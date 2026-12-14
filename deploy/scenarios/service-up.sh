#!/usr/bin/env bash
source "$(dirname "$0")/_lib.sh"
case "$SERVER" in
  web-01) in_server nginx ;;
  api-01) "${compose[@]}" exec -d api-01 demo-api /opt/api/app.py ;;
  db-01)  in_server sh -c 'pg_ctlcluster "$(ls /etc/postgresql)" main start' ;;
esac
echo "Service started again on $SERVER."
