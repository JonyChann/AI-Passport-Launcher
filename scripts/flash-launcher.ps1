#requires -Version 5.1
<#
.SYNOPSIS
    Flash the ported M5 Launcher 3.1.0 for the AI Passport.
.DESCRIPTION
    Writes bootloader @0x0, partition table @0x8000 and the launcher @0x10000,
    verifying each image's MD5 before touching the device.
.PARAMETER Port
    Serial port of the device, e.g. COM8. On the ESP32-C3 native USB port the
    device has to be awake (press a button) or the port disappears.
.PARAMETER Force
    Flash even if an MD5 does not match the recorded value.
#>
[CmdletBinding()]
param(
    [string]$Port = 'COM8',
    [int]$Baud = 460800,
    [string]$Python,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$fw = Join-Path $root 'firmware\launcher'

$images = @(
    @{ Addr = '0x0';     File = 'bootloader-3.1.0.bin'; Md5 = 'D4635C221A4CF62DC2A012264091AC46' },
    @{ Addr = '0x8000';  File = 'partitions-3.1.0.bin'; Md5 = '1FCD6D33DD7ADA904CE9FC084C02CDB9' },
    @{ Addr = '0x10000'; File = 'launcher-3.1.0.bin';   Md5 = 'FF5D03F8526124A2C8E0C0D09EC8D96F' }
)

foreach ($img in $images) {
    $path = Join-Path $fw $img.File
    if (-not (Test-Path $path)) { throw "missing firmware file: $path" }
    $md5 = (Get-FileHash -Algorithm MD5 -LiteralPath $path).Hash
    if ($md5 -ne $img.Md5) {
        $msg = "MD5 mismatch for $($img.File): $md5 (expected $($img.Md5))"
        if (-not $Force) { throw "$msg - use -Force to flash anyway" }
        Write-Warning $msg
    }
}

$py = & (Join-Path $PSScriptRoot 'find-python.ps1') -Python $Python
$argsList = @('-m', 'esptool', '--chip', 'esp32c3', '-p', $Port, '-b', "$Baud",
              'write-flash', '--flash-mode', 'dio', '--flash-size', '8MB')
foreach ($img in $images) { $argsList += $img.Addr, (Join-Path $fw $img.File) }

Write-Host "flashing M5 Launcher 3.1.0 to $Port ..." -ForegroundColor Cyan
& $py @argsList
if ($LASTEXITCODE -ne 0) { throw "esptool failed with exit code $LASTEXITCODE" }
Write-Host 'done - the launcher starts automatically after reset.' -ForegroundColor Green
