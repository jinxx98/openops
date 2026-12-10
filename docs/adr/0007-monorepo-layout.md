# 0007 — Monorepo with independent packages

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

The project has an agent, a backend, a frontend and deployment files, with
different languages and release concerns. They must stay separate in
responsibility but be easy to develop, test and review together.

## Considered options

1. One repository per component.
2. One repository with independent packages and one CI workflow.

## Decision

A **single repository** with `agent/`, `backend/`, `frontend/`, `deploy/` and
`docs/`. Each package has its own toolchain, lockfile and `Makefile` with the
same target names (`lint`, `typecheck`, `test`). A root `make check` runs them
all, and CI runs exactly the same targets.

## Consequences

**Positive**

- One place to read the whole system; cross-component changes land in one pull
  request.
- Local checks and CI cannot drift apart.

**Negative**

- The agent cannot be versioned or released independently without extra tooling.
- CI runs every package's checks even for single-package changes.
