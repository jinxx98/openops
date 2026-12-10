# OpenOps agent

Python agent that reads metrics on a Linux server. It currently supports one-off
collection; sending samples to the OpenOps backend is planned.

```sh
uv sync
uv run openops-agent collect --once
```

The command only works on Linux. Options, output fields and the host/cgroup
scope rules are described in the [agent reference](../docs/reference/agent.md).
