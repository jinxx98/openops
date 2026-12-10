# 0002 — Wide metrics table with batched retention

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

Metrics are time series: every server sends one sample every 15 seconds. The
data must support history charts and alert evaluation, and must not grow
without bound. The set of metrics is fixed and known in advance.

## Considered options

1. Narrow entity–attribute–value table: one row per metric per sample.
2. Wide table: one row per sample with a column per metric, plus child tables
   for multi-valued data (disks, service checks).
3. A time-series extension such as TimescaleDB.
4. Retention by native table partitioning, or by a periodic batched `DELETE`.

## Decision

A **wide `metric_samples` table** keyed by `(server_id, ts)`, with
`disk_samples` and `service_checks` as child tables. Network counters are stored
cumulative and turned into rates at query time. Chart queries aggregate on the
server with `date_bin()` so a response never exceeds about 300 points per series.
Retention is a **batched `DELETE`** job (7 days for samples, 90 days for alerts
and events).

The primary key doubles as an idempotency key: inserts use
`ON CONFLICT DO NOTHING`, so an agent that retries a batch never creates
duplicates.

At the expected volume (about 17,000 sample rows per day for three servers) a
time-series extension and partitioning are not justified.

## Consequences

**Positive**

- Far fewer rows than the narrow model and simple, index-friendly queries.
- Retries are safe by construction.
- No extra database extension to install or explain.

**Negative**

- Adding a metric requires a migration.
- Large deletes are slower than dropping partitions. Daily range partitioning is
  the documented path if volume grows by orders of magnitude.
