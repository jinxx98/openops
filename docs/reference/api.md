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

**Status:** `unknown` until the first sample, `online` while the last contact is
within three expected intervals (45 s with the default 15 s), `offline` after
that. The rule assumes every agent uses the default 15 s interval.

**Aggregation:** steps are 15 s (1 h), 90 s (6 h), 5 min (24 h) and 35 min (7 d).
Network rates are computed between consecutive samples, using the real time
between them, and then averaged per step; a counter that went backwards (agent
or container restart) produces no rate rather than a negative one.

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
