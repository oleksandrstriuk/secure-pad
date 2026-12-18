# Builds the portable SecurePad app: dist\SecurePad\ and dist\SecurePad-portable.zip
#
# Usage (from this folder):
#   powershell -ExecutionPolicy Bypass -File build.ps1
#
# Needs Python 3.9+ from python.org (includes Tkinter). Installs build tools only
# into .venv-build\ in this folder; nothing is installed system-wide.

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Invoke-Native {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed (exit $LASTEXITCODE): $Exe $($Arguments -join ' ')"
    }
}

Write-Host '==> Finding Python 3.9+ with Tkinter'
$check = 'import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 9) else 1)'
$python = $null
$pythonArgs = @()
$candidates = @(
    @{ Exe = 'py'; Args = @('-3') },
    @{ Exe = 'python'; Args = @() }
)
foreach ($c in $candidates) {
    if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue)) { continue }
    # A failed probe writes to stderr; in Windows PowerShell 5.1 that would
    # throw under 'Stop', so relax it for the probe only.
    $ErrorActionPreference = 'Continue'
    $probeArgs = @($c.Args) + @('-c', $check)
    & $c.Exe @probeArgs 2>$null | Out-Null
    $ok = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = 'Stop'
    if ($ok) {
        $python = $c.Exe
        $pythonArgs = @($c.Args)
        break
    }
}
if (-not $python) {
    throw 'Python 3.9+ with Tkinter not found. Install it from https://www.python.org/downloads/ (keep "tcl/tk and IDLE" ticked).'
}
& $python @pythonArgs --version

$venv = Join-Path $PSScriptRoot '.venv-build'
$vpy = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $vpy)) {
    Write-Host '==> Creating build environment (.venv-build)'
    Invoke-Native $python ($pythonArgs + @('-m', 'venv', $venv))
}

Write-Host '==> Installing dependencies'
Invoke-Native $vpy @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check',
    '-r', 'requirements.txt', 'pyinstaller>=6,<7')

Write-Host '==> Running unit tests'
Invoke-Native $vpy @('-m', 'unittest')

Write-Host '==> Building with PyInstaller'
# Absolute paths: with --specpath, relative paths would resolve against build\.
$icon = Join-Path $PSScriptRoot 'assets\securepad.ico'
$versionFile = Join-Path $PSScriptRoot 'packaging\version_info.txt'
$dist = Join-Path $PSScriptRoot 'dist'
$appDir = Join-Path $dist 'SecurePad'
$zip = Join-Path $dist 'SecurePad-portable.zip'
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }

Invoke-Native $vpy @('-m', 'PyInstaller',
    '--onedir', '--windowed', '--noconfirm', '--clean',
    '--name', 'SecurePad',
    '--icon', $icon,
    '--add-data', "$icon;assets",
    '--version-file', $versionFile,
    '--specpath', (Join-Path $PSScriptRoot 'build'),
    '--workpath', (Join-Path $PSScriptRoot 'build\work'),
    '--distpath', $dist,
    (Join-Path $PSScriptRoot 'run_securepad.py'))

Write-Host '==> Assembling portable folder'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'packaging\README-portable.txt') `
    -Destination (Join-Path $appDir 'README.txt') -Force
# Never ship notes: the folder is created on first run on the user's machine.
$notes = Join-Path $appDir 'notes'
if (Test-Path -LiteralPath $notes) { Remove-Item -LiteralPath $notes -Recurse -Force }

Write-Host '==> Creating portable zip'
# Antivirus or the search indexer often scan freshly built files and hold
# them open for a few seconds, which makes zipping fail. Retry for a while.
# Compress-Archive gives up on the first locked file, and the .NET Framework
# ZipFile.CreateFromDirectory used by Windows PowerShell 5.1 writes entry names
# with backslashes, which non-Windows tools mis-extract. So build the archive
# entry by entry, with "/" separators as the zip format requires.
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$distFull = (Get-Item -LiteralPath $dist).FullName.TrimEnd('\', '/')
$maxAttempts = 10
for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
    try {
        if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
        $stream = [System.IO.File]::Open($zip, [System.IO.FileMode]::CreateNew)
        $archive = New-Object System.IO.Compression.ZipArchive($stream, [System.IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach ($file in Get-ChildItem -LiteralPath $appDir -Recurse -File) {
                # e.g. "SecurePad/_internal/base_library.zip"
                $entryName = $file.FullName.Substring($distFull.Length + 1).Replace('\', '/')
                [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                    $archive, $file.FullName, $entryName, [System.IO.Compression.CompressionLevel]::Optimal)
            }
        } finally {
            $archive.Dispose()
            $stream.Dispose()
        }
        break
    } catch {
        if ($attempt -eq $maxAttempts) {
            if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }  # don't leave a partial zip
            Write-Host ''
            Write-Host "The app was built in $appDir and works without the zip." -ForegroundColor Yellow
            $cause = $_.Exception
            if ($cause.InnerException) { $cause = $cause.InnerException }
            throw "Could not create $zip after $maxAttempts attempts: $($cause.Message)"
        }
        Write-Host "    A file is busy (probably being scanned); retrying in 3 s ($attempt/$maxAttempts)..."
        Start-Sleep -Seconds 3
    }
}

$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
Write-Host ''
Write-Host 'Build complete.' -ForegroundColor Green
Write-Host "  App folder : $appDir"
Write-Host "  Portable   : $zip"
Write-Host "  SHA-256    : $hash"
Write-Host ''
Write-Host 'Run it with dist\SecurePad\SecurePad.exe, or unzip SecurePad-portable.zip anywhere.'
