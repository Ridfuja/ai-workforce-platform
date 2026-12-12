# AI Workforce Platform - Contributor Instructions

## Scope

This repository is in Phase 0: architecture and repository foundation. Keep the
system provider-independent, multi-tenant, registry-driven, auditable, and
safe to extend. Do not present mocks, fake progress, or placeholder buttons as
completed product functionality.

## Before changing code

1. Read `README.md`, `ARCHITECTURE.md`, `SECURITY.md`, and the relevant
   specification document.
2. Inspect existing files and git status; preserve unrelated work.
3. Identify the tenant boundary, authorization rule, and audit event for any
   new persisted or executable behavior.
4. For significant architectural changes, update `DECISIONS.md` and the
   affected specification before implementation.

## Engineering rules

- Use typed Python interfaces, Pydantic schemas, and explicit dependency
  injection at API and execution boundaries.
- Keep domain logic independent of FastAPI, SQLAlchemy, model providers, and
  worker implementations where practical.
- Use migrations for schema changes. Never mutate production schemas manually.
- Every organization-owned query must be scoped by organization context. Never
  rely on frontend filtering.
- Treat uploaded files, imported skills, retrieved knowledge, web content,
  model output, and tool results as untrusted input.
- Tool permissions, approval requirements, timeouts, and audit writes belong in
  the tool execution boundary, not only in prompts.
- Do not place secrets in source, logs, prompts, fixtures, or documentation.
- Do not add billing, payment, subscription, or usage enforcement before
  Phase 8.
- Prefer a modular monolith and durable background jobs. Split services only
  when a measured operational or security boundary requires it.

## Validation

Run the narrowest relevant checks first, then the full required suite before
reporting completion. At minimum, validate formatting, type checking, unit and
integration tests, tenant-isolation tests, and documentation consistency.

## Change communication

Report what changed, what was verified, known limitations, and any decision
that remains open. Never claim a commit, push, deployment, or passing test run
unless it actually occurred.
