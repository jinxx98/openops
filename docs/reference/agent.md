# Agent reference

The OpenOps agent reads system metrics on a Linux server. This page describes
what exists today: one-off collection from the command line. Sending data to the
backend is not implemented yet.

## Requirements

- Linux with `/proc` (any modern distribution; tested on Ubuntu 24.04).
- Python 3.12 or later. No third-party runtime dependencies.
- cgroup v2 for container-aware values (default on current Ubuntu and Docker).
  Without it, values are reported in host scope.

## `openops-agent collect`

```sh
openops-agent collect --once [--mount PATH]... [--interval SECONDS]
```

| Option | Default | Meaning |
|---|---|---|
| `--once` | required | Print a single sample as JSON and exit. |
| `--mount PATH` | `/` | Mount point to report disk usage for. Repeat for several mounts. |
| `--interval SECONDS` | `1.0` | Time between the priming reading and the reported sample. CPU utilisation is computed over this interval. |

Exit codes: `0` success, `2` not running on Linux (`/proc` not found).

## Resource scope

At start-up the agent reads `/proc/self/cgroup`. If its **own** cgroup v2
directory has a CPU limit (`cpu.max`) or a memory limit (`memory.max`), the
sample's `scope` is `cgroup` and CPU and memory describe that cgroup. Otherwise
`scope` is `host`. The rule is the same for containers and for systemd units with
limits; there is no Docker-specific logic. If the cgroup files cannot be read, the
agent falls back to host scope and says so in `errors["scope"]`.

Limits set only on a *parent* cgroup (for example a systemd slice around the
agent's unit) are not detected yet. See
[ADR-0003](../adr/0003-cgroup-aware-metric-collection.md).

## Output fields

| Field | Unit | Meaning |
|---|---|---|
| `ts` | ISO 8601, UTC | Time the sample was taken. |
| `scope` | `host` \| `cgroup` | Scope of the CPU and memory values. |
| `cpu_pct` | % (0–100) | CPU used over the interval, relative to the scope: all host CPUs, or the cgroup's effective CPUs. `null` if it could not be computed (for example after a counter reset). |
| `cpu_limit` | CPUs | Effective CPUs of the cgroup (`cpu.max` quota ÷ period, else the cpuset size, else the CPU count). `null` in host scope. |
| `cpu_limit_source` | `cgroup` \| `host` | `cgroup` when `cpu_limit` comes from a CPU quota; `host` when the cgroup has no CPU quota and the value is the CPUs it can run on. `null` in host scope. |
| `mem_used_bytes` | bytes | Host: `MemTotal − MemAvailable`. Cgroup: `memory.current − inactive_file` (as `docker stats`). |
| `mem_limit_bytes` | bytes | Host: `MemTotal`. Cgroup: `memory.max`, or host `MemTotal` when the cgroup has no memory limit. |
| `mem_limit_source` | `cgroup` \| `host` | `cgroup` when `mem_limit_bytes` is the cgroup's `memory.max`; `host` when it is the host's `MemTotal` (host scope, or a cgroup without a memory limit). |
| `net_rx_bytes`, `net_tx_bytes` | bytes, cumulative | Sum over all interfaces except loopback, from `/proc/net/dev` (per network namespace). |
| `host_uptime_s` | seconds | Kernel uptime from `/proc/uptime`. Inside a container this is the host's. |
| `init_uptime_s` | seconds | Time since PID 1 of the agent's PID namespace started: the container's uptime inside a container, about the boot time on a host. |
| `agent_uptime_s` | seconds | Time since the agent process started collecting. |
| `disks` | list | One entry per mount: `mount`, `used_bytes`, `total_bytes` (from `statvfs`). |
| `system` | object | `hostname`, `os_name` (`PRETTY_NAME` from `/etc/os-release`), `kernel`, `agent_version`. |
| `checks` | list | Results of the configured service checks (see `openops-agent run`): `name`, `kind` (`process`, `tcp`, `http`, `systemd`), `ok`, `latency_ms` (`null` when not measured), `detail` (for example `status 503`, `connection refused`, `timed out`). Empty for `collect --once`. |
| `errors` | object | Metric groups that could not be read, with the reason. Keys: `scope`, `cpu`, `memory`, `network`, `uptime`, `init_uptime`, `disk:<mount>`. The rest of the sample is still reported. |

## Example

```json
{
  "ts": "2026-12-10T14:40:12Z",
  "scope": "cgroup",
  "cpu_pct": 97.8,
  "cpu_limit": 0.5,
  "cpu_limit_source": "cgroup",
  "mem_used_bytes": 271360000,
  "mem_limit_bytes": 536870912,
  "mem_limit_source": "cgroup",
  "net_rx_bytes": 1048576,
  "net_tx_bytes": 524288,
  "host_uptime_s": 86400.5,
  "init_uptime_s": 42.1,
  "agent_uptime_s": 3.0,
  "disks": [{ "mount": "/", "used_bytes": 2147483648, "total_bytes": 62277025792 }],
  "system": {
    "hostname": "api-01",
    "os_name": "Ubuntu 24.04.1 LTS",
    "kernel": "6.8.0-49-generic",
    "agent_version": "0.1.0.dev0"
  },
  "errors": {},
  "checks": [
    { "name": "api-health", "kind": "http", "ok": true, "latency_ms": 2.4, "detail": "status 200" }
  ]
}
```
