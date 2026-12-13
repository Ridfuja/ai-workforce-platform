# AI Workforce Platform

An extensible, multi-tenant SaaS foundation for organisations to request
business outcomes and have controlled AI agents plan and perform the work.

The platform is intentionally outcome-driven: users select a workspace and
describe a goal; the orchestrator proposes a plan; agents execute through
scoped tools and skills; durable task state, approvals, evidence, and
deliverables remain available for review.

## Current status

This repository is at **Phase 0 - Architecture and Repository Foundation**.
It contains the product and technical baseline only. The first operational
workspace will be Website and App Creation, but its execution workflow is
planned for a later milestone.

## Architectural position

- Modular monolith first; independently replaceable adapters at boundaries.
- Next.js/React/TypeScript frontend and Python/FastAPI backend.
- PostgreSQL as the system of record, with pgvector only where semantic
  retrieval is justified.
- Redis-backed durable worker execution using an adapter around the selected
  task queue.
- Registry-driven workspaces, agents, skills, and tools.
- Organization context enforced in API/service code and reinforced with
  PostgreSQL Row Level Security.
- Human approval enforced at the tool boundary for consequential actions.
- Provider-neutral model gateway with structured input/output contracts.

## Documentation map

| Document | Purpose |
| --- | --- |
| `PRODUCT_REQUIREMENTS.md` | Functional and quality requirements |
| `ARCHITECTURE.md` | Components, boundaries, flows, and stack |
| `DATABASE_SCHEMA.md` | Entities, relationships, isolation, and migrations |
| `SECURITY.md` | Threat model and security controls |
| `DEVELOPMENT_ROADMAP.md` | Milestones and acceptance criteria |
| `DECISIONS.md` | Architecture decision record index and decisions |
| `AGENT_SPECIFICATION.md` | Agent contract and lifecycle |
| `SKILL_SPECIFICATION.md` | Dynamic skill package and safety model |
| `TOOL_SPECIFICATION.md` | Tool contracts and permission enforcement |
| `WORKSPACE_SPECIFICATION.md` | Configurable workspace model |
| `TASK_EXECUTION_SPECIFICATION.md` | Durable orchestration and worker lifecycle |
| `APPROVAL_SPECIFICATION.md` | Human approval model |
| `API_DESIGN.md` | API boundaries and authorization strategy |
| `TESTING_STRATEGY.md` | Test pyramid and security verification |

## Planned repository shape

```text
apps/                 # web and api entrypoints
engine/               # orchestration, agents, skills, tools, tasks, approvals
modules/              # organization, identity, projects, documents, knowledge
packages/             # shared schemas and SDK contracts
integrations/         # model, storage, GitHub, email, CRM adapters
infrastructure/       # Docker, database, deployment, observability
tests/                # unit, integration, security, end-to-end
docs/adr/             # durable architecture decisions
scripts/              # safe developer and validation commands
```

Only create a directory when it contains a real implementation or an
intentional, documented artifact.

## Local development

Phase 1 now includes the initial Docker Compose environment, FastAPI/Next.js
scaffolding, database models, Alembic migrations, authentication endpoints,
organization-scoped project/task endpoints, and the workspace registry.

Copy `.env.example` to `.env`, then start the development environment with:

```text
docker compose up --build
```

The web application is available at `http://localhost:3000`, the API at
`http://localhost:8000`, API documentation at `http://localhost:8000/docs`,
and MinIO at `http://localhost:9001`. The first startup runs the migration job
before the API. Never use production credentials for local development.

## Project rules

Billing is explicitly deferred until Phase 8. Do not add payment gateways,
plans, checkout, credits, or subscription enforcement to earlier phases.
