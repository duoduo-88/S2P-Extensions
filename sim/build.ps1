# Build S2P-Sim-Hardware.exe (portable, one file) with PyInstaller.
#   powershell -ExecutionPolicy Bypass -File sim\build.ps1
# Requires: Python 3.11+ with PyInstaller (pip install pyinstaller).
param(
    [string]$Python = "python",
    [switch]$SkipTests  # scripts\package_release.ps1 already ran them
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$sim = Join-Path $repo "sim"
$sdk = Join-Path $repo "sdk"
$out = Join-Path $repo "dist\S2P-Sim-Hardware"
$work = Join-Path $repo "build\S2P-Sim-Hardware"

if (-not $SkipTests) {
    & $Python -m unittest discover -s (Join-Path $repo "tests")
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }
}

& $Python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name "S2P-Sim-Hardware" `
    --icon (Join-Path $sim "s2p_sim\assets\icon.ico") `
    --add-data "$(Join-Path $sim 's2p_sim\assets');s2p_sim\assets" `
    --paths $sdk --paths $sim `
    --distpath $out --workpath $work --specpath $work `
    (Join-Path $sim "s2p_sim\__main__.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

Copy-Item (Join-Path $repo "sim\README.md") $out -Force
Copy-Item (Join-Path $repo "sim\README_zh-TW.md") $out -Force
# S2P reads this manifest next to the EXE for Check for Updates.
& $Python (Join-Path $repo "scripts\tool_manifest.py") manifest "S2P-Sim-Hardware" `
    (Join-Path $sim "s2p_sim\__init__.py") $out
if ($LASTEXITCODE -ne 0) { throw "Could not write the tool manifest." }
Write-Host "Built $out\S2P-Sim-Hardware.exe"
Write-Host "Add this EXE to S2P-XInput-Lite > Extensions to let it connect."
