# Security and Governance

## Threat model

Treat users, uploaded files, imported ZIPs, SKILL.md instructions, model
outputs, retrieved knowledge, browser content, external tool results, and
third-party integrations as untrusted. Main threats are cross-tenant access,
prompt injection, confused-deputy tool use, malicious archives, unsafe code
execution, secret leakage, replayed commands, abusive workloads, and audit
tampering.

## Controls

- **Identity:** OIDC-compatible authentication in the API; short-lived access
  tokens, secure session handling, MFA/SSO later as an adapter capability.
- **Authorization:** organization membership plus RBAC and action-level policy;
  deny by default; platform-admin actions require explicit audit context.
- **Tenant isolation:** organization context in every service call, mandatory
  tenant columns, RLS defense in depth, scoped worker messages, and direct API
  cross-tenant tests.
- **Secrets:** environment/secret manager injection; never in prompts, logs,
  database JSON, source, artifacts, or client bundles. Integrations store
  references and encrypted secret material only.
- **Input/files:** content-type and size limits, malware scanning, decompression
  quotas, canonical path checks, safe filenames, quarantine before parsing,
  and object-store access through short-lived signed URLs.
- **Prompt injection:** system policy and tool authorization are outside model
  text; retrieved content is labelled data; tool calls require schema and
  policy validation; no content can grant permissions.
- **Tools:** allowlisted tool/action pairs, resource scopes, timeouts, rate
  limits, idempotency keys, output validation, approval gates, and audit events.
- **Execution:** imported scripts never run on the API host; later sandboxes
  use non-root isolation, CPU/memory/time quotas, restricted filesystem and
  network, ephemeral credentials, and no production credential access.
- **Background work:** signed/scoped commands, lease expiry, duplicate-safe
  handlers, bounded retries, dead-letter handling, and tenant context checks.
- **Privacy:** data minimization, retention/deletion policies, access logs,
  export controls, and redaction of sensitive fields.

## Approval enforcement

Deployment, external messaging, publishing, privileged infrastructure, and
important-record mutation require a tool-level approval policy. An agent cannot
avoid approval by asking another agent to invoke the same restricted action.
Approval state is checked atomically immediately before tool execution.

## Security validation

Phase 1 must include authorization and tenant isolation integration tests.
Later phases add archive traversal tests, malicious prompt fixtures, tool
confused-deputy tests, secret-redaction tests, sandbox escape tests, dependency
scanning, SAST, DAST, rate-limit tests, backup restoration, and incident
runbooks.

## Incident response

Preserve correlation IDs and audit events, revoke affected credentials, pause
the relevant tool/integration, identify tenant impact, notify appropriate
owners, remediate, and record a post-incident decision. Do not expose internal
stack traces or secrets to end users.
