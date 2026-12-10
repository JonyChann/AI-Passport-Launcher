#requires -Version 5.1
<#
.SYNOPSIS
    Back up the whole 8 MB flash of the AI Passport, resumable.
.DESCRIPTION
    Reads the flash in 256 KB chunks (a single 8 MB read is unreliable over the
    native USB-Serial-JTAG port), retrying each chunk first at 230400 then at
    115200 baud. Re-running the script resumes from the last complete chunk.
.PARAMETER OutFile
    Destination image. Defaults to firmware\original\ai-passport-full.bin
    (the file restore-original.ps1 uses) - pass another name to keep both.
#>
[CmdletBinding()]
param(
    [string]$Port = 'COM8',
    [string]$OutFile,
    [string]$Python,
    [int]$Chunk = 0x40000,
    [int]$Total = 0x800000
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $OutFile) { $OutFile = Join-Path $root 'firmware\original\ai-passport-full.bin' }
$tmp = Join-Path $env:TEMP ("aip-chunk-{0}.bin" -f $PID)
$py = & (Join-Path $PSScriptRoot 'find-python.ps1') -Python $Python

$start = 0
if (Test-Path $OutFile) {
    $size = (Get-Item $OutFile).Length
    if ($size -eq $Total) { Write-Host "already complete: $OutFile" -ForegroundColor Green; return }
    $start = [math]::Floor($size / $Chunk) * $Chunk
    Write-Host ("resuming at 0x{0:x}" -f $start) -ForegroundColor Yellow
}

$stream = [IO.File]::Open($OutFile, 'OpenOrCreate', 'Write', 'ReadWrite')
try {
    $stream.SetLength($start)
    $stream.Position = $start
    for ($off = $start; $off -lt $Total; $off += $Chunk) {
        $len = [math]::Min($Chunk, $Total - $off)
        $ok = $false
        for ($attempt = 0; $attempt -lt 6 -and -not $ok; $attempt++) {
            $baud = if ($attempt -lt 3) { 230400 } else { 115200 }
            if (Test-Path $tmp) { Remove-Item $tmp -Force }
            & $py -m esptool --chip esp32c3 -p $Port -b $baud --before default_reset `
                --after no_reset read-flash ("0x{0:x}" -f $off) ("0x{0:x}" -f $len) $tmp *> $null
            if ((Test-Path $tmp) -and (Get-Item $tmp).Length -eq $len) {
                $bytes = [IO.File]::ReadAllBytes($tmp)
                $stream.Write($bytes, 0, $bytes.Length)
                $stream.Flush()
                $ok = $true
            } else {
                Write-Host ("  chunk 0x{0:x} attempt {1} failed, retrying" -f $off, $attempt) -ForegroundColor DarkYellow
            }
        }
        if (-not $ok) { throw ("giving up at 0x{0:x}" -f $off) }
        Write-Host ("  0x{0:x}/{1:x}" -f ($off + $len), $Total)
    }
} finally {
    $stream.Dispose()
    if (Test-Path $tmp) { Remove-Item $tmp -Force }
}

$md5 = (Get-FileHash -Algorithm MD5 -LiteralPath $OutFile).Hash
Write-Host "backup complete: $OutFile" -ForegroundColor Green
Write-Host "md5 $md5" -ForegroundColor Gray
