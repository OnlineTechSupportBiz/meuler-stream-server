# MIT License
# Copyright (c) 2026 Online Tech Support LLC
#
# One-time Meuler setup for Windows 10/11. Safe to run again at any time.
#   1. finds Python 3.10+ and builds .venv
#   2. installs requirements
#   3. finds (or unzips) Chromium, and removes the "downloaded from the
#      internet" mark so Windows stops asking before every run
param([switch]$NoPause)

# Native commands (pip, python) report failure through $LASTEXITCODE, which we check below.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

function Done([int]$code) {
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit $code
}
function Fail([string]$msg) {
    Write-Host ""
    Write-Host "ERROR: $msg" -ForegroundColor Red
    Done 1
}
function Step([string]$msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
trap { Fail $_.Exception.Message }

Write-Host "Meuler setup" -ForegroundColor Green

# Files that came from a downloaded zip carry a "blocked" mark; clear it on our own scripts.
Get-ChildItem -Path "$PSScriptRoot\*" -File -Include *.bat, *.ps1, *.py -ErrorAction SilentlyContinue |
    Unblock-File -ErrorAction SilentlyContinue

# ---- 1. Python -----------------------------------------------------------
Step "Looking for Python"
$candidates = @(
    @{ c = "py";      a = @("-3.12") }, @{ c = "py"; a = @("-3.13") },
    @{ c = "py";      a = @("-3.11") }, @{ c = "py"; a = @("-3.10") },
    @{ c = "py";      a = @("-3") },
    @{ c = "python";  a = @() },        @{ c = "python3"; a = @() }
)
$py = $null
foreach ($t in $candidates) {
    if (-not (Get-Command $t.c -ErrorAction SilentlyContinue)) { continue }
    try {
        $out = & $t.c @($t.a + @("-c", "import sys; print(int(sys.version_info >= (3, 10)))")) 2>$null
        if ("$out".Trim() -eq "1") { $py = $t; break }
    } catch { }
}
if (-not $py) {
    Fail ("Python 3.10 or newer was not found.`n" +
          "Install it from https://www.python.org/downloads/ and tick 'Add python.exe to PATH',`n" +
          "then run setup.bat again.")
}
$ver = & $py.c @($py.a + @("-c", "import sys; print(sys.version.split()[0])"))
Write-Host "Using Python $ver"

# ---- 2. Virtual environment + packages ----------------------------------
$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if ((Test-Path ".venv") -and -not (Test-Path $venvPy)) {
    Step "Replacing a virtual environment that was built on another system"
    Remove-Item -Recurse -Force ".venv"
}
if (-not (Test-Path $venvPy)) {
    Step "Creating the virtual environment"
    & $py.c @($py.a + @("-m", "venv", ".venv"))
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) { Fail "Could not create the virtual environment." }
}

Step "Installing requirements (this can take a few minutes the first time)"
& $venvPy -m pip install --disable-pip-version-check --quiet --upgrade pip 2>$null
& $venvPy -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "pip could not install the requirements. Check your internet connection and try again." }

# ---- 3. Chromium ---------------------------------------------------------
function Find-Chrome {
    foreach ($base in @("chromium", "chrome-win", "chrome-win64")) {
        if (Test-Path $base) {
            $hit = Get-ChildItem -Path $base -Filter chrome.exe -Recurse -Depth 3 -File -ErrorAction SilentlyContinue |
                   Select-Object -First 1
            if ($hit) { return $hit.FullName }
        }
    }
    return $null
}

Step "Looking for Chromium"
$chrome = Find-Chrome
if (-not $chrome) {
    $userHome = [Environment]::GetFolderPath("UserProfile")
    $searchDirs = @($PSScriptRoot, (Join-Path $userHome "Downloads"), (Join-Path $userHome "Desktop"))
    $zip = $null
    foreach ($d in $searchDirs) {
        $zip = Get-ChildItem -Path $d -Filter "chrome-win*.zip" -File -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($zip) { break }
    }
    if ($zip) {
        Write-Host "Found $($zip.FullName)"
        Unblock-File -Path $zip.FullName -ErrorAction SilentlyContinue
        Write-Host "Unzipping to .\chromium (one moment)..."
        Expand-Archive -Path $zip.FullName -DestinationPath (Join-Path $PSScriptRoot "chromium") -Force -ErrorAction Stop
        $chrome = Find-Chrome
        if (-not $chrome) { Fail "Unzipped $($zip.Name) but could not find chrome.exe inside it." }
    }
}

if ($chrome) {
    Write-Host "Chromium: $chrome"
    Step "Telling Windows this Chromium is trusted (so it stops asking before every run)"
    Get-ChildItem -Path (Split-Path $chrome -Parent) -Recurse -File -Include *.exe, *.dll -ErrorAction SilentlyContinue |
        Unblock-File -ErrorAction SilentlyContinue
} else {
    Step "No chrome-win.zip found, downloading Chromium automatically (one time)"
    $scrapling = Join-Path $PSScriptRoot ".venv\Scripts\scrapling.exe"
    & $scrapling install
    if ($LASTEXITCODE -ne 0) {
        Fail ("Could not download Chromium. Put chrome-win.zip in this folder (or your Downloads folder)`n" +
              "and run setup.bat again.")
    }
}

# ---- 4. Sanity check -----------------------------------------------------
Step "Checking the install"
& $venvPy -c "from scrapling.fetchers import StealthySession; print('Scrapling OK')"
if ($LASTEXITCODE -ne 0) { Fail "Scrapling did not import correctly. Delete the .venv folder and run setup.bat again." }

Write-Host ""
Write-Host "All set." -ForegroundColor Green
Write-Host "Next: double-click start.bat (or run  meuler.bat serve --user YOUR_HANDLE)."
Done 0
