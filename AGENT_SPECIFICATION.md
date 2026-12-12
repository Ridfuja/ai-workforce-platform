# Agent Specification

## Agent definition

An agent is a versioned role definition, not a free-floating prompt. Its
configuration includes stable ID, name, role, responsibilities, system
instructions, input and output schemas, assigned skill references, permitted
tool/action scopes, knowledge scopes, execution limits, evaluation criteria,
status, and version.

## Runtime contract

```text
AgentRequest {
  task_id, organisation_id, actor_id, agent_version_id,
  input, skill_context[], knowledge_refs[], allowed_tools[], constraints
}
AgentResult {
  status, structured_output, artifact_refs[], tool_calls[], evidence[],
  validation_results[], errors[], usage
}
```

The runtime receives immutable version references and a scoped execution
context. It may propose tool calls, but the tool runtime decides whether they
are allowed.

## Lifecycle

Draft -> Validating -> Tested -> Approved -> Active -> Deprecated -> Archived.
Versions are immutable after activation. Deactivation prevents new assignment
while allowing policy-defined completion or cancellation of existing runs.

## Evaluation

Agent tests use representative inputs, schema checks, policy checks, tool-call
fixtures, refusal cases, and regression datasets. Evaluation results are
stored with the agent version and never treated as permission to bypass policy.
