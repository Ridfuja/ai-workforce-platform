# Approval Specification

## Purpose

Approval is a policy-enforced transition for consequential actions, not a UI
decoration. Policies classify actions by risk, data sensitivity, organization
settings, and actor role.

## Approval request

An approval contains organization, task and execution references, requesting
agent/version, exact action and typed payload digest, reason, affected
resources, required approver role, status, timestamps, decision, rejection
reason, expiration, and prior event references. Sensitive payloads are not
shown in plaintext unless the approver is authorized.

## Lifecycle

`REQUESTED -> APPROVED | REJECTED | EXPIRED | CANCELLED`.

Approval events are append-only. Approval is bound to the exact tool version,
resource scope, and payload digest. Any material change creates a new request.
Self-approval is denied where policy requires separation of duties.

## Enforcement

The tool runtime re-evaluates current policy and atomically verifies approval
immediately before side effect. Agent instructions, UI state, cached plans, or
delegation to another agent cannot bypass this check.

## Examples

Deployment, external email, social publishing, privileged infrastructure,
sensitive integration changes, and important-record mutation default to
approval. Read-only, low-risk operations may be policy-configured as automatic.
