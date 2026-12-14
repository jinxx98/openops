# Run the demo

This tutorial starts OpenOps together with three monitored Ubuntu servers on your
machine, checks that real data is flowing, and stops everything again. It takes
about five minutes, most of it building images the first time.

**You need:** Docker with Compose v2.24 or later (Docker Desktop on macOS,
Docker Engine on Linux; on Windows, WSL 2, not tested), `make`, and Python 3
(used by the demo scripts).

## 1. Start

From the repository root:

```sh
make demo
```

This builds the images, creates the dashboard administrator, starts PostgreSQL
and the backend, registers three servers and writes their API keys to
`deploy/.demo/` (ignored by git, readable only by you), then starts the servers
and the dashboard:

| Server | Service | Service checks |
|---|---|---|
| `web-01` | nginx | process `nginx`, HTTP `http://127.0.0.1/` |
| `api-01` | a small Python HTTP API | process `demo-api`, HTTP `/health` |
| `db-01` | PostgreSQL from the Ubuntu archive | process `postgres`, TCP `127.0.0.1:5432` |

Each server is a container limited to **1 CPU and 512 MiB**, with a 100 MiB
`/data` filesystem, running its service and the OpenOps agent. The agents send a
sample every 15 seconds to the backend, which listens on `http://127.0.0.1:8000`
(API documentation at `http://127.0.0.1:8000/docs`).

## 2. Open the dashboard

Open **http://127.0.0.1:8080** and sign in as `admin` with the password stored in
`deploy/.demo/admin.txt` (generated once, readable only by you). The overview
lists the three servers; select one to see its charts, service checks and
details. Data refreshes every 15 seconds; use the theme button to switch
between light and dark.

From the command line you can also run:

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

Within about a minute a notice appears in the dashboard: *CPU above 90%* on
api-01. The **Alerts** item in the navigation and the browser tab title show
how many alerts are open; the **Alerts** page lists them, and the alert
resolves by itself when the load ends two minutes later. While it is open, try:

```sh
make scenario-offline SERVER=api-01   # api-01 stops reporting
```

After about 45 seconds api-01 is offline and its CPU alert is marked
*Unverified*: it stays open, because no data is not evidence of recovery.
`make scenario-online SERVER=api-01` brings the server back; the next samples
decide whether the alert resolves. **Events** shows every step.

## 4. Stop

```sh
make demo-down     # stop and remove the containers; keep data and keys
make demo-reset    # also delete the stored data and the keys
```

## Notes

- On macOS and Windows, Docker runs inside a Linux virtual machine. The demo
  servers report their own container limits; any host-level value describes
  that virtual machine, not your computer.
- The dashboard is served by nginx, which forwards `/api/` to the backend, so
  browser and API share one origin. It runs over plain HTTP on your machine
  only, which is why the demo sets `OPENOPS_SESSION_COOKIE_SECURE=false`
  explicitly; real deployments use HTTPS and keep the default.
- The agents reach the backend over plain HTTP on Docker's internal network
  (`allow_insecure_http = true` in `deploy/images/*/agent.toml`). Real servers
  must use HTTPS.
- Each agent keeps unsent samples in memory: they survive a backend outage but
  not a restart of the agent's container.
- The demo network uses the fixed subnet `172.30.0.0/24` (see
  `deploy/compose.demo.yaml`). If `make demo` reports that the pool overlaps
  with another network, change it there.
