# Architecture decision records

An architecture decision record (ADR) captures one significant design decision:
the context, the options that were considered, what was chosen and what it
costs. Records are never rewritten once accepted. When a decision changes, a new
record supersedes the old one, so the history of the reasoning is preserved.

Records follow the [MADR](https://adr.github.io/madr/) structure; new ones start
from [template.md](template.md).

| No. | Decision | Status |
|---|---|---|
| [0001](0001-push-based-ingestion-with-per-server-keys.md) | Push-based ingestion with per-server API keys | Accepted |
| [0002](0002-wide-metrics-table-with-batched-retention.md) | Wide metrics table with batched retention | Accepted |
| [0003](0003-cgroup-aware-metric-collection.md) | cgroup-aware metric collection | Accepted |
| [0004](0004-alert-deduplication-with-partial-unique-index.md) | Alert deduplication with a partial unique index | Accepted |
| [0005](0005-polling-for-dashboard-updates.md) | Polling for dashboard updates | Accepted |
| [0006](0006-vanilla-framework-recharts-and-lucide.md) | Vanilla Framework, Recharts and Lucide for the UI | Accepted |
| [0007](0007-monorepo-layout.md) | Monorepo with independent packages | Accepted |
| [0008](0008-standard-library-agent.md) | Standard-library agent | Accepted |
| [0009](0009-stateless-chronological-alert-evaluation.md) | Stateless, chronological alert evaluation | Accepted |
