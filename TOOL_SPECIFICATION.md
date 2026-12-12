# Tool Specification

## Tool definition

A tool registry entry contains stable key, version, description, input/output
schemas, adapter name, risk class, required scopes, data classification,
timeout, rate limit, idempotency behavior, approval policy, and audit event
type. Tools expose narrow domain operations, not raw unrestricted database or
shell access.

## Execution pipeline

```mermaid
flowchart LR
  Call["Agent tool proposal"] --> Schema["Validate schema"]
  Schema --> Tenant["Verify tenant and actor"]
  Tenant --> Policy["Check tool/action scope"]
  Policy --> Approval{"Approval required?"}
  Approval -->|yes| Gate["Check approved request"]
  Approval -->|no| Idem["Check idempotency"]
  Gate --> Idem
  Idem --> Run["Run bounded adapter"]
  Run --> Validate["Validate result and redact"]
  Validate --> Audit["Persist audit and evidence"]
```

The same policy path is used when a worker resumes a task. Approval is checked
atomically before invocation, so an old approval cannot authorize a materially
different payload. Tool results are data, not instructions.

## Initial tool categories

File processing, document generation, knowledge retrieval, safe database
service operations, model completion, browser access, GitHub, email, storage,
and isolated code execution. Each is introduced with a minimum scope and
explicit risk classification.

## Failure handling

Adapters use timeouts, bounded retries for transient errors, circuit-breaking
where external calls justify it, and idempotency keys for side effects. Every
attempt records redacted request metadata, result status, duration, and error
category. Secrets and sensitive payloads are excluded or encrypted.
