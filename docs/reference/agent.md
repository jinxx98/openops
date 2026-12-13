# Agent reference

The OpenOps agent reads system metrics and service health on a Linux server and
sends them to the OpenOps backend.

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

## `openops-agent run`

```sh
openops-agent run [--config PATH]
```

Collects a sample every `interval_s`, runs the configured service checks, and
sends samples to the backend until it receives `SIGTERM` or `SIGINT`. Logs go to
standard error. Without `--config`, `/etc/openops/agent.toml` is used if it
exists; environment variables override the file.

Exit codes: `0` stopped by a signal, `2` not running on Linux, `78` configuration
error (the message names the field). Values the backend would reject (for
example a check name over 64 characters) are configuration errors, so a bad
configuration cannot silently turn every batch into a rejected one.

### Configuration

See [`agent/examples/agent.toml`](../../agent/examples/agent.toml).

| Key (`[agent]`) | Environment | Default | Meaning |
|---|---|---|---|
| `backend_url` | `OPENOPS_BACKEND_URL` | required | Base URL of the backend. Must be `https://` unless the host is loopback or `allow_insecure_http` is set. |
| `api_key` / `api_key_file` | `OPENOPS_API_KEY` / `OPENOPS_API_KEY_FILE` | required | The server's key. Prefer a file readable only by the agent. Precedence, highest first: `OPENOPS_API_KEY`, `OPENOPS_API_KEY_FILE`, `api_key_file`, `api_key`. |
| `interval_s` | `OPENOPS_INTERVAL_S` | `15` | Seconds between samples, from 1 to 3600. |
| `mounts` | `OPENOPS_MOUNTS` (comma-separated) | `["/"]` | Mount points to report (at most 32). |
| `buffer_size` | | `240` | Samples kept while the backend is unreachable (one hour at 15 s). |
| `batch_size` | | `100` | Samples per request (1–500). |
| `read_timeout_s` | | `5` | Timeout of each network operation of a request (connect, send, each read), so a request to an unresponsive backend gives up after about this long. Must be positive. |
| `ca_bundle` | | system CAs | CA file for a backend certificate issued by a private CA. |
| `allow_insecure_http` | | `false` (boolean) | Allow `http://` to a non-loopback host. The API key then travels in clear text: use only on a trusted private network, such as the demo's Docker network. |

At most 32 `[[checks]]` entries; each has `name` (unique, up to 64 characters), `kind`, `target`, and optionally
`timeout_s` (default `2`) and `expect_status` (default `200`, `http` only):

| `kind` | `target` | Passes when |
|---|---|---|
| `process` | process name, e.g. `nginx` | a process with that name exists |
| `tcp` | `host:port` | a TCP connection succeeds within the timeout |
| `http` | URL | the response status equals `expect_status` (a 503 is a failed check, not an error) |
| `systemd` | unit name | `systemctl is-active` reports `active` (fails with `systemd not available` elsewhere) |

### Delivery

- Any `2xx` response means the batch is stored; the agent continues with the
  next batch.
- `413` (batch too large): the batch is halved and retried; a single sample that
  is still too large is dropped and logged.
- `422` (the backend will never accept the batch): the batch is dropped and the
  reason logged, so it cannot block newer samples.
- `401`/`403`, `429`, `5xx`, malformed responses, network errors and timeouts:
  samples are kept. The agent waits at least 5 s before the next attempt,
  doubling up to 5 minutes with ±20 % jitter; attempts are made at collection
  time, so with `interval_s = 15` the first retry happens about 15 s later.
  The backend answers `429` when a key sends more than its per-minute limit (see
  the [API reference](api.md)); the agent keeps the samples and uses its own
  backoff, without reading `Retry-After`. With the default settings the buffer
  holds about an hour of samples, so a throttled agent catches up without loss;
  with a small `buffer_size` and long backoff the oldest samples can be dropped.
- On `SIGTERM` the agent stops between batches; a request already in flight
  ends within `read_timeout_s`.
- A sample whose time is not later than the previous one (the system clock
  stepped back) is skipped and logged, because the backend rejects repeated
  timestamps.

**The buffer is in memory.** It survives a backend outage, but samples still in
it are lost if the agent restarts. When it is full, the oldest samples are
dropped first.

## Resource scope

At start-up the agent reads `/proc/self/cgroup`. If its **own** cgroup v2
directory has a CPU limit (`cpu.max`) or a memory limit (`memory.max`), the
sample's `scope` is `cgroup` and CPU and memory describe that cgroup. Otherwise
`scope` is `host`. The rule is the same for containers and for systemd units with
limits; there is no Docker-specific logic. If the cgroup files cannot be read, the
agent falls back to host scope and says so in `errors["scope"]`.

Scope and limits are detected when the agent starts: after changing a running
container's limits (for example with `docker update`), restart the agent. Limits
set only on a *parent* cgroup (for example a systemd slice around the agent's
unit) are not detected yet. See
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
| `interval_s` | seconds | The collection interval of `openops-agent run` (rounded up); `null` for `collect --once`. The backend stores it with the sample and uses it to decide when a server is offline and where the data has gaps. |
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
  "interval_s": 15,
  "checks": [
    { "name": "api-health", "kind": "http", "ok": true, "latency_ms": 2.4, "detail": "status 200" }
  ]
}
```
