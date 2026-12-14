# web-01: nginx serving a static page, plus the OpenOps agent.
# Built by `make demo` before this image (see deploy/images/agent-base).
ARG BASE_IMAGE=openops-demo/agent-base:dev
FROM ${BASE_IMAGE}
RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx \
    && rm -rf /var/lib/apt/lists/*
COPY web/agent.toml /etc/openops/agent.toml
COPY web/entrypoint.sh /usr/local/bin/entrypoint.sh
# -g: forward stop signals to the whole process group, so the service shuts down cleanly too.
ENTRYPOINT ["tini", "-g", "--", "/usr/local/bin/entrypoint.sh"]
