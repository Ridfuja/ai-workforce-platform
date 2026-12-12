# Product Requirements

## Product goal

Enable independent organisations to use configurable AI workforces to produce
real business deliverables under explicit permissions, durable execution, and
human oversight.

## Users and tenancy

The primary tenant is an organisation. A user may belong to one or more
organisations through memberships, with a selected organisation context for
each request. Roles initially include Platform Administrator, Organisation
Owner, Organisation Administrator, Manager, and Standard User.

Organization-owned users, projects, tasks, documents, knowledge, agents,
skills, integrations, logs, approvals, and settings must never cross tenant
boundaries.

## Functional requirements

1. Users can enter an organisation workspace and choose a registered business
   workspace.
2. A workspace can collect a typed outcome request and the minimum required
   inputs.
3. The orchestrator can analyse a request, retrieve relevant registry entries,
   produce a structured plan, and request approval.
4. Approved plans create persistent tasks, subtasks, dependencies, execution
   runs, logs, and deliverables.
5. Agents operate only through assigned skills, permitted tools, approved
   knowledge scopes, and explicit execution settings.
6. Consequential tools pause for approval at the enforcement boundary.
7. Administrators can create, import, validate, test, version, publish,
   activate, deactivate, assign, and archive skills without changing
   orchestrator source code.
8. The initial six workspaces are registered configurations, not separate
   applications: Website and App Creation; Lead Generation and Sales; Project
   and Task Management; Business Intelligence and Analytics; Marketing and
   Content Studio; Business Operations and Documents.
9. Website and App Creation eventually generates real files, executes in an
   isolated environment, tests, previews, and revises an existing project.
10. Users can continue a project later with its prior context and artifacts.

## Non-functional requirements

- Security: defense in depth, least privilege, secure file handling, auditable
  actions, and tested cross-tenant denial.
- Reliability: task state survives restarts; retries are bounded and
  idempotent; paused tasks can resume.
- Extensibility: new workspaces, agents, skills, tools, and model providers use
  versioned registries and contracts.
- Maintainability: modular monolith, explicit boundaries, migrations, typed
  schemas, and ADRs.
- Observability: structured logs, correlation IDs, task timelines, metrics,
  error details without secrets, and audit events.
- Accessibility and UX: responsive, keyboard-usable, clear status, empty and
  error states; the product must feel like workforce management, not a chat
  transcript.
- Performance targets will be baselined in Phase 1. Long-running work must be
  asynchronous and must not block API requests.

## Explicit exclusions

Billing, payment gateways, paid plans, credit purchases, subscription
enforcement, autonomous medical diagnosis/treatment, and unrestricted agent
access are out of scope for the current phase.

## Acceptance principle

Functionality counts only when it is backed by real persistence, authorization,
execution, validation, and tests appropriate to its risk.
