#requires -Version 5.1
<#
.SYNOPSIS
    Locate a Python interpreter that has esptool available.
.DESCRIPTION
    Order: -Python argument, $env:AI_PASSPORT_PYTHON, the PlatformIO venv used
    for this port (p\penv\Scripts\python.exe, searched upwards from this
    folder), then whatever "python" resolves to on PATH.
#>
[CmdletBinding()]
param([string]$Python)

function Test-Python($exe) {
    if (-not $exe -or -not (Test-Path $exe)) { return $false }
    & $exe -m esptool version *> $null
    return $LASTEXITCODE -eq 0
}

if ($Python) {
    if (-not (Test-Python $Python)) { throw "$Python has no esptool module" }
    return $Python
}

if ($env:AI_PASSPORT_PYTHON -and (Test-Python $env:AI_PASSPORT_PYTHON)) {
    return $env:AI_PASSPORT_PYTHON
}

$dir = $PSScriptRoot
for ($i = 0; $i -lt 5 -and $dir; $i++) {
    $candidate = Join-Path $dir 'p\penv\Scripts\python.exe'
    if (Test-Python $candidate) { return $candidate }
    $dir = Split-Path -Parent $dir
}

$onPath = (Get-Command python -ErrorAction SilentlyContinue).Source
if (Test-Python $onPath) { return $onPath }

throw 'no Python with esptool found - pass -Python <path> or set AI_PASSPORT_PYTHON'
