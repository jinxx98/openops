# 0004 — Alert deduplication with a partial unique index

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

A server that stays above a CPU threshold for an hour must produce **one** alert,
not 240. Alerts can be raised from concurrent ingest requests and from a
periodic offline detector, so deduplication in application code alone is open
to race conditions.

## Considered options

1. Check for an open alert in application code before inserting.
2. A partial unique index that allows only one firing alert per problem.

## Decision

The database enforces it:

```sql
CREATE UNIQUE INDEX alerts_one_firing_per_problem
    ON alerts (server_id, kind, rule_id, subject)
    NULLS NOT DISTINCT
    WHERE status = 'firing';
```

`NULLS NOT DISTINCT` (PostgreSQL 15+) is essential. Built-in alerts such as
"server offline" have no rule (`rule_id` is NULL), and server-wide alerts have
no subject (`subject` is NULL). By default PostgreSQL treats every NULL as
distinct from every other NULL in a unique index, so without this clause two
identical "offline" alerts would both be accepted.

The index is partial, so resolved alerts can repeat freely in the history.
Alert evaluation follows a state machine (ok → firing → resolved) with
hysteresis, and every transition writes an event.

## Consequences

**Positive**

- Duplicates are impossible even under concurrent writes or bugs in the
  evaluator.
- The rule is visible in the schema, not hidden in code.

**Negative**

- Requires PostgreSQL 15 or later.
- The evaluator must handle a unique-violation as "already firing".
