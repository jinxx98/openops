# api-01: a small Python HTTP API, plus the OpenOps agent.
# Built by `make demo` before this image (see deploy/images/agent-base).
ARG BASE_IMAGE=openops-demo/agent-base:dev
FROM ${BASE_IMAGE}
# A dedicated name for the API interpreter, so the process check does not match the agent.
RUN ln -s /usr/bin/python3 /usr/local/bin/demo-api
COPY api/app.py /opt/api/app.py
COPY api/agent.toml /etc/openops/agent.toml
COPY api/entrypoint.sh /usr/local/bin/entrypoint.sh
# -g: forward stop signals to the whole process group, so the service shuts down cleanly too.
ENTRYPOINT ["tini", "-g", "--", "/usr/local/bin/entrypoint.sh"]
