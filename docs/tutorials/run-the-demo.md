# Run the demo

This tutorial starts OpenOps together with three monitored Ubuntu servers on your
machine, checks that real data is flowing, and stops everything again. It takes
about five minutes, most of it building images the first time.

**You need:** Docker with Compose v2.24 or later (Docker Desktop on macOS or
Windows, Docker Engine on Linux), `make`, and Python 3 (for the check script).

## 1. Start

From the repository root:

```sh
make demo
```

This builds the images, starts PostgreSQL and the backend, registers three
servers and writes their API keys to `deploy/.demo/` (ignored by git, readable
only by you), then starts the servers:

| Server | Service | Service checks |
|---|---|---|
| `web-01` | nginx | process `nginx`, HTTP `http://127.0.0.1/` |
| `api-01` | a small Python HTTP API | process `demo-api`, HTTP `/health` |
| `db-01` | PostgreSQL from the Ubuntu archive | process `postgres`, TCP `127.0.0.1:5432` |

Each server is a container limited to **1 CPU and 512 MiB**, with a 100 MiB
`/data` filesystem, running its service and the OpenOps agent. The agents send a
sample every 15 seconds to the backend, which listens on `http://127.0.0.1:8000`
(API documentation at `http://127.0.0.1:8000/docs`).

## 2. Check

```sh
make demo-check
```

Within about a minute every line reads `PASS`: each server has delivered
samples in cgroup scope with the container's limits, disk usage for `/` and
`/data`, and passing service checks.

## 3. Make something happen

Create real load and failures with the scenarios in
[Run demo scenarios](../how-to/run-scenarios.md), for example:

```sh
make scenario-cpu SERVER=api-01
```

## 4. Stop

```sh
make demo-down     # stop and remove the containers; keep data and keys
make demo-reset    # also delete the stored data and the keys
```

## Notes

- On macOS and Windows, Docker runs inside a Linux virtual machine. The demo
  servers report their own container limits; any host-level value describes
  that virtual machine, not your computer.
- The agents reach the backend over plain HTTP on Docker's internal network
  (`allow_insecure_http = true` in `deploy/images/*/agent.toml`). Real servers
  must use HTTPS.
- Each agent keeps unsent samples in memory: they survive a backend outage but
  not a restart of the agent's container.
