#!/bin/sh
# Start the packaged PostgreSQL cluster, then run the given command or the agent.
# pg_ctlcluster daemonises PostgreSQL into its own session, so it does not receive the
# container's stop signal: the trap shuts it down cleanly before the agent exits.
set -e
version="$(ls /etc/postgresql)"
pg_ctlcluster "$version" main start
if [ "$#" -gt 0 ]; then exec "$@"; fi

openops-agent run --config /etc/openops/agent.toml &
agent=$!
trap 'pg_ctlcluster "$version" main stop --mode fast; kill -TERM "$agent" 2>/dev/null' TERM INT
wait "$agent" || wait "$agent"
