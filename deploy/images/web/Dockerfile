# web-01: nginx serving a static page, plus the OpenOps agent.
FROM base
RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx \
    && rm -rf /var/lib/apt/lists/*
COPY web/agent.toml /etc/openops/agent.toml
COPY web/entrypoint.sh /usr/local/bin/entrypoint.sh
ENTRYPOINT ["tini", "--", "/usr/local/bin/entrypoint.sh"]
