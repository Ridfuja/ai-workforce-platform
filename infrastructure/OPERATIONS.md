# Operations Runbook

See [PRODUCTION_CHECKLIST.md](./PRODUCTION_CHECKLIST.md) for the complete
credential, release, recovery, and external-provider readiness gates.

## Local stack

Validate and start the stack with:

```powershell
docker compose config --quiet
docker compose build migrate test api worker verification-worker deployment-worker web
docker compose up -d
docker compose ps -a
curl --fail http://localhost:8000/ready/workers
docker compose run --rm test
docker compose run --rm web npm audit --audit-level=high
docker compose run --rm web npm run lint
docker compose run --rm web npm run build
```

The migration service is the only service that changes the PostgreSQL schema.
The test service must exit successfully before a release is considered locally
validated.

## Database backup and restore

Create a logical backup before a production migration:

```powershell
docker compose exec -T postgres pg_dump -U $env:POSTGRES_USER -d $env:POSTGRES_DB --format=custom | Set-Content -Encoding Byte .\backup.dump
```

Restore only into an explicitly selected maintenance database after verifying
the backup checksum and stopping application writers:

```powershell
Get-Content .\backup.dump -Encoding Byte | docker compose exec -T postgres pg_restore -U $env:POSTGRES_USER -d $env:POSTGRES_DB --clean --if-exists
```

The commands above are operational procedures, not part of the normal test
workflow. Production backups must be encrypted, access-controlled, retained,
and periodically restore-tested.

## Release gates

1. CI passes Compose validation, migrations, PostgreSQL-backed tests, and the
   Next.js production build.
2. Production settings use a unique JWT secret, secure cookies, a non-local
   HTTPS origin, secure object storage, and enabled authentication rate limits.
3. The sandbox image is pinned by digest and the sandbox adapter enforces the
   documented command, network, CPU, memory, process, output, and artifact
   limits.
4. A deployment provider adapter is configured with credentials supplied by a
   secret manager. The adapter must support status polling and rollback.
5. A preview deployment is verified before any production approval.

## External adapter contracts

The sandbox executor receives `POST /v1/execute` with the organisation,
project, and build IDs, an allowlisted command, fixed `/workspace` workdir,
network-disabled flag, resource limits, and an immutable artifact manifest
containing paths, storage keys, sizes, and SHA-256 digests. It must fetch only
the referenced objects, verify their digests, execute inside its own pinned
runtime, cap output, and return `{ "exit_code": number, "output": string }`.

The deployment provider receives `POST /v1/deployments` with the scoped
organisation/project/build IDs and environment, and returns an HTTP(S) `url`.
Status polling uses `GET /v1/deployments/{deployment_id}` and returns a
`status` of `queued`, `deploying`, `active`, `failed`, or `rolled_back`, with
an optional HTTP(S) `url`. Rollback uses
`POST /v1/deployments/{deployment_id}/rollback`. The provider must authenticate
every request, enforce tenant ownership, and make rollback idempotent.

## Current external inputs

The repository does not contain provider credentials, a production sandbox
image digest, a deployment provider, DNS records, TLS certificates, or a
secret-manager configuration. Until those are supplied, verification and
deployment workers intentionally record explicit configuration failures rather
than reporting successful execution.
