#!/bin/sh
# Start nginx (it daemonises), then run the given command or the agent.
# nginx runs in its own session, so the trap asks it to finish open requests and exit
# before the agent stops.
set -e
nginx
if [ "$#" -gt 0 ]; then exec "$@"; fi

openops-agent run --config /etc/openops/agent.toml &
agent=$!
trap 'nginx -s quit; kill -TERM "$agent" 2>/dev/null' TERM INT
wait "$agent" || wait "$agent"
