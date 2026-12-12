# Task Execution Specification

## State machine

```text
CREATED -> ANALYSING -> PLANNING -> AWAITING_APPROVAL -> APPROVED -> QUEUED
QUEUED -> RUNNING -> COMPLETED
RUNNING -> PAUSED | RETRYING | FAILED | CANCELLED
RETRYING -> QUEUED | FAILED
PAUSED -> QUEUED | CANCELLED
```

Transitions are explicit, validated, timestamped, and actor/reason recorded.
Invalid transitions fail closed.

## Persistence model

Tasks reference organization, project, requester, workspace version, current
plan revision, state, priority, and cancellation metadata. Subtasks reference
parent task, agent version, skill versions, input/output artifacts, and
dependency edges. Execution runs record worker lease, attempt, start/end,
heartbeat, status, retry policy, error category, and evidence. Execution events
provide an append-oriented timeline.

## Worker lifecycle

1. API persists task and outbox event in one transaction.
2. Dispatcher publishes a scoped command; an outbox relay retries publication.
3. Worker leases the command, verifies tenant and plan version, and records a
   run before invoking the agent.
4. Each step is idempotent or has a compensating action. Heartbeats renew the
   lease; expiry allows safe recovery according to retry policy.
5. Worker validates output, persists evidence, and advances the state in a
   transaction.

## Recovery

Application restart does not lose state. Recoverable failures use bounded,
jittered retries; non-recoverable failures move to FAILED with user-safe error
details and internal diagnostics. Paused approval tasks resume from their
persisted step and never replay an already committed side effect without an
idempotency check.

## Cancellation and retention

Cancellation is cooperative for running work and prevents new steps. Retention
policies apply to logs, model traces, artifacts, and uploaded files separately;
audit records follow legal and organizational policy.
