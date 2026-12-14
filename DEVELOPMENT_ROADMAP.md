# Development Roadmap

## Current implementation status

- **Phases 0–1:** implemented and locally validated against PostgreSQL,
  including migrations, RLS, tenant context, authentication, RBAC, and core
  project/task flows.
- **Phase 2:** provider-neutral AI gateway, structured generation, approvals,
  tool policy, and durable worker foundations are implemented. Live model and
  tool execution still requires configured providers.
- **Phase 3:** skill authoring, import, validation, testing, publication,
  assignment, and storage foundations are implemented.
- **Phase 4:** website/app brief intake, generated project files, artifact
  browsing/editing, build queues, verification, and deployment adapter
  foundations are implemented. Production sandbox and deployment execution
  remain external-input gates.
- **Phases 5–8:** not implemented; they remain future roadmap work.

## Phase 0 - complete with this foundation

Establish requirements, architecture, schema, security model, registries,
execution contracts, approval model, API strategy, testing strategy, and Phase
1 plan. No product workflow is claimed operational in this phase.

## Phase 1 - core platform foundation

1. Scaffold `apps/web`, `apps/api`, shared schemas, and local Docker Compose.
2. Add PostgreSQL, Redis, object storage configuration, health checks, and
   Alembic migrations.
3. Implement authentication, organizations, memberships, roles, and tenant
   context.
4. Implement workspace registry with the six initial configurations.
5. Implement projects, tasks, and dashboard navigation using real data.
6. Add RLS policies and cross-tenant integration tests.
7. Add CI checks: formatting, type checking, unit tests, migrations, and
   frontend build.

**Acceptance:** local startup works; users authenticate; organizations and
memberships work; direct API and background paths cannot cross tenants; the
dashboard reads persisted application data; core flows have automated tests.

## Phase 2 - AI infrastructure

Provider abstraction, model routing, structured outputs, registry-backed agents
and tools, plan generation, durable workers, task monitoring, retries, and the
approval engine.

**Acceptance:** a real request creates a persisted plan; approved permitted
steps execute; restart/resume works; restricted tools cannot execute without
approval; errors and evidence are recorded.

## Phase 3 - skill management centre

Manual skill authoring, SKILL.md and ZIP import, validation, tests, versioning,
publication, assignment, activation, deactivation, and execution history.

**Acceptance:** an authorized administrator adds and assigns a tested skill
without changing orchestrator source.

## Phase 4 - website and app creation

Brief intake, project planning, generated files, isolated execution, testing,
preview, revision, and approval-gated deployment.

## Phase 5 - remaining workspaces

Deliver real capabilities incrementally, with workspace-specific acceptance
tests and no nonfunctional UI-only claims.

## Phase 6 - industry configurations

Package industry-specific registries and policy defaults without forking the
application.

## Phase 7 - hardening

Security, performance, AI evaluation, reliability, backup/restore, monitoring,
and UX optimization.

## Phase 8 - commercialisation

Only after the core product is proven: entitlements, usage metering, pricing,
payments, billing, commercial onboarding, and white-label options.

## Phase 1 implementation order

Identity/tenant context -> schema/migrations -> authorization/RLS -> API
conventions -> workspace registry -> projects/tasks -> web shell/dashboard ->
integration/security tests -> CI and developer documentation.
