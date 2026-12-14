# Production Readiness Checklist

This checklist is intentionally provider-neutral. Do not put credentials,
private keys, certificates, or provider-specific secrets in this repository.

## Required external inputs

- [ ] A unique production `JWT_SECRET` with at least 32 random characters.
- [ ] An HTTPS `WEB_ORIGIN` and DNS record for the web application.
- [ ] HTTPS PostgreSQL, Redis, and S3-compatible object-storage endpoints.
- [ ] A least-privilege object-storage user and the `skill-packages` bucket.
- [ ] `OPENAI_API_KEY`, model selection, timeout, and retry budget, or an
      equivalent registered model provider.
- [ ] A dedicated sandbox executor URL and token. The executor must run a
      digest-pinned image with network disabled, resource limits, artifact
      digest verification, and bounded output.
- [ ] A deployment-provider URL, token, provider key, status/rollback
      contract, and preview environment.
- [ ] A secret manager, encrypted backup location, monitoring destination,
      alert routes, TLS certificates, and a tested restore procedure.

## Configuration gates

- [ ] `APP_ENV=production`.
- [ ] `COOKIE_SECURE=true` and a deliberate `COOKIE_SAMESITE` value.
- [ ] `AUTH_RATE_LIMIT_ENABLED=true` with reviewed limits.
- [ ] Provider endpoints use HTTPS.
- [ ] Production database access uses the restricted runtime role; migration
      credentials are not supplied to API or worker containers.
- [ ] MinIO/S3 credentials are not the storage root credentials.
- [ ] Secrets are injected by the secret manager and are absent from logs,
      images, Git, and generated project artifacts.

## Release sequence

1. Build images from the reviewed commit and scan them for vulnerabilities.
2. Run `alembic upgrade head` using the migration identity.
3. Run the PostgreSQL-backed test suite, frontend audit, type-check, and
   production frontend build.
4. Start the stack and verify `/health`, `/ready`, worker liveness, and
   object-storage connectivity.
5. Create a preview deployment and run sandbox verification against its
   immutable artifact manifest.
6. Review audit events and verification output before production approval.
7. Deploy production only after the approval gate succeeds.
8. Exercise rollback in the provider and confirm the resulting deployment
   state and audit event.

## Recovery requirements

- [ ] Take and checksum an encrypted PostgreSQL backup before migrations.
- [ ] Confirm Redis persistence/retention is appropriate for queued work.
- [ ] Confirm object-storage versioning or an equivalent artifact recovery
      policy.
- [ ] Test a restore into an isolated environment and record the result.
- [ ] Keep the incident and rollback runbooks available to operators.

The repository can validate local provider-neutral behavior without these
inputs. Until they are supplied and exercised, sandbox verification and
deployment must remain visibly unconfigured rather than claiming success.
