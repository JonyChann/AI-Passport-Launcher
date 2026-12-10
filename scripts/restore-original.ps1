#requires -Version 5.1
<#
.SYNOPSIS
    Restore the factory firmware of the AI Passport (full 8 MB image).
.DESCRIPTION
    Writes firmware\original\ai-passport-full.bin at 0x0 and verifies the MD5
    of the image before flashing. This is the rollback path recorded when the
    device was backed up; it overwrites the whole flash, including NVS.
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
$image = Join-Path $root 'firmware\original\ai-passport-full.bin'
$expected = '409EBEADB834819AAAD637E55695A941'

if (-not (Test-Path $image)) { throw "missing factory image: $image" }
$size = (Get-Item $image).Length
if ($size -ne 0x800000) { throw "image is $size bytes, expected 8388608" }
$md5 = (Get-FileHash -Algorithm MD5 -LiteralPath $image).Hash
if ($md5 -ne $expected) {
    if (-not $Force) { throw "MD5 mismatch: $md5 (expected $expected) - use -Force to flash anyway" }
    Write-Warning "MD5 mismatch: $md5"
}

$py = & (Join-Path $PSScriptRoot 'find-python.ps1') -Python $Python
Write-Host "restoring factory firmware to $Port (8 MB, takes a few minutes) ..." -ForegroundColor Yellow
& $py -m esptool --chip esp32c3 -p $Port -b $Baud write-flash `
    --flash-mode dio --flash-size 8MB 0x0 $image
if ($LASTEXITCODE -ne 0) { throw "esptool failed with exit code $LASTEXITCODE" }
Write-Host 'factory firmware restored.' -ForegroundColor Green
