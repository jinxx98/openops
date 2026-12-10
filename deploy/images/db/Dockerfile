# db-01: PostgreSQL from the Ubuntu archive, plus the OpenOps agent.
FROM base
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql \
    && rm -rf /var/lib/apt/lists/*
COPY db/agent.toml /etc/openops/agent.toml
COPY db/entrypoint.sh /usr/local/bin/entrypoint.sh
ENTRYPOINT ["tini", "--", "/usr/local/bin/entrypoint.sh"]
