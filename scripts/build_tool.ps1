# Build one tool as a folder with PyInstaller (onedir): <Tool>.exe next to an
# _internal\ folder holding the Python runtime and libraries.  A folder is
# misjudged by antivirus software less often than a one-file EXE, which
# unpacks itself to a temporary folder on every start.
#
# Each tool's build.ps1 calls this script.  The result goes to dist\<Tool>\;
# data a tool keeps there (settings.json, macro folders) is left alone:
# PyInstaller builds into build\<Tool>\dist\ and only the EXE and _internal\
# are replaced.
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_tool.ps1 `
#       -Name S2P-Sim-Hardware -Folder sim -Package s2p_sim
# Requires: Python 3.11+ with PyInstaller 6 (pip install pyinstaller).
param(
    [Parameter(Mandatory = $true)][string]$Name,     # EXE and dist folder name
    [Parameter(Mandatory = $true)][string]$Folder,   # tool folder in the repo
    [Parameter(Mandatory = $true)][string]$Package,  # Python package in it
    [string]$Python = "python",
    [switch]$SkipTests  # scripts\package_release.ps1 already ran them
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$source = Join-Path $repo $Folder
$code = Join-Path $source $Package
$sdk = Join-Path $repo "sdk"
$out = Join-Path $repo "dist\$Name"
$work = Join-Path $repo "build\$Name"
$staged = Join-Path $work "dist"
$exe = Join-Path $out "$Name.exe"

if (-not $SkipTests) {
    & $Python -m unittest discover -s (Join-Path $repo "tests")
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }
}

# A running copy locks its EXE and _internal\; stop before changing anything.
if (Test-Path -LiteralPath $exe) {
    try {
        [System.IO.File]::Open($exe, "Open", "ReadWrite", "None").Dispose()
    } catch {
        throw "$Name is running. Quit it (for example disable it in S2P) and build again."
    }
}

& $Python -m PyInstaller `
    --noconfirm --clean --onedir --windowed --contents-directory "_internal" `
    --name $Name `
    --icon (Join-Path $code "assets\icon.ico") `
    --add-data "$(Join-Path $code 'assets');$Package\assets" `
    --paths $sdk --paths $source `
    --distpath $staged --workpath $work --specpath $work `
    (Join-Path $code "__main__.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$built = Join-Path $staged $Name
if (-not (Test-Path -LiteralPath (Join-Path $built "$Name.exe") -PathType Leaf)) {
    throw "PyInstaller did not produce $Name.exe"
}
New-Item -ItemType Directory -Force -Path $out | Out-Null
$internal = Join-Path $out "_internal"
if (Test-Path -LiteralPath $internal) {
    Remove-Item -LiteralPath $internal -Recurse -Force  # no stale libraries
}
Copy-Item -Path (Join-Path $built "*") -Destination $out -Recurse -Force

Copy-Item (Join-Path $source "README.md") $out -Force
Copy-Item (Join-Path $source "README_zh-TW.md") $out -Force
# S2P reads this manifest next to the EXE for Check for Updates.
& $Python (Join-Path $repo "scripts\tool_manifest.py") manifest $Name `
    (Join-Path $code "__init__.py") $out
if ($LASTEXITCODE -ne 0) { throw "Could not write the tool manifest." }
Write-Host "Built $exe (with $internal)"
Write-Host "Add this EXE to S2P-XInput-Lite > Extensions to let it connect."
