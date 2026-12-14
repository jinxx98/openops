#!/usr/bin/env bash
# Stop the server's service while the agent keeps running. Undo with scenario-service-up.
source "$(dirname "$0")/_lib.sh"
case "$SERVER" in
  web-01) in_server nginx -s stop ;;
  api-01) in_server pkill -x demo-api ;;
  db-01)  in_server sh -c 'pg_ctlcluster "$(ls /etc/postgresql)" main stop' ;;
esac
echo "Service stopped on $SERVER; its checks will fail from the next sample."
