# 0003 — cgroup-aware metric collection

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

Inside a container, `/proc` describes the host kernel, not the container. Tools
such as psutil therefore report host CPU, memory and uptime even when the
process is limited to one CPU and 512 MB. The agent must report correct numbers
in containers **without** containing Docker-specific logic, because it must run
unchanged on a plain Ubuntu machine.

## Considered options

1. psutil only, accepting host-level numbers everywhere.
2. Docker-specific detection (for example the Docker API or `/.dockerenv`).
3. Generic cgroup v2 detection: if the process's cgroup has CPU or memory
   limits, read the cgroup files; otherwise use psutil.

## Decision

Option 3. The agent reads `/proc/self/cgroup` and reports a **resource scope**
with every sample: `cgroup` when limits are present, `host` otherwise.

- **CPU:** the change in `usage_usec` from `cpu.stat` divided by
  (elapsed time × effective CPUs), where effective CPUs come from `cpu.max`,
  then `cpuset.cpus.effective`, then the CPU count.
- **Memory:** `memory.current` minus `inactive_file` from `memory.stat`, against
  `memory.max` (the same definition `docker stats` uses).
- **Network:** `/proc/net/dev` is already per network namespace, so psutil is
  correct.
- **Disk:** reported per configured mount point.
- **Uptime:** host uptime and agent uptime are reported separately and labelled
  as such.

## Consequences

**Positive**

- Correct numbers in containers and in systemd slices with limits, with the same
  code that runs on bare Ubuntu.
- The scope field makes every number honest about what it measures.

**Negative**

- Requires cgroup v2 (default on current Ubuntu and Docker). cgroup v1 hosts fall
  back to host scope.
- On macOS, Docker runs in a Linux VM, so host-scope values describe that VM.
