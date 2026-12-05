param([Parameter(Mandatory)][ValidateRange(1,65535)][int[]]$Ports)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/listener-observation.ps1"
Get-ListenerObservation -Ports $Ports | ConvertTo-Json -Depth 6 -Compress
