# OpenOps

OpenOps is an open-source monitoring platform for Linux servers. A lightweight
Python agent collects real system metrics and service health on each server and
sends them over authenticated HTTP to a FastAPI backend. The backend stores the
history in PostgreSQL, evaluates alert rules, and serves a React dashboard for
operators.

> **Status:** early development. The agent can collect a sample from the command
> line; the backend and dashboard are not usable yet.

## Repository layout

| Folder | Contents |
|---|---|
| `agent/` | Python agent installed on monitored servers |
| `backend/` | FastAPI service: ingestion, storage, alerting, REST API |
| `frontend/` | React + TypeScript dashboard (Vite) |
| `docs/` | Architecture overview and decision records |

## Development

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22.22.2+ (or 24.15+).

```sh
(cd agent && uv sync)
(cd backend && uv sync)
(cd frontend && npm ci)
make check   # lint, type checks, tests and frontend build for every package
```

Run the API locally with `make -C backend run` (health check at
`http://127.0.0.1:8000/api/v1/health`) and the dashboard with
`npm --prefix frontend run dev`.

## Documentation

- [Architecture overview](docs/architecture.md)
- [Architecture decision records](docs/adr/README.md)
- [Agent reference](docs/reference/agent.md)

## Licence

[MIT](LICENSE)
