# OpenOps architecture

This document describes how OpenOps is structured and how data moves through it.
The reasons behind each choice are recorded in the
[architecture decision records](adr/README.md).

> OpenOps is in early development. Parts marked *planned* are designed but not
> built yet.

## Purpose and scope

OpenOps monitors Linux servers. It collects real system metrics and service
health, keeps a bounded history, raises alerts when thresholds are crossed or a
server goes silent, and presents everything in a web dashboard for operators.

Out of scope: multi-tenancy, role-based access control, external notification
services, and orchestration platforms such as Kubernetes.

## System context

```mermaid
flowchart LR
    operator(["Operator<br/>(developer or sysadmin)"])
    servers["Monitored Linux servers<br/>run the OpenOps agent"]
    openops["OpenOps<br/>stores metrics, evaluates alerts,<br/>serves the dashboard"]

    servers -- "metrics, service checks<br/>(HTTPS push)" --> openops
    operator -- "views servers, charts, alerts;<br/>manages rules (browser)" --> openops
```

## Containers

```mermaid
flowchart LR
    subgraph host["Monitored server"]
        agent["Agent<br/><i>Python</i><br/>collects metrics, buffers, retries"]
    end

    subgraph platform["OpenOps platform"]
        backend["Backend API<br/><i>Python, FastAPI</i><br/>ingest, alerting, REST API"]
        db[("Database<br/><i>PostgreSQL</i><br/>servers, samples, alerts, events")]
        frontend["Dashboard<br/><i>React, TypeScript</i><br/>runs in the browser"]
    end

    agent -- "POST /api/v1/ingest<br/>Bearer key, JSON batches" --> backend
    backend -- "SQL" --> db
    frontend -- "REST, polling<br/>session cookie" --> backend
```

| Container | Responsibility | Status |
|---|---|---|
| Agent | Detect resource scope, collect metrics and service checks, buffer and send batches | implemented (`collect --once`, `run`) |
| Backend API | Authenticate agents and users, validate and store samples, evaluate alerts, serve the dashboard API | agent and admin authentication, ingest and read API implemented; alerts *planned* |
| Database | Persist servers, samples, alerts and events; enforce alert deduplication | servers, samples, disks and service checks implemented; alerts and events *planned* |
| Dashboard | Overview, server list and detail with charts, alerts, event log, rule management | sign-in, overview, server list and detail implemented; alerts and events *planned* |

## Data flow

1. Every 15 seconds the agent collects one sample: CPU, memory, disk per mount,
   network counters, uptime and the results of locally configured service
   checks. It detects whether it runs under cgroup limits and reports values in
   that scope. See [ADR-0003](adr/0003-cgroup-aware-metric-collection.md).
2. Samples enter a bounded in-memory buffer. The sender posts batches to the
   backend with the server's API key, retrying with exponential backoff and
   jitter when the backend is unreachable. See
   [ADR-0001](adr/0001-push-based-ingestion-with-per-server-keys.md).
3. The backend authenticates the key, validates the payload, and stores the
   samples idempotently, so retried batches create no duplicates. The ingest
   also updates the server's last-seen time, which acts as its heartbeat.
4. Threshold rules are evaluated on ingest. A periodic job marks servers offline
   when no ingest arrives for three intervals. One firing alert exists per
   problem, enforced by the database. See
   [ADR-0004](adr/0004-alert-deduplication-with-partial-unique-index.md).
5. The dashboard polls the REST API. History queries are aggregated on the
   server to a bounded number of points. See
   [ADR-0005](adr/0005-polling-for-dashboard-updates.md) and
   [ADR-0002](adr/0002-wide-metrics-table-with-batched-retention.md).

## Data model overview

`servers`, `metric_samples`, `disk_samples` and `service_checks` exist; the
other tables are *planned*. Details and trade-offs are in
[ADR-0002](adr/0002-wide-metrics-table-with-batched-retention.md).

| Table | Purpose |
|---|---|
| `servers` | Registered servers, hashed API keys, last-seen time and status |
| `metric_samples` | One row per server per sample time: CPU, memory, network counters, uptime |
| `disk_samples` | Disk usage per mount point per sample |
| `service_checks` | Result of each service check per sample |
| `alert_rules` | Threshold rules, global or per server |
| `alerts` | Firing and resolved alerts, at most one firing per problem |
| `events` | Timeline of state changes shown in the event log |

## Security overview

- Agents authenticate with per-server keys, stored only as hashes and rotatable.
- The dashboard uses a single administrator account with an httpOnly session
  cookie stored server-side; see the [API reference](reference/api.md).
- Payloads are validated and size-limited, and samples timestamped in the
  future are rejected. Per-key rate limiting is *planned*.
- Secrets come from environment variables and are never committed.
- Production deployments must terminate TLS in front of the backend.

## Repository layout

See [ADR-0007](adr/0007-monorepo-layout.md).

| Folder | Contents |
|---|---|
| `agent/` | Python agent |
| `backend/` | FastAPI backend |
| `frontend/` | React dashboard; UI choices in [ADR-0006](adr/0006-vanilla-framework-recharts-and-lucide.md) |
| `deploy/` | Docker Compose demo with three Ubuntu servers ([tutorial](tutorials/run-the-demo.md)) |
| `docs/` | This document and the decision records |

## Known limitations

- On macOS, Docker runs inside a Linux virtual machine: host-scope metrics in
  the local demo describe that VM, not the Mac.
- Monitoring servers on other networks requires a publicly reachable backend
  with HTTPS, which the local setup does not provide.
- The backend runs as a single process. Background jobs would run once per
  replica if it were scaled out; alert deduplication still holds.
- The agent's buffer lives in memory and is lost if the agent restarts while
  the backend is unreachable.
- Agent clocks can drift. The backend records the receive time and rejects
  samples from the future.
