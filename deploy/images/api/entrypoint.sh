#!/bin/sh
# Start the demo API detached, then run the given command or the agent.
# The subshell exits at once, so the API is adopted by tini (PID 1), which reaps it
# if it dies; otherwise the agent would become its parent and it would linger as a zombie.
set -e
(demo-api /opt/api/app.py &)
if [ "$#" -gt 0 ]; then exec "$@"; fi
exec openops-agent run --config /etc/openops/agent.toml
