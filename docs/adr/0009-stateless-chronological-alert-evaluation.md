# 0009 — Stateless, chronological alert evaluation

- **Status:** Accepted
- **Date:** 2026-12-11

## Context and problem

Agents deliver samples in batches, sometimes late: after a network outage an agent
replays up to an hour of buffered samples in one request. Alerts must still open
and close at the right moments, exactly once per problem (ADR-0004), survive a
backend restart, and never be rewritten by data that arrives out of order.

## Considered options

1. Keep per-rule counters ("pending" states) in memory or in a table, updated as
   samples arrive.
2. Re-read the recent samples from the database for every new sample and decide
   from them (stateless).

## Decision

Option 2, inside the ingest transaction, with the server row locked:

- **Chronological.** The batch is stored first; then its samples are evaluated
  in timestamp order, each one against stored samples with a timestamp less than
  or equal to its own only. Alerts and events take the sample timestamps, so a
  replayed backlog produces a correct historical alert.
- **Frontier.** Only samples newer than the server's `last_sample_at` *as it was
  before the batch* change alert state. `last_sample_at` only ever advances. A
  sample that arrives late and out of order is stored for charts but does not
  rewrite alert history.
- **Rules.** Only enabled rules count. A server-specific rule overrides the
  global rules for the same metric and mount; a disabled one overrides nothing.
  A firing alert whose rule no longer applies is resolved ("rule no longer
  applies").
- **Hysteresis.** An alert opens after `for_samples` consecutive breaches and
  closes when the latest value passes `clear_threshold`.
- **Service checks.** A check absent from a sample is neither a pass nor a
  failure. Two consecutive *reported* failures open the alert; a pass closes it.
  If the check is absent from four consecutive samples while its alert fires,
  it was most likely removed from the agent's configuration: the alert closes
  with the reason "check no longer reported by the agent" and a `check_missing`
  event, never as a recovery.
- **Offline.** A background task marks a server offline after three of its
  intervals without data. It locks rows with `SKIP LOCKED`, so it never
  overrides an ingest in progress.

## Consequences

**Positive**

- No evaluation state to lose: restarts and replays give the same result.
- Late or duplicated data cannot reopen or rewrite alerts.

**Negative**

- Each new sample re-reads a short window of history (the longest rule plus
  20 samples); cheap at this scale, but proportional to batch size.
- A service failure streak separated by more than about 20 samples without that
  check is not recognised.
- If a server's clock jumps forward and is then corrected, samples are stored
  but not evaluated until the clock passes the furthest timestamp seen — at most
  5 minutes, the backend's future-skew limit.
- The offline check runs in the single backend process.
