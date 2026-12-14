# OpenOps agent

Python agent that reads metrics and service health on a Linux server and sends
them to the OpenOps backend. It uses only the Python standard library.

```sh
uv sync
uv run openops-agent collect --once          # print one sample
uv run openops-agent run --config agent.toml # collect and send until stopped
```

The commands only work on Linux. Configuration, output fields, delivery rules
and the host/cgroup scope are described in the
[agent reference](../docs/reference/agent.md); an example configuration is in
[examples/agent.toml](examples/agent.toml).
