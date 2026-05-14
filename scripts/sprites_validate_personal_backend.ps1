<#
.SYNOPSIS
Validate the Sprites personal backend from this Windows machine.
#>

[CmdletBinding()]
param(
    [string]$BackendUrl = "https://agentic-memory-personal-binjk.sprites.app",
    [Parameter(Mandatory = $true)]
    [string]$ApiKey
)

$ErrorActionPreference = "Stop"

function Invoke-Json {
    param(
        [string]$Path,
        [switch]$Auth
    )
    $headers = @{}
    if ($Auth) {
        $headers["Authorization"] = "Bearer $ApiKey"
    }
    $uri = "$BackendUrl$Path"
    Write-Host "GET $uri"
    Invoke-RestMethod -Uri $uri -Headers $headers -Method Get
}

Invoke-Json "/health" | ConvertTo-Json -Depth 12
Invoke-Json "/health/onboarding" | ConvertTo-Json -Depth 12
Invoke-Json "/openclaw/health/detailed" -Auth | ConvertTo-Json -Depth 12

Write-Host "Sprites personal backend validation completed."
