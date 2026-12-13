# API reference

Base path: `/api/v1`. When `OPENOPS_ENVIRONMENT=development` (the default) the
interactive OpenAPI documentation is served at `/docs` and the machine-readable
schema at `/openapi.json`; both are disabled in production.

This page describes the endpoints that exist today.

## Errors

Every error response uses [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)
problem details with media type `application/problem+json`:

```json
{
  "type": "about:blank",
  "title": "Unprocessable Content",
  "status": 422,
  "detail": "The request is not valid.",
  "errors": [{ "loc": ["samples", 0, "cpu_pct"], "msg": "…", "type": "less_than_equal" }]
}
```

`errors` is present only for validation failures.

## Health

- `GET /health`: liveness. No authentication, never touches the database.
  Returns `200 {"status": "ok"}`.
- `GET /ready`: readiness. Returns `200 {"status": "ready"}` when the database
  answers, otherwise `503`. Container health checks use this one.

## Dashboard authentication

The dashboard uses one administrator account configured with
`OPENOPS_ADMIN_USER` and `OPENOPS_ADMIN_PASSWORD_HASH` (create the hash with
`openops-admin hash-password`). Sign-in is disabled (`503`) until both are set.

| Endpoint | Purpose |
|---|---|
| `POST /auth/login` `{"username", "password"}` | `204` and a session cookie; `401` for any wrong username or password (same message); `429` after 5 failures from one address within 5 minutes |
| `POST /auth/logout` | `204`; deletes the session and clears the cookie, also when the session has already expired |
| `GET /auth/me` | `{"username"}` for a valid session, otherwise `401` |

**Session cookie** `openops_session`: `HttpOnly`, `SameSite=Lax`, `Path=/`, and
`Secure` unless `OPENOPS_SESSION_COOKIE_SECURE=false` is set explicitly (only for
plain-HTTP setups such as the local demo). Only a hash of the token is stored. A
session ends 12 hours after sign-in or after 2 hours without use, whichever comes
first.

**Cross-site request protection:** no CORS is enabled (the dashboard is served
from the same origin); state-changing requests with an `Origin` header must come
from `OPENOPS_ALLOWED_ORIGINS`; logout (and future changes made with a session)
must also send `X-OpenOps-CSRF: 1`.

**Client address:** `X-Forwarded-For` is used only when the request comes from an
address in `OPENOPS_TRUSTED_PROXIES`; otherwise the connection address counts. The
server (`openops-serve`) never trusts forwarded headers by itself, not even from
localhost.

**Limits of the sign-in throttle:** failed attempts are counted in the memory of
the backend process. They are reset when it restarts, and several backend
replicas would each keep their own count. The login request body is limited to
16 KiB.

**Changing the password:** sessions created before `OPENOPS_ADMIN_PASSWORD_HASH`
changes stay valid until they expire (at most 12 hours).

## Servers (session required)

Agent keys are not accepted on these endpoints.

| Endpoint | Returns |
|---|---|
| `GET /servers` | Every server with its status, last contact, latest sample (CPU, memory, root disk %, network rates in bytes/s) and passing/failing check counts |
| `GET /servers/{id}` | One server: the above plus operating system, kernel, agent version, resource scope, uptimes, latest disk usage per mount and the latest result of each check; `404` if unknown |
| `GET /servers/{id}/metrics?range=1h\|6h\|24h\|7d` | Aggregated history: CPU %, memory %, received and sent bytes/s, and disk usage % per mount; at most 300 points per series |

**Status:** `unknown` until the first sample, `online` after each ingest, and
`offline` once nothing has arrived for three of the server's intervals (agents
report their interval; 15 s if they do not). A background check runs every
`OPENOPS_OFFLINE_CHECK_S` seconds (15 by default, 0 disables it).

**Retention:** once at start-up and then every `OPENOPS_RETENTION_INTERVAL_S`
seconds (3600 by default, 0 disables it) the backend deletes, in small batches:

- samples older than `OPENOPS_RETENTION_SAMPLES_DAYS` days (7 by default), with
  their disk and service-check rows;
- resolved alerts whose `resolved_at` is older than
  `OPENOPS_RETENTION_HISTORY_DAYS` days (90 by default). A firing alert is never
  deleted, however old;
- events whose `ts` is older than the same history limit. The limit applies to
  when the event happened (`ts`), not to when it was received (`recorded_at`):
  an event received recently but dated before the limit is deleted at the next run.

A server whose samples have all expired stays listed, with no latest values.

Each server also reports `firing_alerts`, the number of its alerts currently firing, and
`stale_alerts`, how many of those cannot be verified because the server is offline.

**Aggregation:** steps are 15 s (1 h), 90 s (6 h), 5 min (24 h) and 35 min (7 d).
Network rates are computed between consecutive samples, using the real time
between them, and then averaged per step; a counter that went backwards (agent
or container restart) produces no rate rather than a negative one, and so does
a gap: samples more than three intervals apart (the earlier sample's interval,
or the server's for older agents).

## Alerts (session required)

| Endpoint | Purpose |
|---|---|
| `GET /alert-rules` | All rules |
| `POST /alert-rules` | Create a rule (`201`); `409` if the name exists |
| `PATCH /alert-rules/{id}` | Change any field; the whole resulting rule is validated. Changing anything but the name resolves the rule's firing alerts ("rule changed", or "rule disabled" when it is turned off); later samples reopen them if they still apply |
| `DELETE /alert-rules/{id}` | Delete a rule; its firing alerts are resolved first ("rule removed") |
| `GET /alerts?status=firing\|resolved&server_id=&stale=true\|false` | Alerts, newest first, at most 100 |
| `GET /events?server_id=&type=&order=occurred\|recorded&before=` | Event log, newest first, 50 per page; pass the response's `next` as `before` (same `order`) for older events. `occurred` (default) orders by when events happened, `recorded` by when the backend recorded them, so events from late samples appear among the newest |

Changes need the session cookie, the `X-OpenOps-CSRF: 1` header and an allowed
`Origin`.

**Rules:** `metric` is `cpu_pct`, `mem_pct`, `disk_pct`, `net_rx_rate` or
`net_tx_rate`; `operator` is `>` or `<`; the alert opens after `for_samples`
(1–100) consecutive samples past `threshold` and closes when the latest value is
back past `clear_threshold`, which must lie on the healthy side. `server_id`
limits a rule to one server; `mount` (disk rules only) limits it to one mount
point, otherwise every mount is checked. For each metric, and for each mount of
a disk, the enabled rules of the server that cover it replace the global ones:
a server rule for `/` replaces a global all-mounts disk rule on `/` only, and a
server all-mounts rule replaces a global rule for `/`. A disabled server rule
replaces nothing. A disk alert whose mount stays missing for four consecutive
samples closes with the reason "mount no longer reported by the agent". To silence a metric on one server, give it a
server-specific rule with a threshold it cannot reach.

**Built-in alerts:** *offline* (critical) and *service check failing* (warning,
after two consecutive failed results of a check). A check missing from a sample
counts neither as a pass nor as a failure; an alert whose check stays missing
for four consecutive samples closes with the reason "check no longer reported by
the agent". Default rules: CPU above 90 % for 3 samples, memory above 90 % for 3,
disk above 90 %. The evaluation rules are explained in
[ADR-0009](../adr/0009-stateless-chronological-alert-evaluation.md).

**Stale alerts:** while a server is offline, its threshold and service alerts
stay `firing` with `stale: true` and `stale_since` (when the server was
declared offline): the problem can no longer be verified, but it is not
considered solved. When data arrives again the mark goes away and new samples
decide; returning online never resolves them. `last_value_at` is the measurement
time of the alert's last reported value or check result (null for offline
alerts). Sequences restart after a gap in the data, as described in ADR-0009.

**Event types:** `alert_fired`, `alert_resolved`, `check_missing`,
`server_offline`, `server_online` (also written when a new server first
reports). `ts` is when it happened: the sample's time when samples decided it
(an alert firing or resolving, a check going missing), otherwise the backend's
time (`server_offline`, `server_online`, a rule changed or removed).
`recorded_at` is when the backend learned of it; it is later than `ts` for
events decided by late samples. `late` is true when it was recorded more than
three of the server's intervals after it happened. By `occurred` order such
events land behind pages already read; read `order=recorded` to see what is new.

The OpenAPI schema is the contract (served at `/openapi.json` in development,
disabled in production): `frontend/openapi.json` and the
TypeScript types in `frontend/src/api/schema.d.ts` are generated from it with
`make api-types`, and CI fails if they are out of date.

## `POST /ingest`

Receives a batch of samples from an agent.

**Authentication:** `Authorization: Bearer <api key>`. Keys are issued per
server (see [Register a server](../how-to/register-a-server.md)). The key is
checked before the body is read; a missing, malformed or unknown key returns
`401` with `WWW-Authenticate: Bearer`.

**Body:** `{"samples": [<sample>, …]}`, where each sample has exactly the fields
produced by the agent (see the [agent reference](agent.md)). Unknown fields are
rejected. `checks` is optional (up to 32 per sample, unique names), so samples
from agents without service checks remain valid.

**Rate limit:** counted per agent key, after the key is verified, so a request
with an invalid key gets `401` and uses no budget. Each server has exactly one key,
so the limit is also per server; rotating the key keeps the budget. Refused requests
do not count. In normal use an agent sends 4 requests a minute (every 15 s); after an
outage the default agent sends its buffer (up to 240 samples) in batches of 100, so 3
requests. The limit is kept in memory by the single backend process.

**Rules**

| Rule | Response |
|---|---|
| Body larger than 1 MiB (with or without `Content-Length`) | `413` |
| Not JSON, missing or extra fields, wrong types | `422` |
| `NaN` or `Infinity` in any number; negative bytes or uptimes; byte counts above 2⁶³−1; `cpu_pct` outside 0–100; `cpu_limit` ≤ 0; disk `used_bytes` > `total_bytes` | `422` |
| The same `mount` twice in one sample; NUL characters in any text | `422` |
| Timestamps without a time zone, or before 1970-01-01T00:00:00Z | `422` |
| Empty batch or more than 500 samples | `422` |
| Two samples with the same `ts` in one batch | `422`, nothing stored, the timestamps are listed in `detail` |
| A sample more than 5 minutes in the future | `422`, nothing stored |
| More than 120 requests in one minute from the same agent key (`OPENOPS_INGEST_RATE_PER_MIN`, 0 disables the limit) | `429` with `Retry-After` in seconds, nothing stored |

**Success:** `200` with

```json
{ "accepted": 2, "duplicates": 0 }
```

The samples are stored before the response is sent. A sample whose `ts` is
already stored for the server is counted as a duplicate and ignored, so an agent
can safely retry a batch after a network error.

All of a batch is written in one transaction: samples, disk usage and the
server's metadata are stored together or not at all. Each request updates the
server's `last_seen_at` and sets it online; hostname, operating system, kernel
and agent version are taken from the newest sample, and only when it is newer
than anything stored before, so a retried old batch cannot overwrite them.
