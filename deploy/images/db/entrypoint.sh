#!/bin/sh
# Start the packaged PostgreSQL cluster, then run the given command or the agent.
set -e
pg_ctlcluster "$(ls /etc/postgresql)" main start
if [ "$#" -gt 0 ]; then exec "$@"; fi
exec openops-agent run --config /etc/openops/agent.toml
