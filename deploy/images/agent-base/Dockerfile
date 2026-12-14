# Shared base for the demo servers: Ubuntu 24.04 with the OpenOps agent and load tools.
# Build context: the repository root.
FROM ubuntu:24.04
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       python3 python3-venv tini stress-ng curl ca-certificates procps \
    && rm -rf /var/lib/apt/lists/*
COPY agent/pyproject.toml agent/README.md /tmp/agent/
COPY agent/src /tmp/agent/src
RUN python3 -m venv /opt/openops/venv \
    && /opt/openops/venv/bin/pip install --no-cache-dir /tmp/agent \
    && ln -s /opt/openops/venv/bin/openops-agent /usr/local/bin/openops-agent \
    && rm -rf /tmp/agent
