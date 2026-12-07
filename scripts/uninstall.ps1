# Cleanly uninstall JARVIS Cybersecurity Assistant extensions and shortcuts
$ErrorActionPreference = 'SilentlyContinue'

Get-Process -Name jarvis, jarvis-node, jarvis-voice, jarvis-hands -ErrorAction SilentlyContinue |
  Stop-Process -Force -ErrorAction SilentlyContinue
Get-NetTCPConnection -LocalPort 3900, 3910 -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
  Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
}

$desktopDir   = [Environment]::GetFolderPath('Desktop')
$startMenuDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$jarvisHome   = Join-Path $env:USERPROFILE 'Jarvis'

foreach ($lnk in @(
  (Join-Path $desktopDir 'Jarvis.lnk'),
  (Join-Path $desktopDir 'JARVIS_Cyber_Console.lnk'),
  (Join-Path $startMenuDir 'Jarvis.lnk')
)) {
  if (Test-Path $lnk) { Remove-Item -Force $lnk }
}

if (Test-Path $jarvisHome) {
  Remove-Item -Recurse -Force $jarvisHome
}

Write-Host 'JARVIS Cybersecurity Assistant files and shortcuts removed.' -ForegroundColor Green
Write-Host 'To remove the upstream desktop binary too, uninstall Jarvis from Windows Settings -> Apps.'
