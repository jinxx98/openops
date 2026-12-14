# 0001 — Push-based ingestion with per-server API keys

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

Agents on monitored servers must deliver metrics to the backend. Servers may sit
behind NAT or firewalls, and the same design must work for a local demo and for
real hosts elsewhere. The backend must know which server sent each sample and
must reject data from anyone else.

## Considered options

1. **Pull:** the backend scrapes an HTTP endpoint on each agent.
2. **Push:** each agent sends batches to the backend over HTTP(S).
3. Identity from `/etc/machine-id`, from an agent-generated UUID, or from an
   API key issued when an administrator registers the server.

## Decision

Agents **push** batches to `POST /api/v1/ingest`. An administrator registers each
server and receives an API key once; the agent sends it as
`Authorization: Bearer <key>`. The backend stores only a SHA-256 hash of the key
(keys are 32 random bytes, so a slow password hash is unnecessary) and compares
in constant time. Every successful ingest also counts as the server's heartbeat.

`/etc/machine-id` was rejected because it is missing in many containers and
duplicated in cloned virtual machines. Self-registration was rejected because it
would leave the ingest endpoint open to anyone.

## Consequences

**Positive**

- Works through NAT and firewalls; only the backend needs to be reachable.
- One signal (ingest) drives both data and liveness, so there is one code path.
- A leaked key affects one server and can be rotated.

**Negative**

- The backend cannot ask an agent for data on demand.
- Agents need a buffer and retry logic for periods when the backend is down.
- Real deployments need HTTPS in front of the backend to protect keys in transit.
