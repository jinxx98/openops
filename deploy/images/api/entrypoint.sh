#!/bin/sh
# Start the demo API in the background, then run the given command or the agent.
set -e
demo-api /opt/api/app.py &
if [ "$#" -gt 0 ]; then exec "$@"; fi
exec openops-agent run --config /etc/openops/agent.toml
