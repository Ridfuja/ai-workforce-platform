# Testing Strategy

## Test layers

- **Unit:** state machines, policy decisions, schema validation, registry
  compatibility, parsers, redaction, retry classification.
- **Integration:** FastAPI services with PostgreSQL migrations, RLS policies,
  Redis/worker dispatch, object storage, and model-provider contract fakes.
- **Security:** cross-tenant reads/writes, manipulated IDs, membership changes,
  worker context, archive traversal, zip bombs, prompt injection, confused
  deputy tool calls, secret leakage, rate limits, and approval bypass.
- **Frontend:** component and form tests, accessibility checks, error/empty
  states, and API contract handling.
- **End-to-end:** authenticate -> organization -> workspace -> task -> plan ->
  approval -> execution -> artifact, plus restart/resume and rejection paths.
- **Evaluation:** agent/skill datasets, structured output validity, refusal
  cases, retrieval relevance, tool selection, and regression comparisons.

## Required properties

Tests must prove tenant denial through direct API requests, background jobs,
search, artifact URLs, knowledge retrieval, and agent memory/context. Tests must
assert that an approval is required and enforced at execution, not merely
rendered in the frontend.

## Fixtures and environments

Use synthetic tenants, documents, credentials, and model responses. No
production data or real secrets. Prefer deterministic provider fakes for unit
and integration tests; reserve live provider tests for explicitly configured,
non-default environments.

## CI gates

Formatting/lint, type checking, unit tests, migration validation, integration
tests, security tests, frontend build, and documentation link checks. Flaky
tests are quarantined with an owner and expiry date, not silently ignored.

## Operational validation

Before Phase 4, rehearse worker restart, lease expiry, duplicate delivery,
database backup/restore, object-store recovery, queue outage, provider outage,
approval expiration, and safe task cancellation.
