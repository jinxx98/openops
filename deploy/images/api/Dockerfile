# api-01: a small Python HTTP API, plus the OpenOps agent.
FROM base
# A dedicated name for the API interpreter, so the process check does not match the agent.
RUN ln -s /usr/bin/python3 /usr/local/bin/demo-api
COPY api/app.py /opt/api/app.py
COPY api/agent.toml /etc/openops/agent.toml
COPY api/entrypoint.sh /usr/local/bin/entrypoint.sh
ENTRYPOINT ["tini", "--", "/usr/local/bin/entrypoint.sh"]
