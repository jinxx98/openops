# OpenOps

OpenOps is an open-source monitoring platform for Linux servers. A lightweight
Python agent collects real system metrics and service health on each server and
sends them over authenticated HTTP to a FastAPI backend. The backend stores the
history in PostgreSQL, evaluates alert rules, and serves a React dashboard for
operators.

> **Status:** early development. Agents collect and send real metrics and
> service checks, the backend stores them, and a dashboard shows them; alerts
> are not built yet.

## Quick start

```sh
make demo          # PostgreSQL, the backend, the dashboard and three Ubuntu servers
make demo-check    # verify that real data is flowing
# dashboard: http://127.0.0.1:8080 (sign-in details in deploy/.demo/admin.txt)
make demo-down     # stop
```

See [Run the demo](docs/tutorials/run-the-demo.md) and
[Run demo scenarios](docs/how-to/run-scenarios.md).

## Repository layout

| Folder | Contents |
|---|---|
| `agent/` | Python agent installed on monitored servers |
| `backend/` | FastAPI service: ingestion, storage, alerting, REST API |
| `frontend/` | React + TypeScript dashboard (Vite) |
| `deploy/` | Docker Compose files, images and scripts for the demo |
| `docs/` | Architecture overview and decision records |

## Development

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22.22.2+ (or 24.15+).

```sh
(cd agent && uv sync)
(cd backend && uv sync)
(cd frontend && npm ci)
make check   # lint, type checks, tests and frontend build for every package
```

The backend needs PostgreSQL. Docker Compose starts a local instance on port 5433:

```sh
make -C backend db-up                                # start PostgreSQL 17
(cd backend && uv run alembic upgrade head)          # create the tables
OPENOPS_TEST_DATABASE_URL=postgresql+asyncpg://openops:openops@localhost:5433/postgres \
  make -C backend test                               # unit + integration tests
```

Without `OPENOPS_TEST_DATABASE_URL` the integration tests are skipped. Run the
API locally with `make -C backend run` (health check at
`http://127.0.0.1:8000/api/v1/health`) and the dashboard with
`npm --prefix frontend run dev`.

## Documentation

- [Architecture overview](docs/architecture.md)
- [Architecture decision records](docs/adr/README.md)
- [Run the demo](docs/tutorials/run-the-demo.md)
- [Run demo scenarios](docs/how-to/run-scenarios.md)
- [Agent reference](docs/reference/agent.md)
- [API reference](docs/reference/api.md)
- [Quality: accessibility and performance](docs/reference/quality.md)
- [Register a server](docs/how-to/register-a-server.md)

## Licence

[MIT](LICENSE)
