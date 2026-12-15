# Changelog

All notable changes to OpenOps are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2026-12-15

### Fixed

- The dashboard's sidebar stays in view while a long page scrolls, so navigation,
  the theme switch and sign-out are always reachable. On a desktop window they
  used to sit below the fold of the server detail page.

## [0.1.0] - 2026-12-14

The first release: a complete path from a monitored server to an operator's
dashboard, with a demo that runs on one machine.

### Added

- **Agent** (Python standard library only): CPU, memory, disk per mount, network
  and uptime from `/proc`, reported in the scope of the server's cgroup v2 limits
  when it has them; process, TCP, HTTP and systemd service checks; an in-memory
  buffer with batched sends, backoff and retries; configuration from a TOML file
  or environment variables, HTTPS required except on loopback.
- **Backend** (FastAPI, PostgreSQL): authenticated, idempotent ingestion with
  per-server API keys and a limit of 120 requests a minute per server; alert
  rules (global or per server) evaluated in timestamp order as samples arrive;
  service and offline alerts, at most one firing alert per problem; alerts on an
  offline server kept open and marked unverified; an event log; a read API for
  the dashboard with history aggregated to at most 300 points; a single
  administrator sign-in with server-side sessions and CSRF protection; hourly
  retention (7 days of samples, 90 days of resolved alerts and events).
- **Dashboard** (React, TypeScript): overview, server list, server detail with
  charts and their data tables, service checks, alerts with editable rules,
  event log, in-page notices for new alerts, light and dark themes. Targets
  WCAG 2.2 AA, checked with axe in a real browser, keyboard-only journeys and a
  manual review.
- **Demo**: `make demo` starts PostgreSQL, the backend, the dashboard and three
  Ubuntu 24.04 servers (nginx, a Python API, PostgreSQL) with real agents;
  scenarios create real CPU, memory, disk and network load, stop services and
  take servers offline.
- **Documentation**: tutorial, how-to guides, agent and API references, quality
  report, architecture overview with diagrams, and nine decision records.

### Known limitations

- The dashboard has not yet been tested with a screen reader; see
  [Quality](docs/reference/quality.md).
- There is no installation package or guide for real servers yet; monitoring
  them needs the backend behind HTTPS.
- The agent's buffer is in memory, and the backend runs as a single process.

[Unreleased]: https://github.com/jinxx98/openops/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/jinxx98/openops/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/jinxx98/openops/releases/tag/v0.1.0
