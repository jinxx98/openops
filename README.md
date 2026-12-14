# OpenOps

OpenOps is an open-source monitoring platform for Linux servers. A lightweight
Python agent collects real system metrics and service health on each server and
sends them over authenticated HTTP to a FastAPI backend. The backend stores the
history in PostgreSQL, evaluates alert rules, and serves an accessible React
dashboard for operators.

![A tour of the demo: three healthy servers, CPU and memory charts, nginx stopping on web-01, the alerts that open, the failing checks, the alerts resolving, the event log, then the event log and the overview in the dark theme](docs/images/demo.gif)

## What it does

- **Real metrics, in the right scope.** CPU, memory, disk per mount, network and
  uptime from `/proc` and cgroup v2. Inside a container limited to one CPU, full
  load reads 100 %, not the host's share. The agent uses only the Python
  standard library.
- **Service checks.** Process, TCP, HTTP and systemd checks run next to the metrics.
- **Alerts you can trust.** Threshold rules (global or per server, editable in the
  dashboard), failing services and silent servers open one alert per problem
  and resolve it on recovery. When a server goes offline its open alerts are
  marked *Unverified* instead of being closed: no data is not evidence of recovery.
- **An event log** of alerts and server status changes, with late reports marked as such.
- **An accessible dashboard.** The target is WCAG 2.2 AA, checked on every change
  with axe in a real browser and with keyboard-only journeys; light and dark
  themes; usable down to 320 px wide. See [Quality](docs/reference/quality.md).
- **Bounded and protected.** Seven days of samples and 90 days of history are
  kept; agents authenticate with per-server keys and are rate limited.

## Try it on your machine

You need:

- **Docker** with **Compose** 2.24 or later (`docker compose version` shows it):
  Docker Desktop on macOS, Docker Engine on Linux (a current distribution with
  cgroup v2, and Docker usable without `sudo`). On Windows, use WSL 2 (not tested). The images take about 3.5 GB of disk; the running demo
  uses about 350 MB of memory, up to 512 MiB more per server during scenarios.
- **make** and **Python 3** (used by the demo scripts). On macOS both come with the
  Xcode command line tools (`xcode-select --install`).
- Ports **8080** (dashboard) and **8000** (API) free on 127.0.0.1; if one is taken,
  `make demo` stops with "address already in use".

```sh
git clone https://github.com/jinxx98/openops.git
cd openops
make demo          # builds the images, starts PostgreSQL, the backend, the dashboard and three Ubuntu servers
make demo-check    # within about a minute every line reads PASS
```

Open **http://127.0.0.1:8080** and sign in with the username and password that
`make demo` wrote to `deploy/.demo/admin.txt` (readable only by you). The first
`make demo` builds the images: about four minutes on a recent laptop when Docker
already has the base images, longer when it has to download them first. Later
starts take seconds.

Then break something on purpose:

```sh
make scenario-service-down SERVER=web-01   # stop nginx: two alerts open within a minute (process and HTTP check)
make scenario-service-up SERVER=web-01     # start it again: both resolve
make demo-down                             # stop everything (make demo-reset also deletes the data)
```

The [demo tutorial](docs/tutorials/run-the-demo.md) explains each step and
[Run demo scenarios](docs/how-to/run-scenarios.md) lists CPU, memory, disk,
network and offline scenarios. The dashboard's API is served at
`http://127.0.0.1:8080/api/v1/` too; see the [API reference](docs/reference/api.md).

## Screenshots

| Overview, light theme | Overview, dark theme |
|---|---|
| ![Overview in the light theme: three servers online, no open alerts, a table of servers with CPU, memory and disk](docs/images/overview-light.png) | ![The same overview in the dark theme](docs/images/overview-dark.png) |

| Server detail | Open alert, dark theme |
|---|---|
| ![Detail of api-01 with CPU, memory, network and disk charts over the last hour](docs/images/server-detail.png) | ![Alerts page in the dark theme with the nginx check alerts open on web-01](docs/images/alerts-dark.png) |

| Creating a rule | Event log |
|---|---|
| ![The new rule dialog with metric, threshold, duration and severity fields](docs/images/rule-dialog.png) | ![Event log listing the alerts firing and resolving on web-01](docs/images/events.png) |

<img src="docs/images/overview-mobile.png" alt="The overview on a 390 px wide phone screen" width="260">

## How it works

```mermaid
flowchart LR
    servers["Monitored Linux servers<br/>run the OpenOps agent"]
    openops["OpenOps backend<br/>stores metrics, evaluates alerts"]
    db[("PostgreSQL")]
    operator(["Operator<br/>(browser)"])

    servers -- "samples every 15 s<br/>(HTTP push, HTTPS off-host;<br/>per-server key)" --> openops
    openops --> db
    operator -- "dashboard, rules" --> openops
```

Agents push batches of samples; the backend stores them idempotently and
evaluates the alert rules in timestamp order as they arrive; the dashboard polls
the API every 15 seconds. The [architecture overview](docs/architecture.md)
covers the data flow, the alert lifecycle and the demo deployment, and the
[decision records](docs/adr/README.md) explain why it is built this way.

## Status and limits

OpenOps 0.1 is a complete, working first version, built as a portfolio project.

- Tested on macOS with Docker Desktop, and on Ubuntu 24.04 in continuous
  integration (every change runs the demo and the browser tests).
- On macOS and Windows, Docker runs inside a Linux virtual machine: host-level
  values in the demo describe that virtual machine, not your computer.
- Monitoring real servers needs the backend behind HTTPS on a reachable address.
  The agent supports it, but there is no installation guide or package for real
  servers yet.
- The agent keeps unsent samples in memory: a backend outage loses nothing, an
  agent restart during one does.
- The backend runs as a single process.
- The dashboard has not been tested with a screen reader yet; see
  [Quality](docs/reference/quality.md) for what has been checked and how.

## Documentation

- [Run the demo](docs/tutorials/run-the-demo.md) (tutorial)
- [Run demo scenarios](docs/how-to/run-scenarios.md) and
  [Register a server](docs/how-to/register-a-server.md) (how-to)
- [Agent reference](docs/reference/agent.md), [API reference](docs/reference/api.md)
  and [Quality: accessibility and performance](docs/reference/quality.md)
- [Architecture overview](docs/architecture.md) and
  [architecture decision records](docs/adr/README.md)

## Development

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22.22.2+
(or 24.15+), and Docker for the database.

```sh
(cd agent && uv sync)
(cd backend && uv sync)
(cd frontend && npm ci)
make check   # docs, lint, type checks, tests and frontend build for every package
```

The backend's integration tests need PostgreSQL. Docker Compose starts a local
instance on port 5433:

```sh
make -C backend db-up                                # start PostgreSQL 17
(cd backend && uv run alembic upgrade head)          # create the tables
OPENOPS_TEST_DATABASE_URL=postgresql+asyncpg://openops:openops@localhost:5433/postgres \
  make -C backend test                               # unit + integration tests
```

Without `OPENOPS_TEST_DATABASE_URL` the integration tests are skipped. Run the
API locally with `make -C backend run` (health check at
`http://127.0.0.1:8000/api/v1/health`) and the dashboard with
`npm --prefix frontend run dev`. With the demo running, `npm --prefix frontend run e2e`
runs the browser tests, and `npm --prefix frontend run screenshots` followed by
`npm --prefix frontend run gif` (needs ffmpeg) regenerates the images above.

## Repository layout

| Folder | Contents |
|---|---|
| `agent/` | Python agent installed on monitored servers |
| `backend/` | FastAPI service: ingestion, storage, alerting, REST API |
| `frontend/` | React + TypeScript dashboard (Vite) |
| `deploy/` | Docker Compose files, images and scripts for the demo |
| `docs/` | Tutorials, how-to guides, references, architecture and decision records |
| `scripts/` | Repository checks (documentation links, images and versions) |

## Licence

[MIT](LICENSE)
