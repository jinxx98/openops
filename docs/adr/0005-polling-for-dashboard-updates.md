# 0005 — Polling for dashboard updates

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

The dashboard should show fresh data without manual reloads. Agents send a
sample every 15 seconds, so data never changes faster than that.

## Considered options

1. Periodic polling of the REST API.
2. Server-Sent Events.
3. WebSockets.

## Decision

**Polling** every 10–15 seconds with TanStack Query, paused while the browser
tab is hidden. Server-Sent Events remain a possible later improvement.

## Consequences

**Positive**

- One API for every client, simple to cache, test and reason about.
- No long-lived connections to manage in the backend.

**Negative**

- Up to one polling interval of delay before a change appears.
- Some requests return unchanged data.
