# OpenOps

OpenOps is an open-source monitoring platform for Linux servers. A lightweight
Python agent collects real system metrics and service health on each server and
sends them over authenticated HTTP to a FastAPI backend. The backend stores the
history in PostgreSQL, evaluates alert rules, and serves a React dashboard for
operators.

> **Status:** early development (milestone M0: repository foundations).
> Nothing is usable yet.

## Repository layout

| Folder | Contents |
|---|---|
| `agent/` | Python agent installed on monitored servers |
| `backend/` | FastAPI service: ingestion, storage, alerting, REST API |
| `frontend/` | React + TypeScript dashboard (Vite) |
| `docs/` | Architecture overview and decision records |

## Documentation

- [Architecture overview](docs/architecture.md)
- [Architecture decision records](docs/adr/README.md)

## Licence

[MIT](LICENSE)
