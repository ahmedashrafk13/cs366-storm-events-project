param([string]$File, [int]$Wait = 30, [string]$Shot = "")
# Close any running Tableau Desktop, open $File, wait, and take a screenshot.
$P = Split-Path $PSScriptRoot -Parent
Get-Process tableau -EA SilentlyContinue | Stop-Process -Force
Start-Sleep 2
Start-Process "C:\Program Files\Tableau\Tableau 2026.2\bin\tableau.exe" -ArgumentList "`"$File`""
Start-Sleep $Wait
if (-not $Shot) { $Shot = "$P\build\test\shot.png" }
& "$PSScriptRoot\ui.ps1" shot -Out $Shot
