# 0008 — Standard-library agent

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

The agent runs on servers we do not control. Every dependency must be installed,
patched and trusted on each of them. The agent needs: reading `/proc` and cgroup
files, TOML configuration, HTTPS requests with certificate verification, local
TCP and HTTP checks, timeouts and signals.

## Considered options

1. Third-party libraries (psutil for metrics, httpx or requests for HTTP).
2. The Python standard library only.

## Decision

The **standard library only**: `/proc` and cgroup files are read directly (see
ADR-0003), configuration uses `tomllib`, delivery and HTTP checks use
`urllib.request` with an explicit `ssl` context (verification on, optional CA
bundle), TCP checks use `socket`. `urllib` raises `HTTPError` for 4xx/5xx
responses; the agent catches it and decides by status code.

## Consequences

**Positive**

- Installs on a stock Ubuntu `python3` with nothing else; a small attack and
  maintenance surface.
- Tests use real sockets and HTTP servers rather than mocked libraries.

**Negative**

- No HTTP connection pooling or HTTP/2; acceptable for one request per interval.
- `urllib` has one timeout for connect and read.
- Lower-level code than a library would need, so more of it is ours to test.
