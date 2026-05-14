<#
.SYNOPSIS
Install the Sprites CLI on this Windows machine.

.DESCRIPTION
Downloads the official Windows CLI archive into the temp directory and expands
`sprite.exe` into `%USERPROFILE%\bin`. This script intentionally does not edit
PATH because this machine already commonly uses that bin directory for small
shims; callers can invoke the full path when needed.
#>

[CmdletBinding()]
param(
    [string]$Version = "v0.0.1-rc31",
    [string]$InstallDir = "$env:USERPROFILE\bin"
)

$ErrorActionPreference = "Stop"

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

$zipPath = Join-Path $env:TEMP "sprite-windows-amd64-$Version.zip"
$url = "https://sprites-binaries.t3.storage.dev/client/$Version/sprite-windows-amd64.zip"

Invoke-WebRequest -Uri $url -OutFile $zipPath
Expand-Archive -Path $zipPath -DestinationPath $InstallDir -Force

$sprite = Join-Path $InstallDir "sprite.exe"
& $sprite --help | Select-Object -First 12

Write-Host "Installed Sprites CLI at $sprite"
