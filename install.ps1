# JARVIS Personal AI & Cybersecurity Assistant - One-Line Windows Installer
# Usage:
#   irm https://raw.githubusercontent.com/bmwm25320/jarvis-cybersecurity-assistant/main/install.ps1 | iex
#
# Environment overrides:
#   JARVIS_ASSISTANT_REPO   owner/repo (default: bmwm25320/jarvis-cybersecurity-assistant)
#   JARVIS_ASSISTANT_REF    branch or tag (default: main)
#   JARVIS_UPSTREAM_REPO    upstream desktop repo (default: EricTechPro/jarvis)
#   JARVIS_REINSTALL=1      force reinstalling upstream jarvis.exe even if present
#   JARVIS_NO_OPEN=1        install without launching Jarvis at the end

& {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'

  if (-not [Environment]::Is64BitOperatingSystem) {
    Write-Host 'error: JARVIS requires 64-bit Windows 10 or 11.' -ForegroundColor Red
    exit 1
  }

  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

  $assistantRepo = if ($env:JARVIS_ASSISTANT_REPO) { $env:JARVIS_ASSISTANT_REPO } else { 'bmwm25320/jarvis-cybersecurity-assistant' }
  $assistantRef  = if ($env:JARVIS_ASSISTANT_REF)  { $env:JARVIS_ASSISTANT_REF }  else { 'main' }
  $upstreamRepo  = if ($env:JARVIS_UPSTREAM_REPO)  { $env:JARVIS_UPSTREAM_REPO }  else { 'EricTechPro/jarvis' }

  $jarvisHome = Join-Path $env:USERPROFILE 'Jarvis'
  $appDir     = Join-Path $env:LOCALAPPDATA 'Jarvis'
  $jarvisExe  = Join-Path $appDir 'jarvis.exe'
  $tmp        = Join-Path ([IO.Path]::GetTempPath()) ('jarvis-setup-' + [Guid]::NewGuid().ToString('N'))

  New-Item -ItemType Directory -Force -Path $tmp | Out-Null
  New-Item -ItemType Directory -Force -Path $jarvisHome | Out-Null

  function Download-File([string]$Uri, [string]$OutFile) {
    $curl = Get-Command curl.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($curl) {
      $prevEap = $ErrorActionPreference
      $ErrorActionPreference = 'Continue'
      try {
        & $curl.Source -fsSL $Uri -o $OutFile 2>$null
        if ($LASTEXITCODE -eq 0 -and (Test-Path $OutFile) -and (Get-Item $OutFile).Length -gt 0) { return }
      } finally {
        $ErrorActionPreference = $prevEap
      }
    }
    Invoke-WebRequest -Uri $Uri -OutFile $OutFile -UseBasicParsing
  }

  function Find-Python311Plus {
    $candidates = @(
      (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
      (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'),
      (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe')
    )
    $cmd = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
    foreach ($py in $candidates) {
      if ($py -and (Test-Path $py)) {
        try {
          $ver = & $py -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
          if ($ver -match '^3\.(1[1-9]|[2-9][0-9])$') { return $py }
        } catch {}
      }
    }
    return $null
  }

  try {
    Write-Host '=== JARVIS Cybersecurity Assistant Installer ===' -ForegroundColor Cyan

    # 1. Stop any running Jarvis or Voice Bridge instances
    Get-Process -Name jarvis, jarvis-node, jarvis-voice, jarvis-hands -ErrorAction SilentlyContinue |
      Stop-Process -Force -ErrorAction SilentlyContinue
    Get-NetTCPConnection -LocalPort 3900, 3910 -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
      Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
    }

    # 2. Install upstream Jarvis desktop runtime if needed
    if ((-not (Test-Path $jarvisExe)) -or ($env:JARVIS_REINSTALL -eq '1')) {
      $setupUrl = "https://github.com/$upstreamRepo/releases/latest/download/Jarvis-windows-x64-setup.exe"
      $setupExe = Join-Path $tmp 'Jarvis-windows-x64-setup.exe'
      Write-Host "-> Downloading Jarvis Desktop runtime from $upstreamRepo..."
      Download-File $setupUrl $setupExe
      if (-not (Test-Path $setupExe) -or (Get-Item $setupExe).Length -lt 1MB) {
        throw "Downloaded runtime setup is invalid: $setupUrl"
      }
      Write-Host '-> Installing Jarvis Desktop runtime silently...'
      $proc = Start-Process -FilePath $setupExe -ArgumentList '/S' -Wait -PassThru
      if ($proc.ExitCode -ne 0) { throw "Upstream installer failed with exit code $($proc.ExitCode)" }
      if (-not (Test-Path $jarvisExe)) { throw "Jarvis executable not found at $jarvisExe after install." }
    } else {
      Write-Host "-> Found existing Jarvis runtime at $appDir"
    }

    # 3. Download and extract assistant bundle from GitHub
    $bundleUrl = "https://github.com/$assistantRepo/archive/refs/heads/$assistantRef.zip"
    $bundleZip = Join-Path $tmp 'bundle.zip'
    $extractDir = Join-Path $tmp 'extracted'
    Write-Host "-> Downloading JARVIS Cybersecurity Assistant ($assistantRepo@$assistantRef)..."
    Download-File $bundleUrl $bundleZip
    Expand-Archive -Path $bundleZip -DestinationPath $extractDir -Force
    $repoRoot = Get-ChildItem -Path $extractDir -Directory | Select-Object -First 1
    if (-not $repoRoot) { throw 'Extracted archive had no root folder.' }

    # 4. Copy modules into %USERPROFILE%\Jarvis
    Write-Host "-> Installing modules into $jarvisHome..."
    $pairs = @(
      @{ Src = 'voice_bridge';   Dst = 'voice_bridge' },
      @{ Src = 'cyber_shield';   Dst = 'cyber_shield' },
      @{ Src = 'standalone_app'; Dst = 'jarvis_standalone' },
      @{ Src = 'skills';         Dst = 'Skills' },
      @{ Src = 'config';         Dst = 'config' },
      @{ Src = 'scripts';        Dst = 'scripts' },
      @{ Src = 'docs';           Dst = 'docs' }
    )
    foreach ($p in $pairs) {
      $srcPath = Join-Path $repoRoot.FullName $p.Src
      $dstPath = Join-Path $jarvisHome $p.Dst
      if (Test-Path $srcPath) {
        New-Item -ItemType Directory -Force -Path $dstPath | Out-Null
        Copy-Item -Path (Join-Path $srcPath '*') -Destination $dstPath -Recurse -Force
      }
    }
    foreach ($f in @('requirements.txt', 'README.md')) {
      $sf = Join-Path $repoRoot.FullName $f
      if (Test-Path $sf) { Copy-Item -Path $sf -Destination (Join-Path $jarvisHome $f) -Force }
    }

    # 5. Ensure Python 3.11+ and isolated .venv dependencies
    $basePython = Find-Python311Plus
    if (-not $basePython) {
      $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
      if (-not $winget) {
        throw 'Python 3.11+ is required and winget is unavailable. Install Python 3.11+ from python.org and re-run.'
      }
      Write-Host '-> Python 3.11+ not found; installing Python 3.11 via winget...'
      & $winget.Source install -e --id Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements
      $basePython = Find-Python311Plus
      if (-not $basePython) { throw 'Python 3.11 installation finished, but python.exe could not be located.' }
    }

    $venvDir = Join-Path $jarvisHome '.venv'
    $venvPy  = Join-Path $venvDir 'Scripts\python.exe'
    if (-not (Test-Path $venvPy)) {
      Write-Host '-> Creating isolated Python environment (.venv)...'
      & $basePython -m venv $venvDir
    }
    Write-Host '-> Installing Python voice & security dependencies...'
    & $venvPy -m pip install --upgrade pip --quiet
    & $venvPy -m pip install -r (Join-Path $jarvisHome 'requirements.txt') --quiet

    # 6. Merge Data/settings.json and initialize Data/creator.json non-destructively
    $dataDir = Join-Path $jarvisHome 'Data'
    New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

    $settingsPath = Join-Path $dataDir 'settings.json'
    $settingsTpl  = Join-Path $jarvisHome 'config\settings.template.json'
    if (Test-Path $settingsTpl) {
      $tplObj = Get-Content $settingsTpl -Raw | ConvertFrom-Json
      if (Test-Path $settingsPath) {
        $curObj = Get-Content $settingsPath -Raw | ConvertFrom-Json
        foreach ($prop in $tplObj.PSObject.Properties) {
          if (-not ($curObj.PSObject.Properties.Name -contains $prop.Name)) {
            $curObj | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value
          }
        }
        $curObj | ConvertTo-Json -Depth 10 | Set-Content -Path $settingsPath -Encoding UTF8
      } else {
        Copy-Item -Path $settingsTpl -Destination $settingsPath -Force
      }
    }

    $creatorPath = Join-Path $dataDir 'creator.json'
    $creatorTpl  = Join-Path $jarvisHome 'config\creator.template.json'
    if ((-not (Test-Path $creatorPath)) -and (Test-Path $creatorTpl)) {
      Copy-Item -Path $creatorTpl -Destination $creatorPath -Force
    }

    # 7. Patch sidekick.mjs with Creator & Credits menu/tool + clean Jarvis prompts
    $nodeExe    = Join-Path $appDir 'jarvis-node.exe'
    $patchScript = Join-Path $jarvisHome 'scripts\patch_sidecar.mjs'
    if ((Test-Path $nodeExe) -and (Test-Path $patchScript)) {
      Write-Host '-> Applying JARVIS sidecar extensions (Creator & Credits + voice bridge)...'
      & $nodeExe $patchScript
    }

    # 8. Create Desktop and Start Menu shortcuts
    $desktopDir   = [Environment]::GetFolderPath('Desktop')
    $startMenuDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    $vbsJarvis    = Join-Path $jarvisHome 'voice_bridge\Start_Jarvis.vbs'
    $vbsConsole   = Join-Path $jarvisHome 'jarvis_standalone\Launch_JARVIS_Console.vbs'
    $wsh          = New-Object -ComObject WScript.Shell

    foreach ($lnkTarget in @(
      (Join-Path $desktopDir 'Jarvis.lnk'),
      (Join-Path $startMenuDir 'Jarvis.lnk')
    )) {
      $sc = $wsh.CreateShortcut($lnkTarget)
      $sc.TargetPath       = "$env:SystemRoot\System32\wscript.exe"
      $sc.Arguments        = "`"$vbsJarvis`""
      $sc.WorkingDirectory = Split-Path $vbsJarvis
      $sc.IconLocation     = "$jarvisExe,0"
      $sc.Save()
    }

    $scConsole = $wsh.CreateShortcut((Join-Path $desktopDir 'JARVIS_Cyber_Console.lnk'))
    $scConsole.TargetPath       = "$env:SystemRoot\System32\wscript.exe"
    $scConsole.Arguments        = "`"$vbsConsole`""
    $scConsole.WorkingDirectory = Split-Path $vbsConsole
    $scConsole.IconLocation     = "$jarvisExe,0"
    $scConsole.Save()

    Write-Host ''
    Write-Host 'JARVIS installed successfully!' -ForegroundColor Green
    Write-Host "  Home:            $jarvisHome"
    Write-Host "  Desktop Launch:  $(Join-Path $desktopDir 'Jarvis.lnk')"
    Write-Host "  Cyber Console:   $(Join-Path $desktopDir 'JARVIS_Cyber_Console.lnk')"
    Write-Host '  Creator & Bio:   http://127.0.0.1:3900/creator (or Tray -> Creator & Credits...)'

    if ($env:JARVIS_NO_OPEN -ne '1') {
      Write-Host '-> Launching JARVIS...'
      Start-Process "$env:SystemRoot\System32\wscript.exe" -ArgumentList "`"$vbsJarvis`""
    }
  } catch {
    Write-Host "error: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
  } finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
  }
}
