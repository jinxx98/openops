# db-01: PostgreSQL from the Ubuntu archive, plus the OpenOps agent.
# Built by `make demo` before this image (see deploy/images/agent-base).
ARG BASE_IMAGE=openops-demo/agent-base:dev
FROM ${BASE_IMAGE}
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql \
    && rm -rf /var/lib/apt/lists/*
COPY db/agent.toml /etc/openops/agent.toml
COPY db/entrypoint.sh /usr/local/bin/entrypoint.sh
# -g: forward stop signals to the whole process group, so the service shuts down cleanly too.
ENTRYPOINT ["tini", "-g", "--", "/usr/local/bin/entrypoint.sh"]
