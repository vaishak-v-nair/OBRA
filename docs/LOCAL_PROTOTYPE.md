# Run the local prototype

Use this isolated checkout, `OBRA-private-alpha-214d0293`. Daily startup needs **PowerShell 7+**, **Node.js 22+**, installed API/web dependencies, and **Docker Desktop with Linux containers**. First-time setup additionally needs **pnpm** and **uv**. Start Docker Desktop before launching. The launcher checks prerequisites and never installs global tools.

From the checkout root, first use:

```powershell
.\Start-OBRA.cmd -Setup -OpenBrowser
```

`-Setup` explicitly installs frontend dependencies with `pnpm install --frozen-lockfile` and API dependencies with `uv sync --locked`. It can take several minutes. The package.json pin **pnpm 12.14.0** is preferred; a frozen install also completed with the installed **pnpm 11.25.0** during local preparation. Another version must accept the unchanged frozen lockfile or setup fails. Ordinary startup uses the installed Node/Python dependencies directly and does not need pnpm or uv. Browser test binaries are unnecessary for ordinary use. Later, double-click **Start-OBRA.cmd**, or run:

```powershell
.\Start-OBRA.cmd -OpenBrowser
.\Start-OBRA.cmd --help
# Bounded real startup check, then owned API/web cleanup (no browser):
.\Start-OBRA.cmd -SmokeTest
# Equivalent direct invocation:
pwsh -NoProfile -File scripts/start-local.ps1 -OpenBrowser
```

To use the already configured provider settings in the original checkout, select that file explicitly each time:

```powershell
.\Start-OBRA.cmd -ProviderEnvFile "E:\BrosKi\OBRA\.env" -OpenBrowser
# Same server configuration, bounded startup check without a browser/model request:
.\Start-OBRA.cmd -ProviderEnvFile "E:\BrosKi\OBRA\.env" -SmokeTest
```

`-ProviderEnvFile` requires an absolute path to an existing regular file. The launcher validates only the path and passes it as `ORBA_RUNTIME_ENV_FILE` to the API and migration children; it never reads, copies or prints the file contents. The application's local Settings loader then uses that file instead of implicit checkout dotenv files. Explicit child environment values still take precedence, including the fixed local development database and browser origin. The selection never reaches the web process, package installation or Docker. Private-alpha deployment rejects this external dotenv selection. Selecting a file establishes neither provider readiness nor successful model execution.

Keep the launcher window open. Wait for **OBRA is ready**, then use **http://localhost:3000**. Create an account/workspace or sign in, create a project, and open it. Use `localhost` consistently because authentication and CSRF checks bind the browser origin. Ctrl+C stops the launcher's API and web process trees. The persistent database stays running so project data survives another start.

The launcher starts only the `postgres` service in Compose project **orba-alpha**, applies forward Alembic migrations, starts the API on **127.0.0.1:8000**, and starts the web app on **127.0.0.1:3000**. It checks actual API database/schema readiness and a successful web response before announcing readiness. It refuses occupied API/web ports and never kills their owners. A database port collision fails Docker startup before migrations. The selected Docker context/host must resolve to a local named pipe or Unix socket; TCP/SSH endpoints are refused. The accepted endpoint is pinned for daemon commands so an inherited remote context cannot start services elsewhere. Owned API/web process termination is bounded and confirmed before a smoke-check success exit.

Its children use the fixed local development database **127.0.0.1:54329/orba** and the **orba-alpha** named volume, creating the volume if absent. Existing project data is available only if it was already stored in that volume; the launcher does not copy data from another checkout or database. Children override inherited database/deployment/origin/proxy settings only in their own process environment. The launcher does not read, copy or overwrite an existing `.env`; the application still loads its normal local runtime configuration, including configured server-only model settings. `DATABASE_URL_FILE` is removed from child environments to prevent migrations targeting an external configured database. This convenience launcher intentionally does not select an arbitrary deployment database. It neither resets nor recreates existing project data. Do not delete Docker volumes to troubleshoot startup; back up valuable data before applying new migrations.

No AI credential is needed to open the application or manage projects. If planning generation reports missing provider configuration, use an explicitly selected existing runtime file as shown above, or configure this checkout's ignored server dotenv locally; never paste credentials into the UI or commit them. Planning generation requires explicit provider/model configuration and applicable paid-call authorization. Starting the app sends no model request and starts no scheduler or implementation worker. Delivery approval, a running UI, and historical test receipts do not establish successful AI generation, task execution, QA, or private-alpha readiness. See [the delivery guide](PRIVATE_ALPHA.md) for the separately authorized worker flow and its current limits.

Startup errors identify the failed step, exit code or timeout. Private stdout/stderr logs are stored under **%LOCALAPPDATA%\OBRA\local\&lt;unique-start&gt;**; the exact directory is printed. Logs may contain private runtime context: inspect them locally rather than posting raw logs. Failed migrations stop startup; do not repeatedly retry or reset the database to hide the failure. Missing dependencies require explicit `-Setup`; routine starts never synchronize them. An unavailable Docker daemon requires starting Docker Desktop. Close an earlier launcher yourself if ports 8000/3000 are busy. `-StartupTimeoutSeconds 240` allows a slower machine more startup time, without a model request or application POST retry.

This launcher is for local development. It does not configure external hosting, TLS, backups, invitations, model access or an execution host. On 2026-12-05 the final smoke command passed actual PostgreSQL/migration/API/web startup and bounded owned shutdown (native 0). The new onboarding Chromium flow also passed against the production build. See [PROTOTYPE_STATUS.md](PROTOTYPE_STATUS.md) for results, preserved failures and remaining limits.
