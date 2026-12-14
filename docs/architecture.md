# OpenOps architecture

This document describes how OpenOps is structured and how data moves through it.
The reasons behind each choice are recorded in the
[architecture decision records](adr/README.md).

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
| Backend API | Authenticate agents and users, validate and store samples, evaluate alerts, serve the dashboard API | implemented |
| Database | Persist servers, samples, alerts and events; enforce alert deduplication | implemented, with hourly retention |
| Dashboard | Overview, server list and detail with charts, alerts, event log, rule management | implemented |

## Demo deployment

`make demo` runs everything on one machine with Docker Compose. Only the dashboard
and the API are published, and only on the loopback interface.

```mermaid
flowchart LR
    browser(["Browser"])

    subgraph compose["Docker Compose on your machine"]
        nginx["Dashboard<br/><i>nginx</i><br/>127.0.0.1:8080"]
        backend["Backend API<br/><i>FastAPI</i><br/>127.0.0.1:8000"]
        db[("PostgreSQL 17")]
        subgraph servers["Monitored servers: Ubuntu 24.04, 1 CPU and 512 MiB each"]
            web["web-01<br/>nginx + agent"]
            api["api-01<br/>Python API + agent"]
            dbs["db-01<br/>PostgreSQL + agent"]
        end
    end

    browser -- "pages and /api/" --> nginx
    nginx -- "/api/" --> backend
    web & api & dbs -- "samples every 15 s" --> backend
    backend --> db
```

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
4. Threshold rules and service checks are evaluated on ingest, in timestamp
   order (see [ADR-0009](adr/0009-stateless-chronological-alert-evaluation.md)).
   A periodic job marks servers offline when no ingest arrives for three of
   their intervals. One firing alert exists per
   problem, enforced by the database. See
   [ADR-0004](adr/0004-alert-deduplication-with-partial-unique-index.md).
5. The dashboard polls the REST API. History queries are aggregated on the
   server to a bounded number of points. See
   [ADR-0005](adr/0005-polling-for-dashboard-updates.md) and
   [ADR-0002](adr/0002-wide-metrics-table-with-batched-retention.md).

### From sample to alert

```mermaid
sequenceDiagram
    participant Agent
    participant API as Backend API
    participant DB as PostgreSQL
    participant UI as Dashboard

    loop every 15 s
        Agent->>Agent: collect a sample, add it to the buffer
        Agent->>API: POST /api/v1/ingest (Bearer key, batch)
        API->>DB: store samples (duplicates ignored)
        API->>DB: evaluate rules in timestamp order, open or resolve alerts, write events
        API-->>Agent: 200 accepted
    end
    loop every 15 s
        UI->>API: GET servers, alerts, events
        API-->>UI: current state
        UI->>UI: show a notice and tell screen readers once per new alert
    end
```

## Alert lifecycle

An alert has two states, `firing` and `resolved`. A threshold alert opens when a
rule is breached for its number of consecutive samples (three for the default CPU
and memory rules), a service alert after two failed checks in a row, and an
offline alert when a server has sent nothing for three of its intervals.

```mermaid
stateDiagram-v2
    [*] --> firing: rule breached, service failing or server silent
    firing --> resolved: recovered
    firing --> resolved: rule changed, disabled or removed
    firing --> resolved: rule no longer applies, mount or check gone
    resolved --> [*]: deleted after 90 days

    note right of firing
        While its server is offline, a threshold or service
        alert stays firing and is shown as "Unverified"
        (stale): no data is not evidence of recovery.
        The next samples decide whether it resolves.
    end note
```

"Unverified" is not a state: the backend computes it when the alert is read,
from the server's status. The reason an alert resolved is kept with it and shown
in the dashboard.

## Data model overview

All tables below exist. Details and trade-offs are in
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
  future are rejected. Each agent key is limited to 120 requests a minute.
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
