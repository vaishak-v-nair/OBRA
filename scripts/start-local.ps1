<#
.SYNOPSIS
Starts the local OBRA prototype and keeps its API/web processes attached to this session.
.DESCRIPTION
Requires Windows and PowerShell 7+, Node.js 22+, installed API/web dependencies,
and a running Linux Docker daemon. Setup additionally needs pnpm and uv. Uses the orba-alpha Compose project
and persistent development database on 127.0.0.1:54329. Applies forward migrations
before starting the API. Never resets a database, writes env files, starts a worker,
or sends a model request. Ctrl+C stops only owned API/web processes; PostgreSQL stays up.
.PARAMETER Setup
Explicitly installs frontend and Python dependencies with frozen/locked lockfiles,
then starts the prototype. Ordinary starts never install or synchronize dependencies.
.PARAMETER OpenBrowser
Opens http://localhost:3000 after API readiness and the web page both respond.
.PARAMETER SmokeTest
Checks startup/readiness, then stops owned API/web processes and exits zero.
Sends only unauthenticated health/page GETs, with no model request or browser launch.
.PARAMETER ProviderEnvFile
Absolute path to an existing local runtime dotenv file. Only API/migration children
receive its path; the launcher never reads, copies or prints the file contents.
Local database/origin overrides retain precedence. No file is selected implicitly.
.PARAMETER StartupTimeoutSeconds
Maximum wait per startup command/service (default 120 seconds; setup gets 15 minutes).
.PARAMETER Help
Prints usage without checking prerequisites or starting anything. --help also works.
.EXAMPLE
pwsh -NoProfile -File scripts/start-local.ps1 -Setup -OpenBrowser
.EXAMPLE
pwsh -NoProfile -File scripts/start-local.ps1
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [switch]$Setup,
    [switch]$OpenBrowser,
    [switch]$SmokeTest,
    [string]$ProviderEnvFile,
    [ValidateRange(15, 600)][int]$StartupTimeoutSeconds = 120,
    [Alias('h')][switch]$Help,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$ExtraArguments = @()
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($Help -or $ExtraArguments -contains '--help') {
    Write-Output @'
OBRA local prototype (Windows, PowerShell 7+)
  .\Start-OBRA.cmd                    Start installed services; keep this window open
  .\Start-OBRA.cmd -Setup             Install locked dependencies, then start
  .\Start-OBRA.cmd -OpenBrowser       Start and open localhost:3000 when ready
  .\Start-OBRA.cmd -SmokeTest         Check real startup, then stop API/web and exit
  .\Start-OBRA.cmd -ProviderEnvFile E:\BrosKi\OBRA\.env -OpenBrowser
                                     Use an explicitly selected existing provider file
  .\Start-OBRA.cmd --help             Show this help without making changes

Options: -Setup, -OpenBrowser, -SmokeTest, -ProviderEnvFile <absolute file path>,
         -StartupTimeoutSeconds 15..600 (default 120)
Daily prerequisites: Node.js 22+, installed API/web dependencies, running Docker Desktop
with Linux containers. Setup also requires pnpm and uv. No global tooling is installed.

Uses the orba-alpha development PostgreSQL volume; applies forward migrations.
Never resets data, overwrites env files, runs tests, calls AI, or starts a worker.
Ctrl+C stops owned API/web processes. PostgreSQL and project data remain available.
See docs/LOCAL_PROTOTYPE.md for setup, scope, logs and troubleshooting.
'@
    exit 0
}
if ($ExtraArguments.Count) { throw 'Unknown option. Run Start-OBRA.cmd --help for supported options.' }
if ($SmokeTest -and $OpenBrowser) { throw 'Use -SmokeTest without -OpenBrowser; the smoke check does not launch a browser.' }
if ($PSVersionTable.PSVersion.Major -lt 7 -or -not $IsWindows) {
    throw 'Use PowerShell 7+ on Windows: pwsh -NoProfile -File scripts/start-local.ps1'
}

$repoRoot = [IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$apiRoot = Join-Path $repoRoot 'apps/api'
$webRoot = Join-Path $repoRoot 'apps/web'
$pythonPath = Join-Path $apiRoot '.venv/Scripts/python.exe'
$nextPath = Join-Path $webRoot 'node_modules/next/dist/bin/next'
$composePath = Join-Path $repoRoot 'infra/compose.yaml'
$pwshPath = Join-Path $PSHOME 'pwsh.exe'
$logRoot = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) ('OBRA/local/' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$owned = [Collections.Generic.List[Diagnostics.Process]]::new()
$job = $null
$api = $null
$web = $null
$exitCode = 1
$providerEnvPath = $null

# Each command gets its own explicit cwd and local-only configuration. The parent
# session and existing env files are unchanged. The protected DATABASE_URL_FILE
# source must not override the development database selected by this launcher.
$localEnvironment = @{
    DATABASE_URL = 'postgresql+psycopg://orba:orba_local@127.0.0.1:54329/orba'
    ORBA_DEPLOYMENT_MODE = 'local'
    WEB_ORIGIN = 'http://localhost:3000'
    COOKIE_SECURE = 'false'
    API_URL = 'http://127.0.0.1:8000'
    PYTHONIOENCODING = 'utf-8'
    PYTHONUTF8 = '1'
    PYTHONPATH = $apiRoot
}

function Get-Tool([string]$Name) {
    $command = Get-Command $Name -CommandType Application, ExternalScript -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command) { throw "Missing $Name. Install the prerequisite and open a new terminal; see docs/LOCAL_PROTOTYPE.md." }
    return $command.Source
}

function Start-Owned([string]$Executable, [string[]]$Arguments, [string]$Cwd, [string]$Label, [switch]$MemoryOnly) {
    $outPath = Join-Path $logRoot "$Label.stdout.log"
    $errPath = Join-Path $logRoot "$Label.stderr.log"
    # Windows script shims need PowerShell; quote literal paths and arguments,
    # never interpolate them as executable shell text.
    if ([IO.Path]::GetExtension($Executable) -in @('.ps1', '.cmd', '.bat')) {
        $literalExecutable = "'" + $Executable.Replace("'", "''") + "'"
        $literalArguments = @($Arguments | ForEach-Object { "'" + $_.Replace("'", "''") + "'" }) -join ','
        $script = "& $literalExecutable @($literalArguments); exit `$LASTEXITCODE"
        $Executable = $pwshPath
        $Arguments = @('-NoProfile', '-EncodedCommand', [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script)))
    }
    # Start-Process -Environment is available in PowerShell 7.4+. ProcessStartInfo
    # supports the same isolated child environment on all supported PS 7 releases.
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $Executable
    $info.WorkingDirectory = $Cwd
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    foreach ($argument in $Arguments) { $info.ArgumentList.Add($argument) }
    foreach ($name in $localEnvironment.Keys) { $info.Environment[$name] = $localEnvironment[$name] }
    foreach ($name in @('DATABASE_URL_FILE', 'ORBA_RUNTIME_ENV_FILE', 'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH')) {
        [void]$info.Environment.Remove($name)
    }
    if ($providerEnvPath -and $Label -in @('api', 'migrations')) {
        $info.Environment['ORBA_RUNTIME_ENV_FILE'] = $providerEnvPath
    }
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $info
    if (-not $process.Start()) { throw "$Label could not start." }
    $owned.Add($process)
    try { $job.Add($process.Handle) }
    catch {
        # Very short prerequisite commands may have already exited. A running
        # child that could not be assigned must be stopped before proceeding.
        if (-not $process.HasExited) { $process.Kill($true); throw }
    }
    # Drain both streams asynchronously into private local files. Do not echo
    # application diagnostics (which may contain private runtime context).
    if ($MemoryOnly) {
        # Context endpoint metadata may contain a remote URI with credentials.
        # Classify it in memory and never write it to runtime logs.
        $outStream = [IO.MemoryStream]::new()
        $errStream = [IO.MemoryStream]::new()
    } else {
        $outStream = [IO.File]::Open($outPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
        $errStream = [IO.File]::Open($errPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    }
    $outTask = $process.StandardOutput.BaseStream.CopyToAsync($outStream)
    $errTask = $process.StandardError.BaseStream.CopyToAsync($errStream)
    return [pscustomobject]@{ Process = $process; Out = $outPath; Err = $errPath; Streams = @($outStream, $errStream); Tasks = @($outTask, $errTask); Label = $Label }
}

function Invoke-Local([string]$Executable, [string[]]$Arguments, [string]$Cwd, [string]$Label, [int]$Timeout = $StartupTimeoutSeconds, [switch]$MemoryOnly) {
    $command = Start-Owned $Executable $Arguments $Cwd $Label -MemoryOnly:$MemoryOnly
    try {
        if (-not $command.Process.WaitForExit($Timeout * 1000)) {
            $command.Process.Kill($true)
            throw "$Label timed out after $Timeout seconds. Inspect private logs: $logRoot"
        }
        if (-not [Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]$command.Tasks, 5000)) { throw "$Label output did not close after process exit. Inspect private logs: $logRoot" }
        foreach ($stream in $command.Streams) { $stream.Dispose() }
        if ($command.Process.ExitCode -ne 0) { throw "$Label failed (exit $($command.Process.ExitCode)). Inspect private logs: $logRoot" }
        if ($MemoryOnly) { return [Text.Encoding]::UTF8.GetString($command.Streams[0].ToArray()).Trim() }
        return [IO.File]::ReadAllText($command.Out).Trim()
    } finally {
        foreach ($stream in $command.Streams) { $stream.Dispose() }
    }
}

function Get-LocalDockerEndpoint([string]$Docker) {
    # Docker context metadata inspection is local-only. Respect selection priority,
    # then pin an accepted local socket on every command that can contact a daemon.
    $context = [Environment]::GetEnvironmentVariable('DOCKER_CONTEXT', 'Process')
    $endpoint = [Environment]::GetEnvironmentVariable('DOCKER_HOST', 'Process')
    if ($context -or -not $endpoint) {
        if (-not $context) { $context = Invoke-Local $Docker @('context', 'show') $repoRoot 'docker-context' -MemoryOnly }
        if ($context -notmatch '^[A-Za-z0-9_.-]+$') { throw 'Docker context selection is invalid. Select a local Docker Desktop context and try again.' }
        $endpoint = Invoke-Local $Docker @('context', 'inspect', '--format', '{{.Endpoints.docker.Host}}', '--', $context) $repoRoot 'docker-context-inspect' -MemoryOnly
    }
    if ($endpoint -notmatch '^(?:npipe:////\./pipe/[A-Za-z0-9_.-]+|unix:///(?!/)[^?#%\r\n]+)$') {
        throw 'The selected Docker endpoint is not a local named pipe or Unix socket. Select a local Docker Desktop context; remote TCP/SSH daemons are refused before startup.'
    }
    return $endpoint
}

function Assert-PortFree([int]$Port) {
    # Binding locally detects collisions without trusting/killing another service.
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
    $listener.Server.ExclusiveAddressUse = $true
    try { $listener.Start() } catch { throw "Port $Port is in use. Close the other local service yourself, then start OBRA again." }
    finally { $listener.Stop() }
}

function Wait-Http([string]$Url, $Service, [string]$ExpectedStatus = '') {
    $deadline = [DateTime]::UtcNow.AddSeconds($StartupTimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        if ($Service.Process.HasExited) { throw "$($Service.Label) exited ($($Service.Process.ExitCode)) before readiness. Inspect private logs: $logRoot" }
        try {
            $response = Invoke-WebRequest -Uri $Url -TimeoutSec 3 -MaximumRedirection 0 -NoProxy
            if ($response.StatusCode -eq 200) {
                if (-not $ExpectedStatus) { return }
                if (($response.Content | ConvertFrom-Json).status -eq $ExpectedStatus) { return }
            }
        } catch { } # Only bounded, unauthenticated startup health GETs are polled.
        Start-Sleep -Milliseconds 500
    }
    throw "$($Service.Label) did not become ready within $StartupTimeoutSeconds seconds ($Url). Inspect private logs: $logRoot"
}

try {
    if ($PSBoundParameters.ContainsKey('ProviderEnvFile')) {
        if (-not $ProviderEnvFile -or -not [IO.Path]::IsPathFullyQualified($ProviderEnvFile)) {
            throw '-ProviderEnvFile requires an absolute path to an existing local dotenv file.'
        }
        try {
            $providerFile = Get-Item -LiteralPath $ProviderEnvFile -Force
            if ($providerFile.PSIsContainer -or $providerFile.PSProvider.Name -ne 'FileSystem') { throw 'Not a file.' }
            $providerEnvPath = [IO.Path]::GetFullPath((Resolve-Path -LiteralPath $ProviderEnvFile).ProviderPath)
        } catch { throw '-ProviderEnvFile must name an existing regular local file; its contents were not read.' }
    }
    foreach ($path in @($composePath, (Join-Path $repoRoot 'pnpm-lock.yaml'), (Join-Path $apiRoot 'uv.lock'))) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Run this script from a complete OBRA checkout; a required config/lockfile is missing.' }
    }
    $node = Get-Tool 'node'
    $docker = Get-Tool 'docker'
    Assert-PortFree 8000
    Assert-PortFree 3000
    [void][IO.Directory]::CreateDirectory($logRoot)
    # Windows Job Objects own descendants even if a child exits before cleanup.
    # Closing this launcher also closes its handle and terminates its process tree.
    if (-not ('ObraLocalJob' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
public sealed class ObraLocalJob : IDisposable {
    [StructLayout(LayoutKind.Sequential)] struct Basic { public long PerProcess, PerJob; public uint Flags; public UIntPtr Min, Max; public uint Active; public UIntPtr Affinity; public uint Priority, Scheduling; }
    [StructLayout(LayoutKind.Sequential)] struct Io { public ulong A, B, C, D, E, F; }
    [StructLayout(LayoutKind.Sequential)] struct Limits { public Basic Basic; public Io Io; public UIntPtr A, B, C, D; }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern IntPtr CreateJobObject(IntPtr attributes, string name);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool SetInformationJobObject(IntPtr job, int infoClass, ref Limits info, uint length);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    IntPtr handle;
    public ObraLocalJob() {
        handle = CreateJobObject(IntPtr.Zero, null);
        if (handle == IntPtr.Zero) throw new Win32Exception();
        var limits = new Limits(); limits.Basic.Flags = 0x2000;
        if (!SetInformationJobObject(handle, 9, ref limits, (uint)Marshal.SizeOf<Limits>())) { CloseHandle(handle); handle = IntPtr.Zero; throw new Win32Exception(); }
    }
    public void Add(IntPtr process) { if (!AssignProcessToJobObject(handle, process)) throw new Win32Exception(); }
    public void Dispose() { if (handle != IntPtr.Zero) { CloseHandle(handle); handle = IntPtr.Zero; } }
}
'@
    }
    $job = [ObraLocalJob]::new()
    $nodeVersion = Invoke-Local $node @('--version') $repoRoot 'node-version'
    if ($nodeVersion -notmatch '^v(\d+)\.' -or [int]$Matches[1] -lt 22) { throw 'Node.js 22+ is required.' }
    $dockerEndpoint = Get-LocalDockerEndpoint $docker
    $dockerArgs = @('--host', $dockerEndpoint)
    [void](Invoke-Local $docker ($dockerArgs + @('compose', 'version')) $repoRoot 'compose-version')
    $dockerOs = Invoke-Local $docker ($dockerArgs + @('info', '--format', '{{.OSType}}')) $repoRoot 'docker-info'
    if ($dockerOs -ne 'linux') { throw 'Docker must be running in Linux container mode. Start Docker Desktop and try again.' }
    if ($Setup) {
        $pnpm = Get-Tool 'pnpm'
        $uv = Get-Tool 'uv'
        $expectedPnpm = (Get-Content -LiteralPath (Join-Path $repoRoot 'package.json') -Raw | ConvertFrom-Json).packageManager -replace '^pnpm@', ''
        $pnpmVersion = Invoke-Local $pnpm @('--version') $repoRoot 'pnpm-version'
        if ($pnpmVersion -ne $expectedPnpm) { Write-Warning "package.json prefers pnpm $expectedPnpm; installed pnpm $pnpmVersion must accept the frozen lockfile. No global upgrade will be performed." }
        [void](Invoke-Local $uv @('--version') $repoRoot 'uv-version')
        Write-Output 'Installing locked dependencies (explicit -Setup)...'
        [void](Invoke-Local $pnpm @('install', '--frozen-lockfile') $repoRoot 'pnpm-install' 900)
        [void](Invoke-Local $uv @('sync', '--locked', '--directory', $apiRoot) $repoRoot 'uv-sync' 900)
    }
    if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf) -or -not (Test-Path -LiteralPath $nextPath -PathType Leaf)) {
        throw 'Dependencies are missing. Run .\Start-OBRA.cmd -Setup once; ordinary starts never install dependencies.'
    }
    $pythonVersion = Invoke-Local $pythonPath @('--version') $apiRoot 'python-version'
    if ($pythonVersion -notmatch '^Python (\d+)\.(\d+)' -or [int]$Matches[1] -lt 3 -or ([int]$Matches[1] -eq 3 -and [int]$Matches[2] -lt 12)) { throw 'The API virtual environment requires Python 3.12+; rebuild it explicitly with uv.' }
    Write-Output 'Starting persistent local PostgreSQL (orba-alpha); no data reset...'
    [void](Invoke-Local $docker ($dockerArgs + @('compose', '--env-file', (Join-Path $repoRoot '.env.example'), '-f', $composePath, '-p', 'orba-alpha', 'up', '-d', '--wait', '--wait-timeout', "$StartupTimeoutSeconds", 'postgres')) $repoRoot 'postgres-start')
    Write-Output 'Applying forward migrations to the local development database on port 54329...'
    if ($providerEnvPath) {
        Write-Output 'Using explicitly selected server-only runtime settings for API/migrations. No provider request is sent by startup.'
    } else {
        Write-Output 'Provider settings use this checkout configuration. To reuse an existing external dotenv file, restart with -ProviderEnvFile <absolute path>; no file is selected implicitly.'
    }
    [void](Invoke-Local $pythonPath @('-m', 'alembic', 'upgrade', 'head') $apiRoot 'migrations')
    $api = Start-Owned $pythonPath @('-m', 'uvicorn', 'orba.main:app', '--host', '127.0.0.1', '--port', '8000', '--no-proxy-headers', '--no-access-log') $apiRoot 'api'
    Wait-Http 'http://127.0.0.1:8000/health/ready' $api 'ready'
    $web = Start-Owned $node @($nextPath, 'dev', '--hostname', '127.0.0.1', '--port', '3000') $webRoot 'web'
    Wait-Http 'http://127.0.0.1:3000' $web
    Wait-Http 'http://127.0.0.1:8000/health/ready' $api 'ready'
    if ($web.Process.HasExited) { throw "web exited ($($web.Process.ExitCode)) before readiness was announced. Inspect private logs: $logRoot" }
    Write-Output "OBRA is ready: http://localhost:3000`nPrivate runtime logs: $logRoot"
    if ($SmokeTest) {
        Write-Output 'Startup smoke check passed. Stopping owned API/web processes; PostgreSQL and data remain. No browser, worker or model request was started.'
        $exitCode = 0
    } else {
        Write-Output 'Keep this window open. Ctrl+C stops API/web; PostgreSQL and data remain. No worker was started.'
        if ($OpenBrowser) { Start-Process 'http://localhost:3000' }
        while ($true) {
            foreach ($service in @($api, $web)) {
                if ($service.Process.HasExited) { throw "$($service.Label) exited ($($service.Process.ExitCode)); stopping the other owned service. Inspect private logs: $logRoot" }
            }
            Start-Sleep -Seconds 1
        }
    }
} catch {
    # Fixed operational errors only; command output remains in private local logs.
    Write-Error $_.Exception.Message -ErrorAction Continue
} finally {
    if ($job) { $job.Dispose() }
    $cleanupUnconfirmed = $false
    foreach ($process in $owned) {
        try { if (-not $process.HasExited) { $process.Kill($true) } } catch { }
        try { if (-not $process.WaitForExit(3000)) { $cleanupUnconfirmed = $true } } catch { $cleanupUnconfirmed = $true }
    }
    foreach ($service in @($api, $web)) {
        if ($service) {
            try { [void][Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]$service.Tasks, 3000) } catch { }
            foreach ($stream in $service.Streams) { $stream.Dispose() }
        }
    }
    if ($cleanupUnconfirmed) {
        Write-Warning 'Owned process teardown could not be confirmed within its deadline. Inspect local processes before starting another launcher.'
        $exitCode = 1
    }
}
exit $exitCode
