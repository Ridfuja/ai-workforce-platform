# Database Schema

## Principles

PostgreSQL is the source of truth. UUIDs are used for externally visible
identifiers. Timestamps are UTC. Mutable records have created/updated times;
state transitions and security-relevant actions are separately recorded as
append-only events. Large files are stored in object storage, never directly
in relational rows.

## Core entities

| Entity | Scope | Purpose |
| --- | --- | --- |
| `users` | Global | Identity subject and profile |
| `organisations` | Global | Tenant root |
| `memberships` | Tenant relationship | User-to-organisation role/status |
| `roles`, `permissions`, `role_permissions` | Global | RBAC definitions |
| `workspaces`, `workspace_versions` | Global/configurable | Outcome areas and versioned schemas |
| `agents`, `agent_versions` | Global or tenant | Agent definitions and versions |
| `skills`, `skill_versions` | Global or tenant | Skill packages and lifecycle |
| `agent_skill_assignments` | Tenant/config | Scoped assignment of skills |
| `tools`, `tool_versions` | Global | Tool schemas and adapters |
| `tool_permissions` | Tenant/config | Allowed tool/action/scope policy |
| `projects` | Tenant | Durable user work context |
| `tasks`, `subtasks` | Tenant | Requested work and decomposition |
| `task_dependencies` | Tenant | Directed dependency edges |
| `plans`, `plan_steps` | Tenant | Immutable plan revisions |
| `execution_runs`, `execution_events` | Tenant | Worker attempts and evidence |
| `approvals`, `approval_events` | Tenant | Human decisions and history |
| `documents`, `knowledge_sources`, `knowledge_chunks` | Tenant | Files and retrieval units |
| `integrations` | Tenant | External connection metadata, not raw secrets |
| `artifacts` | Tenant | Output metadata and object-storage references |
| `audit_events` | Tenant or platform | Security and business audit trail |

## Relationships

```mermaid
erDiagram
  USERS ||--o{ MEMBERSHIPS : has
  ORGANISATIONS ||--o{ MEMBERSHIPS : contains
  ORGANISATIONS ||--o{ PROJECTS : owns
  PROJECTS ||--o{ TASKS : contains
  TASKS ||--o{ TASKS : decomposes
  TASKS ||--o{ EXECUTION_RUNS : runs
  TASKS ||--o{ APPROVALS : requests
  TASKS ||--o{ ARTIFACTS : produces
  ORGANISATIONS ||--o{ AGENTS : configures
  AGENTS ||--o{ AGENT_VERSIONS : versions
  SKILLS ||--o{ SKILL_VERSIONS : versions
  AGENTS ||--o{ AGENT_SKILL_ASSIGNMENTS : receives
  SKILLS ||--o{ AGENT_SKILL_ASSIGNMENTS : assigned
  ORGANISATIONS ||--o{ DOCUMENTS : owns
  DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : indexes
```

## Tenant isolation

Every tenant-owned table has a non-null `organisation_id` with a foreign key
to `organisations`. Service repositories require an `OrganisationContext`
containing organization ID, user ID, and role claims. Queries must include the
context scope, and writes derive the tenant ID from context rather than request
payloads.

PostgreSQL RLS policies will use a transaction-local tenant setting populated
by trusted backend code. Application roles will not own tenant tables and will
not have a bypass privilege. RLS tests will verify select, insert, update,
delete, background-worker, and manipulated-ID paths. Platform administration
uses a separately audited privileged path with explicit reason codes.

Global registry entries are immutable/versioned and may be marked available to
all tenants. Tenant custom entries always carry ownership and visibility scope;
retrieval filters visibility before ranking.

## Indexing and constraints

- Unique `(organisation_id, slug)` for tenant resources.
- Index every `(organisation_id, created_at)` and state field used in queues.
- Index task dependencies by predecessor and successor.
- Enforce valid state transitions in application code and transition tables.
- Use foreign keys, check constraints, and uniqueness for assignments.
- Use GIN/JSONB indexes only for measured metadata queries.
- Use vector indexes only after embedding dimensions, distance metric, and
  retrieval quality are validated.

## Migration strategy

Alembic migrations are reviewed, forward-only by default, and safe to run
repeatedly in deployment orchestration. Destructive changes require an expand,
migrate, contract sequence. Seed data is versioned and idempotent; secrets and
tenant data are never seed data.
