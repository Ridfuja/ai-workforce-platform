# API Design

## Conventions

The API is REST-first with JSON, OpenAPI-generated schemas, versioned under
`/api/v1`, and uses RFC 9457-style problem details for errors. IDs are opaque
UUIDs. Mutations return the persisted resource or an operation reference;
long-running work returns a task resource rather than pretending to be
synchronous.

## Resource groups

- `/auth`, `/users`, `/organisations`, `/memberships`, `/roles`
- `/workspaces`, `/projects`, `/tasks`, `/plans`, `/execution-runs`
- `/agents`, `/skills`, `/skill-imports`, `/tools`
- `/documents`, `/knowledge-sources`, `/artifacts`, `/integrations`
- `/approvals`, `/audit-events`, `/health`

## Authorization strategy

Authentication establishes user identity. Middleware resolves the selected
organization only from a trusted membership lookup, not from a claim supplied
by an untrusted body field. Application services enforce role and action
permissions. Repositories require organization context. RLS is the database
backstop. Every endpoint is reviewed for object-level authorization and
indirect access through task IDs, artifacts, jobs, and search.

## Important commands

- `POST /api/v1/tasks` creates an outcome task.
- `POST /api/v1/tasks/{id}/plan` requests analysis/planning.
- `POST /api/v1/tasks/{id}/approval` records an authorized decision.
- `GET /api/v1/tasks/{id}` returns state and timeline visibility.
- `POST /api/v1/skills/imports` creates a quarantined import operation.
- `POST /api/v1/skills/{id}/publish` changes lifecycle with authorization.
- `POST /api/v1/tools/{key}/execute` is internal/worker-only and still runs
  the complete policy/approval path.

## API safety

Validate body, query, file, and pagination limits. Apply rate limits by actor,
organization, and expensive operation. Return generic errors to clients while
logging correlated diagnostics without secrets. Use idempotency keys on
side-effecting commands.
