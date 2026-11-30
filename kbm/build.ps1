# Build S2P-KBM-Macro.exe (portable, one file) with PyInstaller.
#   powershell -ExecutionPolicy Bypass -File kbm\build.ps1
# Requires: Python 3.11+ with PyInstaller (pip install pyinstaller).
param(
    [string]$Python = "python",
    [switch]$SkipTests  # scripts\package_release.ps1 already ran them
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$kbm = Join-Path $repo "kbm"
$sdk = Join-Path $repo "sdk"
$out = Join-Path $repo "dist\S2P-KBM-Macro"
$work = Join-Path $repo "build\S2P-KBM-Macro"

if (-not $SkipTests) {
    & $Python -m unittest discover -s (Join-Path $repo "tests")
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }
}

& $Python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name "S2P-KBM-Macro" `
    --icon (Join-Path $kbm "s2p_kbm\assets\icon.ico") `
    --add-data "$(Join-Path $kbm 's2p_kbm\assets');s2p_kbm\assets" `
    --paths $sdk --paths $kbm `
    --distpath $out --workpath $work --specpath $work `
    (Join-Path $kbm "s2p_kbm\__main__.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

Copy-Item (Join-Path $repo "kbm\README.md") $out -Force
Copy-Item (Join-Path $repo "kbm\README_zh-TW.md") $out -Force
# S2P reads this manifest next to the EXE for Check for Updates.
& $Python (Join-Path $repo "scripts\tool_manifest.py") manifest "S2P-KBM-Macro" `
    (Join-Path $kbm "s2p_kbm\__init__.py") $out
if ($LASTEXITCODE -ne 0) { throw "Could not write the tool manifest." }
Write-Host "Built $out\S2P-KBM-Macro.exe"
Write-Host "Add this EXE to S2P-XInput-Lite > Extensions to let it connect."
