# Build S2P-Sim-Hardware as a folder (the EXE and _internal\) with PyInstaller.
#   powershell -ExecutionPolicy Bypass -File sim\build.ps1
# The shared steps are in scripts\build_tool.ps1.
param(
    [string]$Python = "python",
    [switch]$SkipTests  # scripts\package_release.ps1 already ran them
)
$ErrorActionPreference = "Stop"
& (Join-Path (Split-Path -Parent $PSScriptRoot) "scripts\build_tool.ps1") `
    -Name "S2P-Sim-Hardware" -Folder "sim" -Package "s2p_sim" -Python $Python -SkipTests:$SkipTests
