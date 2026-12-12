# System Architecture

## Architectural stance

Use a modular monolith with a durable worker plane. The API, domain modules,
orchestrator, registries, and persistence initially deploy together, while
model providers, storage, execution sandboxes, and external systems are
adapters behind interfaces. This keeps Phase 1 operable without prematurely
introducing distributed-service coordination.

## Context and containers

```mermaid
flowchart TB
  User["Organisation user"] --> Web["Next.js web app"]
  Web --> API["FastAPI API"]
  API --> Auth["Identity and authorization"]
  API --> Domain["Domain modules"]
  API --> Orch["Orchestrator"]
  Orch --> Registry["Workspace / agent / skill / tool registries"]
  Orch --> Model["Provider-neutral model gateway"]
  Orch --> Queue["Durable task queue"]
  Queue --> Worker["Execution workers"]
  Worker --> Tool["Policy-enforced tool runtime"]
  Tool --> Sandbox["Isolated execution environments"]
  Domain --> DB[("PostgreSQL + pgvector")]
  Worker --> DB
  API --> Storage[("S3-compatible object storage")]
  Tool --> External["Approved external integrations"]
  API --> Audit["Audit and observability"]
  Worker --> Audit
```

## Boundaries

- **Web** renders configured workspaces and task views; it never authorizes
  tenant access.
- **API** authenticates requests, resolves organization context, validates
  schemas, and calls application services.
- **Domain modules** own business invariants for identity, organizations,
  projects, documents, knowledge, and configuration.
- **Orchestrator** converts outcomes into plans and execution commands. It
  reads registries; it does not contain per-workspace hardcoded prompts.
- **Agent runtime** executes a versioned agent contract with selected skills,
  knowledge references, and scoped tools.
- **Tool runtime** is the security boundary for permissions, approvals,
  idempotency, timeouts, audit, and result validation.
- **Worker plane** leases durable commands and records state transitions; it is
  restartable and horizontally scalable.
- **Persistence** is the source of truth for state, while object storage holds
  large artifacts with metadata and access checks in PostgreSQL.

## Request lifecycle

```mermaid
sequenceDiagram
  actor U as User
  participant W as Web
  participant A as API
  participant O as Orchestrator
  participant R as Registries
  participant D as Database
  participant Q as Queue
  U->>W: Submit outcome request
  W->>A: Authenticated request + organization context
  A->>D: Validate membership and create task
  A->>O: Analyse task
  O->>R: Retrieve workspace, agents, skills, tools
  O->>D: Persist plan and dependencies
  O-->>A: Plan + required approval
  A-->>W: Awaiting approval
  U->>W: Approve plan
  W->>A: Approval command
  A->>D: Record approval and transition task
  A->>Q: Enqueue durable execution
  Q-->>A: Task status is queryable
```

## Orchestration lifecycle

1. Normalize the outcome and workspace inputs.
2. Resolve organization policy and user permissions.
3. Retrieve candidate agents and skills by metadata; apply explicit assignment
   and scope filters.
4. Ask the model gateway for a typed plan, never executable arbitrary code.
5. Validate plan schema, tool requirements, dependencies, approval points, and
   policy constraints.
6. Persist an immutable plan revision and human-readable explanation.
7. Await approval when required, then enqueue commands.
8. Workers execute one idempotent step at a time and append events.
9. Re-plan only through a recorded revision when failure or user change makes
   the current plan invalid.
10. Validate outputs, assemble deliverables, and complete or fail explicitly.

## Provider and execution choices

- **Frontend:** Next.js, React, TypeScript, and Tailwind CSS, with an internal
  accessible component layer.
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, and Alembic.
- **Database:** PostgreSQL; pgvector is optional and introduced only for
  retrieval workloads that need embeddings.
- **Background work:** Redis as broker/result coordination infrastructure and a
  task-queue adapter. Celery is the initial candidate; the application should
  depend on an internal `TaskDispatcher` interface.
- **Storage:** S3-compatible object storage with opaque keys and signed,
  short-lived access URLs.
- **AI:** `ModelProvider` and `StructuredCompletion` interfaces so providers,
  routing, retries, and safety policies remain replaceable.
- **Deployment:** Docker Compose for local development; production deployment
  is intentionally deferred until operational requirements are measured.

## Important trade-offs

PostgreSQL is preferred over a document database because tenant-scoped
relational invariants, approvals, audit records, task dependencies, and
transactional state transitions are central. JSONB remains available for
versioned configuration payloads, with typed validation at the boundary.

Redis/Celery is preferred over in-process background tasks because task state
must survive API restarts. A dispatcher interface preserves the option to
replace the queue if scale or delivery semantics require it.

RLS is a backstop, not the application authorization model. Service code must
resolve and verify tenant context before accessing data; database policies
provide defense in depth for accidental query omissions.

## Deployment and observability

The minimum deployment units are web, API, worker, PostgreSQL, Redis, and
object storage. Every request and execution run carries a correlation ID.
Metrics include queue latency, task duration, retries, approval wait time,
tool denials, model latency, and failure rate. Logs are structured and
redacted; audit events are append-oriented and access-controlled.

## References

- FastAPI security and OpenAPI: https://fastapi.tiangolo.com/reference/security/
- SQLAlchemy asyncio: https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html
- PostgreSQL row security: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
