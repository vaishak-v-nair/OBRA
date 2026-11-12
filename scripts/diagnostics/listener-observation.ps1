# Diagnostic helpers only. Dot-sourcing starts no listener and queries no services.
Set-StrictMode -Version Latest

function Resolve-ListenerOwner {
    param([Parameter(Mandatory)]$Connection, [scriptblock]$LookupProcess = {
        param($ObservedPid)
        Get-CimInstance Win32_Process -Filter "ProcessId=$ObservedPid" -ErrorAction Stop
    })
    $property = $Connection.PSObject.Properties['OwningProcess']
    $value = if ($null -ne $property) { $property.Value } else { $null }
    $row = [ordered]@{
        property_present = $null -ne $property; value_is_null = $null -eq $value
        value_kind = 'missing'; observed_pid = $null; pid = $null
        attribution_state = 'unavailable'; error_category = 'property_missing'
        observation_method = 'Get-NetTCPConnection+Win32_Process'
        independent_process_confirmed = $false; process_created_at = $null
    }
    if ($null -eq $property) { return [pscustomobject]$row }
    if ($null -eq $value) { $row.value_kind = 'null'; $row.error_category = 'owner_null'; return [pscustomobject]$row }
    if ($value -isnot [int] -and $value -isnot [uint32] -and $value -isnot [long] -and $value -isnot [uint64]) {
        $row.value_kind = 'non_numeric'; $row.attribution_state = 'invalid'; $row.error_category = 'owner_invalid_type'; return [pscustomobject]$row
    }
    $row.value_kind = 'numeric'
    if ($value -lt 0 -or $value -gt [uint32]::MaxValue) {
        $row.attribution_state = 'invalid'; $row.error_category = 'owner_out_of_range'; return [pscustomobject]$row
    }
    $row.observed_pid = [long]$value
    if ($value -eq 0) { $row.attribution_state = 'unresolved'; $row.error_category = 'owner_zero'; return [pscustomobject]$row }
    try { $process = & $LookupProcess $value }
    catch { $row.attribution_state = 'unresolved'; $row.error_category = 'process_lookup_failed'; return [pscustomobject]$row }
    if ($null -eq $process) { $row.attribution_state = 'unresolved'; $row.error_category = 'process_not_found'; return [pscustomobject]$row }
    if ($process.ProcessId -ne $value) { $row.attribution_state = 'invalid'; $row.error_category = 'process_identity_mismatch'; return [pscustomobject]$row }
    $row.pid = [long]$value; $row.attribution_state = 'confirmed'; $row.error_category = $null
    $row.independent_process_confirmed = $true
    if ($process.CreationDate) { $row.process_created_at = $process.CreationDate.ToUniversalTime().ToString('o') }
    [pscustomobject]$row
}

function Get-ListenerObservation {
    param([Parameter(Mandatory)][ValidateRange(1,65535)][int[]]$Ports, [scriptblock]$QueryListeners = {
        if (-not (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue)) {
            throw [System.NotSupportedException]::new('Listener method unavailable.')
        }
        Get-NetTCPConnection -State Listen -ErrorAction Stop
    })
    $rows = @(); $state = 'observed'; $errorCategory = $null
    try {
            # Query only the explicitly selected loopback test ports.
            $connections = @(& $QueryListeners | Where-Object {
                $_.LocalPort -in $Ports -and $_.LocalAddress -in @('127.0.0.1','::1','0.0.0.0','::')
            })
            foreach ($connection in $connections) {
                $rows += [pscustomobject]@{port=[int]$connection.LocalPort; owner=(Resolve-ListenerOwner $connection)}
            }
    } catch [System.NotSupportedException] { $state = 'unsupported'; $errorCategory = 'method_unavailable' }
      catch { $state = 'unavailable'; $errorCategory = 'listener_query_failed' }
    [pscustomobject]@{schema_version=1;at=[DateTime]::UtcNow.ToString('o');observation_method='Get-NetTCPConnection+Win32_Process';state=$state;error_category=$errorCategory;listeners=@($rows)}
}
