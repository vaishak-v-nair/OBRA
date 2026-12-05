# Private-alpha deployment preparation

2026-11-11. Portable configuration and local acceptance are in preparation. This is not an external deployment or a production security certification. Stage05C remains **PARTIAL**, overall Stage05 **IN PROGRESS**. The [failed genuine Gemini demonstration](REAL_DELIVERY_DEMO.md) and its exhausted one-request budget are unchanged. Controlled code is not AI-generated software.

## Architecture and trust boundaries

```mermaid
flowchart LR
    U[Invited user on private network] -->|HTTPS| E[Caddy :8443]
    E --> W[Next.js production server]
    W --> A[FastAPI, no proxy-header trust]
    A --> P[(PostgreSQL persistent volume)]
    S[Durable scheduler] --> P
    X[Separate trusted worker host] -->|Encrypted private DB tunnel| P
    X --> D[Local Docker daemon]
    D --> C[Nonroot, offline, resource-limited task container]
    X --> Q[Independent approved-case QA]
    Q --> P
    A --> Z[Authenticated source ZIP from PostgreSQL]
```

`infra/private-alpha/compose.yaml` is the **application host** configuration. It contains no execution worker, Docker socket, privileged container or generated-code execution endpoint. Only private HTTPS is exposed to users; the database operator/tunnel endpoint binds loopback. API and web have no published ports. The database data network and API/web backend network are internal. A separate database operator bridge permits the explicit loopback tunnel binding. API has a separate egress network for separately authorized planning-provider use; production egress restrictions belong on the chosen host.

Images are pinned by digest. API/web/edge run nonroot with a read-only root, dropped capabilities, no privilege escalation, bounded memory/CPU/PIDs and a small temporary filesystem. Next.js uses standalone production output; Uvicorn uses `--no-proxy-headers --no-access-log`. The proxy preserves Origin/cookies/CSRF, chooses a fixed API upstream, and does not forward caller-supplied forwarding headers as authentication authority. Caddy overwrites security headers after the upstream response, avoiding duplicate `nosniff`/referrer values. No HTTP request retries were added.

The API is an authenticated control plane. Workers are trusted software processes, separate from untrusted generated code. Native worker controllers currently need direct private PostgreSQL access. Their database credentials are privileged service credentials, not tenant credentials. Tenant isolation and project-scoped worker authorization are enforced by the application; this is not PostgreSQL tenant RLS. Do not distribute service/database credentials to alpha users.

## Reproducible first startup

These are preparation instructions, **not authorization to deploy externally**. Choose a maintained Linux application host and a separate execution host/VM, private DNS/network access, certificate issuer, firewall and backup destination first. Obtain deployment approval. Do not expose the default development Compose database or its sample credentials.

1. Copy `infra/private-alpha/deployment.env.example` to a protected operator directory **outside the checkout**. Set the exact HTTPS origin, certificate-matching host, private bind address and ports. Default ingress/database bindings are loopback; use an authenticated encrypted tunnel or an approved private ingress. Do not substitute public `0.0.0.0` exposure for the private-access decision.
2. Prepare owner-readable secret files in `ORBA_SECRETS_DIR`. Files are mounted only into services granted access by Compose. Protect the source directory and host backups; Compose file mounts are not an encrypted secret store. No real credential belongs in Git, shell arguments, logs, ZIPs or prompts.
3. Required files: `db-owner-password`; `orba_migrator-password`, `orba_app-password`, `orba_scheduler-password`, `orba_worker-password`, `orba_backup-password`; `owner-database-url`, `migrator-database-url`, `api-database-url`, `worker-database-url` for the operator/worker tunnel; `api-container-database-url` and `scheduler-container-database-url` for host `postgres:5432`; `planning-model-key`, `implementation-model-key`; `tls-cert.pem`, `tls-key.pem`. Use unique cryptographically random database passwords of at least 24 characters and proper URL escaping. All DSNs use `postgresql+psycopg`. On-host/tunnel DSNs use the configured loopback port/database; container DSNs use the private service name/database. Use a verified TLS database connection for any direct non-loopback connection; a private authenticated encrypted tunnel is the supported cross-host example.
4. With models blank, the two model-key files may contain an explicit noncredential `disabled` marker. No provider is then ready. Real provider keys and spending need a separate operator decision. In particular, no new request is currently authorized. The local acceptance used an explicit synthetic key with a controlled dependency; that is not a deployable model credential or provider-readiness proof.
5. Start only the new database, provision roles, migrate as the separate schema owner, then grant/verify runtime permissions. A new volume initializes the database once. Never reset an existing volume to rerun bootstrap. Role bootstrap refuses existing names rather than rotating them implicitly.

```powershell
# Run from repository root; substitute protected absolute paths.
docker compose --env-file <PRIVATE_CONFIG> -f infra/private-alpha/compose.yaml build
docker compose --env-file <PRIVATE_CONFIG> -f infra/private-alpha/compose.yaml up -d --wait postgres
uv run --directory apps/api python -m scripts.alpha_database roles --database-url-file <OWNER_DSN_FILE> --secrets-directory <PRIVATE_SECRETS>
$env:ORBA_DEPLOYMENT_MODE = 'private_alpha'
$env:WEB_ORIGIN = '<EXACT_HTTPS_ORIGIN>'
$env:COOKIE_SECURE = 'true'
$env:REGISTRATION_ENABLED = 'false'
$env:DATABASE_URL_FILE = '<MIGRATOR_DSN_FILE>'
uv run --directory apps/api python -m alembic upgrade head
uv run --directory apps/api python -m scripts.alpha_database grants --database-url-file <OWNER_DSN_FILE>
uv run --directory apps/api python -m scripts.alpha_database verify --database-url-file <OWNER_DSN_FILE>
docker compose --env-file <PRIVATE_CONFIG> -f infra/private-alpha/compose.yaml up -d --wait api scheduler web edge
```

Clear any inherited plain `DATABASE_URL`/provider-key aliases before using their `_FILE` equivalents. Ambiguous plain/file configuration is rejected. Private-alpha mode ignores checkout dotenv files, requires HTTPS, Secure cookies, closed registration and explicit non-development database credentials. Keep the migrator/owner DSNs out of API/scheduler/worker processes. Reapply grants and verify them after each additive migration. No new migration or destructive schema operation was needed for this work.

`orba_migrator` owns schema objects; runtime roles cannot create, own, alter or truncate them. `orba_app` has application DML; database triggers continue to reject historical/source mutation. Scheduler/worker have operational writes and only identity-column UPDATE privileges needed for PostgreSQL row locks on authority rows, not password/role/document updates. The backup role has table and sequence SELECT only. Direct access to these shared service roles remains trusted infrastructure access.

The scheduler runs bounded 1,000-tick processes with five-second waits and signal handling. Compose restarts a completed process unless explicitly stopped. PostgreSQL is authoritative; the browser is not required. Use `docker compose ... stop --timeout 30` for graceful shutdown; retain volumes. Do not use `down -v`.

## Execution host and model budget

Install the locked API Python environment and a maintained local Linux Docker daemon **on the separate execution host**. Pull the digest in `delivery_contract.py` and run `python -m scripts.implementation_worker check`. Do not install a public Docker TCP endpoint or mount a Docker socket into the web/API/task containers. Protect daemon membership as root-equivalent access. Restrict the execution controller's database tunnel to the application host and required role. Inject the model/worker credentials into the trusted controller only.

Provision workers with `scripts.worker_admin provision`, exact workspace/project, capability and capacity one, writing a new restricted private credential file outside the checkout. `scripts.worker_admin disable` revokes ownership/credentials and records uncertain acknowledged outcomes. Rotation is explicit and invalidates old credentials/leases; it is not an execution retry. Real-account/model/database rotation requires operator planning and authorization, replacement secret files, coordinated restart and validation. Do not rotate existing real credentials merely for acceptance.

`scripts.implementation_worker run-once --spec <EXACT_APPROVED_SPEC> --credential-file <PRIVATE_WORKER_FILE> --allow-paid` spends a durable one-shot allowance. **Do not run it under this authorization.** The earlier Gemini HTTP504 consumed its allowance. A new genuine demonstration needs new explicit paid authorization, fresh exact approval/consent and a new spec, not a retry of that request. No source fallback, repair model or paid QA is implemented.

Generated code is restricted to a dependency-free Python CLI. It runs as UID/GID65532, with no network, host mounts, Docker socket, credentials or generated shell commands; read-only root, dropped capabilities, no-new-privileges, 128MiB memory, half CPU, 32PIDs, bounded files/input/output/time and small tmpfs workspaces. Trusted host-side QA compares actual process exits/output against independently approved cases in fresh containers. Selected-case acceptance is not whole-task completion. Database fencing/leases do not guarantee exactly-once external side effects. Expired acknowledged ownership stays uncertain and requires authorized reconciliation.

## Accounts, artifacts and operator support

Public registration is disabled in deployment mode; `/signup` explains operator-provisioned access and preserves invitation navigation. The backend rejects registration independently of the UI. The operator verifies invitee identity out of band, provisions an account with `scripts.account_admin create --email ... --name ... --password-file <PRIVATE_INITIAL_PASSWORD> --apply`, and shares the unique initial password through an approved private channel. The user signs in, creates a workspace or accepts the existing email-bound invitation. Never share a password in the invitation URL or ordinary logs.

There is no email verification, self-service password reset, MFA or temporary-password first-login rotation. For this limited cohort, document identity verification/support and secure initial-password handling. `scripts.account_admin recover --user-id <EXACT_UUID> --email ... --name ... --password-file <PRIVATE_NEW_PASSWORD> --apply` is an explicit operator recovery action: exact identity match, shared NewPassword policy, Argon2id and session revocation. It does not silently replace accounts. Do not use it against real accounts without authorization.

Login and recovery serialize using the existing session-then-user row-lock order. Recovery revokes sessions after acquiring the user lock, including sessions committed by an earlier login while it waited. A login waiting behind password recovery must re-read the protected user row and cannot publish a session using the old password. This boundary has a real PostgreSQL concurrency regression; it is not established by a sequential password-reset check alone.

Artifacts remain authenticated, membership-scoped PostgreSQL bytes, capped at 128KiB, checked by SHA-256 and returned as untrusted source attachments with no-store/nosniff. Downloads expire after `ORBA_ARTIFACT_DOWNLOAD_DAYS` (default30, range1–365) using database time. The history view shows download availability and expiry; expired access returns410. Historical bytes/audit history are not deleted or rewritten. **Download expiry is not data deletion**: database/backup retention, storage monitoring and any authorized erasure policy must be agreed before inviting users. Provider failure/unknown outcome has no accepted source/QA/ZIP; it remains visible and requires explicit status recovery. No automatic GET/POST retry was added.

## Backup and isolated restore

The operator command uses the existing PostgreSQL container's native `pg_dump -Fc --no-owner --no-acl`. Docker administrative access is already privileged and remains outside public services. Backup outputs are exclusively created in a protected path outside the repository. They contain account/session hashes and project/artifact data: encrypt before off-host storage, restrict access, define retention/RPO/RTO and test restore on the chosen host. Public receipts retain only counts/checksums, never dump contents.

```powershell
uv run --directory apps/api python -m scripts.database_archive backup --container <COMPOSE_POSTGRES_CONTAINER> --database <SOURCE_DATABASE> --archive <NEW_PRIVATE_DUMP>
# DBA creates a NEW empty isolated database, owned by orba_migrator.
# Never target an existing user database. Command requires *_restore_<8-16 character nonce>.
uv run --directory apps/api python -m scripts.database_archive restore --container <COMPOSE_POSTGRES_CONTAINER> --database <NEW_RESTORE_DATABASE> --archive <PRIVATE_DUMP>
```

Restore uses `--exit-on-error --single-transaction --no-owner --no-acl`, refuses a nonempty destination, and never uses clean/drop/trigger-disabling options. It does not create or overwrite a database. Reapply private CONNECT/schema/runtime grants to the new destination. Compare complete table row sets and artifact/source/event hashes independently, then perform a separately planned failover/application smoke. A local same-container restore does not prove off-host disaster recovery, encrypted remote retention or the required recovery time.

## Local acceptance and next release decision

The reproducible browser entry is `playwright test --config playwright.alpha.config.ts`, against operator-started production containers. It requires an explicit loopback HTTPS origin, test-private directory, controlled test Python helper and pinned local certificate SPKI. Node clients trust only the supplied local CA; no host trust store is changed. No blanket `ignoreHTTPSErrors` or disabled Node/Python TLS verification is used. Chromium's local certificate exception is restricted to the exact public-key pin; normal host/browser certificate trust remains a host-acceptance requirement. `tests.alpha_local_support` refuses anything except the explicit new loopback `orba_alpha_acceptance_*` database. Human-authored fixture plans and controlled uppercase code are labeled; production provider constructors are never invoked by that helper. Test-only source/helper modules are excluded from production images.

The local run's exact configuration, commands, source, safe failure records, SQL/QA/ZIP and backup/restore evidence are retained in the deployment receipt. Focused checks do not substitute for full release regression or host acceptance. See [actual results and remaining blockers](PRIVATE_ALPHA_DEPLOYMENT_RESULTS.md). Do not stage/commit/push or invite external users based only on these instructions.

Primary operational references: [Compose secret files](https://docs.docker.com/compose/how-tos/use-secrets/), [PostgreSQL restore semantics](https://www.postgresql.org/docs/current/app-pgrestore.html), [Caddy HTTPS and local trust](https://caddyserver.com/docs/automatic-https). These explain the mechanisms; they are not evidence that a chosen deployment host passed acceptance.
