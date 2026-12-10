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
  "detail": "The request body is not valid.",
  "errors": [{ "loc": ["samples", 0, "cpu_pct"], "msg": "…", "type": "less_than_equal" }]
}
```

`errors` is present only for validation failures.

## `GET /health`

Liveness check. No authentication. Returns `200 {"status": "ok"}`.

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
