# Synthetic property/process fixtures only. No listeners or OS process queries.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/listener-observation.ps1"
$cases = @()
function Check-Owner($Name, $Record, $ExpectedState, $ExpectedPid, $ExpectedCategory, [scriptblock]$Lookup = {
    param($ObservedPid)
    [pscustomobject]@{ProcessId=$ObservedPid;CreationDate=[DateTime]::UtcNow}
}) {
    $row = Resolve-ListenerOwner -Connection $Record -LookupProcess $Lookup
    if ($row.attribution_state -ne $ExpectedState -or $row.pid -ne $ExpectedPid -or $row.error_category -ne $ExpectedCategory) {
        throw "Listener fixture failed: $Name"
    }
    if ($row.pid -eq 0 -or ($row.attribution_state -ne 'confirmed' -and $row.independent_process_confirmed)) { throw 'Fabricated listener ownership.' }
    $script:cases += $Name
    return $row
}
$missing = Check-Owner missing ([pscustomobject]@{}) unavailable $null property_missing
if ($missing.property_present -or -not $missing.value_is_null) { throw 'Missing property metadata lost.' }
$nullRow = Check-Owner null ([pscustomobject]@{OwningProcess=$null}) unavailable $null owner_null
if (-not $nullRow.property_present -or -not $nullRow.value_is_null) { throw 'Null property metadata lost.' }
$zero = Check-Owner zero ([pscustomobject]@{OwningProcess=0}) unresolved $null owner_zero
if ($zero.observed_pid -ne 0) { throw 'Genuine zero observation lost.' }
$null = Check-Owner string ([pscustomobject]@{OwningProcess='synthetic-sensitive-value'}) invalid $null owner_invalid_type
$null = Check-Owner boolean ([pscustomobject]@{OwningProcess=$true}) invalid $null owner_invalid_type
$null = Check-Owner fractional ([pscustomobject]@{OwningProcess=12.5}) invalid $null owner_invalid_type
$null = Check-Owner negative ([pscustomobject]@{OwningProcess=-1}) invalid $null owner_out_of_range
$null = Check-Owner positive ([pscustomobject]@{OwningProcess=12345}) confirmed 12345 $null
$null = Check-Owner disappeared ([pscustomobject]@{OwningProcess=12345}) unresolved $null process_not_found {param($ObservedPid) $null}
$null = Check-Owner mismatch ([pscustomobject]@{OwningProcess=12345}) invalid $null process_identity_mismatch {param($ObservedPid) [pscustomobject]@{ProcessId=12346;CreationDate=$null}}
$null = Check-Owner lookup_error ([pscustomobject]@{OwningProcess=12345}) unresolved $null process_lookup_failed {throw 'Cookie: synthetic-exception-only'}
$unsupported = Get-ListenerObservation -Ports 12345 -QueryListeners {throw [System.NotSupportedException]::new('synthetic-only')}
if ($unsupported.state -ne 'unsupported' -or $unsupported.listeners.Count -ne 0) { throw 'Unsupported observation fabricated data.' }
$cases += 'unsupported'
$failed = Get-ListenerObservation -Ports 12345 -QueryListeners {throw 'Authorization: synthetic-exception-only'}
if ($failed.state -ne 'unavailable' -or $failed.error_category -ne 'listener_query_failed') { throw 'Query failure classification lost.' }
$cases += 'query_error'
[pscustomobject]@{test_class='synthetic_listener_schema';passed=$cases.Count;failed=0;cases=$cases;network_listeners_started=0} | ConvertTo-Json -Compress
