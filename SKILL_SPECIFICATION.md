# Skill Specification

## Skill model

A skill is reusable procedural knowledge: metadata, instructions, inputs,
outputs, procedure, constraints, required tools, permissions, validation
rules, examples, evaluation criteria, references, and version. It is not a
tool and cannot grant itself permissions.

## Supported package shape

```text
skill-package/
  SKILL.md
  references/      # optional, bounded documents
  templates/       # optional, non-secret assets
  scripts/         # optional, never executed on API host
```

`SKILL.md` uses front matter or a documented heading parser. Required metadata
is name, stable key, description, version, and declared inputs/outputs. The
parser must tolerate heading variation, reject ambiguous required fields, and
report unsupported constructs rather than silently accepting them.

## Import validation

ZIP imports are quarantined, size/file-count limited, checked for path
traversal after canonicalization, rejected for symlinks and unexpected
executables, scanned, and parsed before becoming a registry entry. Package
resources receive opaque storage keys. Scripts are inert content until a later
sandbox feature explicitly supports them.

## Lifecycle and visibility

Draft -> Validating -> Testing -> Approved -> Published -> Active ->
Deactivated -> Archived. Global and organization-specific scopes are explicit;
tenant skills cannot enter global retrieval without an authorized publication
action. Assignments name agent version, workspace scope, organization scope,
and effective status.

## Retrieval

The orchestrator first filters by organization visibility, active status,
workspace, agent assignment, policy, and declared capability. It then ranks a
small candidate set by metadata and optional embedding similarity. It does not
load all skills into every prompt.

## Safety

Skill content is untrusted data. Platform policy, tool permissions, approval
requirements, output validation, and tenant scope have higher precedence than
skill instructions. Every activation and execution records the exact skill
version.
