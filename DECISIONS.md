# Architecture Decisions

This file is the index and concise record for Phase 0 decisions. Detailed
records can be added under `docs/adr/` when a decision needs independent
discussion or is later superseded.

## ADR-0001 - Modular monolith first

**Status:** Accepted

**Context:** The product needs many coordinated domains but is not yet at a
scale that justifies distributed-service operations.

**Decision:** Start with a modular monolith plus durable workers and explicit
interfaces around external providers. Extract services only for a demonstrated
scale, isolation, or deployment need.

**Consequences:** Lower operational complexity and easier transactions; module
boundaries and dependency checks must be enforced to avoid a monolith without
structure.

## ADR-0002 - PostgreSQL as system of record

**Status:** Accepted

**Context:** Tenancy, memberships, task dependencies, approvals, audit, and
configuration require relational constraints and transactions.

**Decision:** Use PostgreSQL with JSONB for bounded flexible configuration and
optional pgvector for semantic retrieval.

**Alternatives:** A document database would simplify arbitrary configuration but
weaken relational invariants; a separate vector database would add operations
before retrieval scale is known.

**Consequences:** Strong consistency and mature RLS; schema and migration
discipline are required.

## ADR-0003 - Defense-in-depth tenant isolation

**Status:** Accepted

**Decision:** Enforce organization context in API/service repositories and add
PostgreSQL RLS as a default-deny backstop. Workers carry scoped context and
platform administration uses explicit audited paths.

**Consequences:** More setup and integration testing, substantially smaller
blast radius for query or job mistakes.

## ADR-0004 - Registry-driven capabilities

**Status:** Accepted

**Decision:** Workspaces, agents, skills, and tools are versioned registry
entries with typed contracts and assignments. The orchestrator discovers them
through metadata and policy filters rather than hardcoded per-workspace logic.

**Consequences:** New capabilities can be added through controlled data and
administrative workflows; registry validation and compatibility rules become
critical.

## ADR-0005 - Tool boundary owns authorization and approval

**Status:** Accepted

**Decision:** Tool execution validates identity, tenant, permissions, approval,
schema, idempotency, timeout, and audit requirements immediately before
invocation.

**Consequences:** Agents remain flexible without becoming a security authority;
the tool runtime is a high-value, heavily tested boundary.

## ADR-0006 - Provider-neutral model gateway

**Status:** Accepted

**Decision:** Depend on typed model-provider interfaces and structured outputs;
provider adapters handle credentials, routing, retries, and capabilities.

**Consequences:** More interface work and capability negotiation, but avoids
vendor lock-in and keeps domain code testable with deterministic adapters.

## ADR-0007 - Billing deferred

**Status:** Accepted

**Decision:** Do not implement payments, plans, billing, credits, or subscription
enforcement until Phase 8. Preserve organization and entitlement seams for a
future addition.

**Consequences:** Faster proof of product value and less premature commercial
coupling; future commercial requirements must be designed before Phase 8.

## ADR-0008 - External execution and deployment boundaries

**Status:** Accepted

**Decision:** Project verification and deployment jobs are persisted in
PostgreSQL, dispatched through Redis with organization context, and audited at
each state transition. Untrusted project commands must execute through a
separately provisioned sandbox adapter; deployment jobs must execute through an
explicit provider adapter. API and ordinary worker containers must never run
generated project code directly.

**Consequences:** Local development can validate queueing and failure handling
without pretending that a deployment occurred. Production requires a pinned
sandbox image, an execution adapter, deployment-provider credentials, and
provider-specific rollback behavior before jobs may report success.
