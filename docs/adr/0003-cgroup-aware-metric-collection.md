# 0003 — cgroup-aware metric collection

- **Status:** Accepted
- **Date:** 2026-12-10 (amended 2026-12-10: host values read from `/proc` without
  psutil; limit provenance; scope limited to the agent's own cgroup)

## Context and problem

Inside a container, `/proc` describes the host kernel, not the container. Tools
such as psutil therefore report host CPU, memory and uptime even when the
process is limited to one CPU and 512 MB. The agent must report correct numbers
in containers **without** containing Docker-specific logic, because it must run
unchanged on a plain Ubuntu machine.

## Considered options

1. Host-level numbers everywhere (`/proc` or a library such as psutil), ignoring limits.
2. Docker-specific detection (for example the Docker API or `/.dockerenv`).
3. Generic cgroup v2 detection: if the process's cgroup has CPU or memory
   limits, read the cgroup files; otherwise read host values from `/proc`.

## Decision

Option 3. The agent reads `/proc/self/cgroup` and reports a **resource scope**
with every sample: `cgroup` when its own cgroup has a CPU or memory limit, `host`
otherwise. Host values are read directly from `/proc`, so the agent has no
runtime dependencies. Unreadable cgroup files fall back to host scope with an
error noted in the sample.

- **CPU:** the change in `usage_usec` from `cpu.stat` divided by
  (elapsed time × effective CPUs), where effective CPUs come from `cpu.max`,
  then `cpuset.cpus.effective`, then the CPU count.
- **Memory:** `memory.current` minus `inactive_file` from `memory.stat`, against
  `memory.max` (the same definition `docker stats` uses).
- **Limit provenance:** `cpu_limit_source` and `mem_limit_source` say whether
  each limit is the cgroup's own setting or the host total used as a fallback,
  so a CPU-only limit never presents host memory as a container limit.
- **Network:** `/proc/net/dev` is already per network namespace.
- **Disk:** reported per configured mount point.
- **Uptime:** host uptime and agent uptime are reported separately and labelled
  as such.

## Consequences

**Positive**

- Correct numbers in containers and in systemd units with their own limits, with
  the same code that runs on bare Ubuntu.
- The scope field makes every number honest about what it measures.

**Negative**

- Requires cgroup v2 (default on current Ubuntu and Docker). cgroup v1 hosts fall
  back to host scope.
- Only limits on the agent's own cgroup are detected. A limit set on a parent
  cgroup (for example a systemd slice around the agent's unit) is reported as
  host scope. Supporting it means walking up to the limiting ancestor and reading
  usage there; this is needed before packaging the agent as a systemd service.
- On macOS, Docker runs in a Linux VM, so host-scope values describe that VM.
