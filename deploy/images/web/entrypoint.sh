#!/bin/sh
# Start nginx (daemonises), then run the given command or the agent.
set -e
nginx
if [ "$#" -gt 0 ]; then exec "$@"; fi
exec openops-agent run --config /etc/openops/agent.toml
