# Workspace Specification

A workspace is a user-facing outcome area backed by configuration, not a
separate application. It defines stable key, display metadata, intake schema,
project template, candidate agent roles, skill categories, allowed tools,
approval defaults, output expectations, and feature flags.

## Registration

Workspace definitions are versioned and validated at startup/activation. A
workspace cannot reference missing agent versions, skills, tools, schemas, or
approval policies. Tenant overrides are explicit and cannot weaken platform
security defaults.

## Initial registry entries

1. Website and App Creation
2. Lead Generation and Sales
3. Project and Task Management
4. Business Intelligence and Analytics
5. Marketing and Content Studio
6. Business Operations and Documents

## Interaction contract

```text
WorkspaceRequest {
  workspace_key, workspace_version, organisation_id,
  input, attachments[], requested_due_at?
}
WorkspacePlanContext {
  normalized_goal, required_inputs, candidate_agents[],
  candidate_skills[], permitted_tools[], approval_points[]
}
```

The frontend renders intake from the validated schema. The API validates again,
normalizes attachments, and passes only authorized context to the orchestrator.
Workspace configuration cannot directly execute tools.
