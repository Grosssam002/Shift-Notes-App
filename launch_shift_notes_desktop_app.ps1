param(
  [int]$Port = 8109,
  [switch]$SkipBrowser
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectRoot

$runtimeDir = Join-Path $projectRoot "runtime"
if (-not (Test-Path -LiteralPath $runtimeDir)) {
  New-Item -ItemType Directory -Path $runtimeDir | Out-Null
}

$logFile = Join-Path $runtimeDir "desktop_app.log"
$launchStamp = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$baseUrl = ""
$windowUrl = ""
$healthUrl = ""
$appStatusUrl = ""
$expectedAppName = "Shift Notes Desktop App"
$expectedAppId = "shift-notes-desktop-app"

function Set-LaunchUrls {
  param(
    [int]$ActivePort
  )

  $script:Port = $ActivePort
  $script:baseUrl = "http://127.0.0.1:$ActivePort"
  $script:windowUrl = "$script:baseUrl/?launch=$launchStamp"
  $script:healthUrl = "$script:baseUrl/health"
  $script:appStatusUrl = "$script:baseUrl/app-status"
}

Set-LaunchUrls -ActivePort $Port

function Write-LaunchLog {
  param(
    [string]$Message
  )

  $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
  Add-Content -LiteralPath $logFile -Value "[$stamp] $Message"
}

function Test-AppServerReady {
  param(
    [string]$Url
  )

  try {
    $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
    if ($response.StatusCode -ne 200 -or -not $response.Content) {
      return $false
    }

    $payload = $response.Content | ConvertFrom-Json
    return (
      ($payload.app_name -eq $script:expectedAppName) -or
      ($payload.app_id -eq $script:expectedAppId)
    )
  } catch {
    return $false
  }
}

function Get-AppServerStatus {
  param(
    [string]$Url
  )

  try {
    $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
    if ($response.StatusCode -ne 200 -or -not $response.Content) {
      return $null
    }

    $payload = $response.Content | ConvertFrom-Json
    if ($payload.app_name -and $payload.app_name -ne $script:expectedAppName) {
      return $null
    }

    if ($payload.app_id -and $payload.app_id -ne $script:expectedAppId) {
      return $null
    }

    return $payload
  } catch {
    return $null
  }
}

function Test-PortListening {
  param(
    [int]$LocalPort
  )

  if (Get-PortOwnerProcess -LocalPort $LocalPort) {
    return $true
  }

  try {
    $pattern = "^\s*TCP\s+\S+:$LocalPort\s+\S+\s+LISTENING\s+\d+\s*$"
    return [bool](netstat -ano | Select-String -Pattern $pattern)
  } catch {
    return $false
  }
}

function Get-PortOwnerProcess {
  param(
    [int]$LocalPort
  )

  try {
    $connection = Get-NetTCPConnection -LocalPort $LocalPort -State Listen -ErrorAction Stop |
      Select-Object -First 1
  } catch {
    return $null
  }

  if (-not $connection) {
    return $null
  }

  try {
    return Get-CimInstance Win32_Process -Filter "ProcessId = $($connection.OwningProcess)" -ErrorAction Stop
  } catch {
    return $null
  }
}

function Stop-StaleProjectServer {
  param(
    [int]$LocalPort,
    [string]$ExpectedRoot,
    [string]$Reason = "the running app build is outdated"
  )

  $owner = Get-PortOwnerProcess -LocalPort $LocalPort
  if (-not $owner) {
    return $false
  }

  $commandLine = [string]$owner.CommandLine
  $normalizedRoot = $ExpectedRoot.ToLowerInvariant()
  $looksLikeProjectServer = (
    $commandLine.ToLowerInvariant().Contains($normalizedRoot) -and
    $commandLine.ToLowerInvariant().Contains("app.py")
  )

  if (-not $looksLikeProjectServer) {
    throw "Port $LocalPort is already in use by another process and the launcher will not stop it automatically."
  }

  Write-LaunchLog "Stopping stale Shift Notes server process $($owner.ProcessId) because $Reason."
  Stop-Process -Id $owner.ProcessId -Force
  Start-Sleep -Milliseconds 700
  return $true
}

function Resolve-DesktopPort {
  param(
    [int]$PreferredPort
  )

  $candidates = Get-LaunchPortCandidates -PreferredPort $PreferredPort
  foreach ($candidate in $candidates) {
    $candidateHealth = "http://127.0.0.1:$candidate/health"
    $candidateStatus = "http://127.0.0.1:$candidate/app-status"

    if (-not (Test-AppServerReady -Url $candidateHealth)) {
      if (Test-PortListening -LocalPort $candidate) {
        continue
      }

      return $candidate
    }

    $status = Get-AppServerStatus -Url $candidateStatus
    if ((-not $status) -or (-not $status.restart_required)) {
      return $candidate
    }
  }

  throw "No available desktop launch port was found. Close any old Shift Notes windows and try again."
}

function Resolve-ReusableDesktopPort {
  param(
    [int]$PreferredPort
  )

  $candidates = Get-LaunchPortCandidates -PreferredPort $PreferredPort
  foreach ($candidate in $candidates) {
    $candidateHealth = "http://127.0.0.1:$candidate/health"
    $candidateStatus = "http://127.0.0.1:$candidate/app-status"

    if (-not (Test-AppServerReady -Url $candidateHealth)) {
      continue
    }

    $status = Get-AppServerStatus -Url $candidateStatus
    if ((-not $status) -or (-not $status.restart_required)) {
      return $candidate
    }
  }

  return $null
}

function Get-LaunchPortCandidates {
  param(
    [int]$PreferredPort
  )

  $ports = [System.Collections.Generic.List[int]]::new()
  $ports.Add($PreferredPort)

  foreach ($candidate in 8109..8139) {
    if (-not $ports.Contains($candidate)) {
      $ports.Add($candidate)
    }
  }

  return $ports
}

function Resolve-BrowserExe {
  $browserCandidates = @(
    "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
  )

  foreach ($candidate in $browserCandidates) {
    if (Test-Path -LiteralPath $candidate) {
      return $candidate
    }
  }

  throw "Microsoft Edge or Google Chrome is required to open the Shift Notes desktop window."
}

function Test-PythonRuntime {
  param(
    [string]$PythonExe
  )

  try {
    & $PythonExe "-c" "import fastapi, jinja2, multipart" *> $null
    return ($LASTEXITCODE -eq 0)
  } catch {
    return $false
  }
}

function Resolve-PythonExe {
  $localCandidates = @(
    (Join-Path $projectRoot ".venv\Scripts\python.exe"),
    (Join-Path $projectRoot "venv\Scripts\python.exe"),
    (Join-Path $env:LOCALAPPDATA "Python\bin\python.exe")
  )

  $installedPythonRoot = Join-Path $env:LOCALAPPDATA "Programs\Python"
  if (Test-Path -LiteralPath $installedPythonRoot) {
    $localCandidates += Get-ChildItem -Path $installedPythonRoot -Recurse -Filter python.exe -ErrorAction SilentlyContinue |
      Select-Object -ExpandProperty FullName
  }

  foreach ($candidate in ($localCandidates | Select-Object -Unique)) {
    if ((Test-Path -LiteralPath $candidate) -and (Test-PythonRuntime $candidate)) {
      return $candidate
    }
  }

  foreach ($commandName in @("py", "python")) {
    $command = Get-Command $commandName -ErrorAction SilentlyContinue
    if ($command -and (Test-PythonRuntime $command.Source)) {
      return $command.Source
    }
  }

  throw "No suitable Python runtime was found. Install the Shift Notes dependencies first."
}

if (Test-AppServerReady -Url $healthUrl) {
  $status = Get-AppServerStatus -Url $appStatusUrl
  if ($status -and $status.restart_required) {
    $stoppedStale = $false
    try {
      $stoppedStale = Stop-StaleProjectServer -LocalPort $Port -ExpectedRoot $projectRoot -Reason "the running app build is older than the files on disk"
    } catch {
      Write-LaunchLog ("Could not stop the stale server on port {0}: {1}" -f $Port, $_.Exception.Message)
    }

    if (-not $stoppedStale) {
      $fallbackPort = Resolve-DesktopPort -PreferredPort $Port
      if ($fallbackPort -ne $Port) {
        Write-LaunchLog "Port $Port is serving an older app host. Switching desktop launch to port $fallbackPort."
        Set-LaunchUrls -ActivePort $fallbackPort
      }
    }
  }
}

if ((-not (Test-AppServerReady -Url $healthUrl)) -and (Test-PortListening -LocalPort $Port)) {
  $fallbackPort = Resolve-DesktopPort -PreferredPort $Port
  if ($fallbackPort -ne $Port) {
    Write-LaunchLog "Port $Port is already in use by a different local app. Switching desktop launch to port $fallbackPort."
    Set-LaunchUrls -ActivePort $fallbackPort
  }
}

if (-not (Test-AppServerReady -Url $healthUrl)) {
  $pythonExe = Resolve-PythonExe
  $env:SHIFT_NOTES_APP_HOST = "127.0.0.1"
  $env:SHIFT_NOTES_APP_PORT = [string]$Port

  Write-LaunchLog "Server not running on port $Port, starting background host with $pythonExe."
  Start-Process -FilePath $pythonExe -ArgumentList "app.py" -WorkingDirectory $projectRoot -WindowStyle Hidden | Out-Null

  $deadline = (Get-Date).AddSeconds(20)
  while ((Get-Date) -lt $deadline) {
    if (Test-AppServerReady -Url $healthUrl) {
      break
    }
    Start-Sleep -Milliseconds 250
  }
}

if (-not (Test-AppServerReady -Url $healthUrl)) {
  $reusablePort = Resolve-ReusableDesktopPort -PreferredPort $Port
  if ($reusablePort -and ($reusablePort -ne $Port)) {
    Write-LaunchLog "Fresh restart on port $Port failed. Reusing active Shift Notes server on port $reusablePort."
    Set-LaunchUrls -ActivePort $reusablePort
  }
}

if (-not (Test-AppServerReady -Url $healthUrl)) {
  throw "The Shift Notes server did not become ready on $windowUrl."
}

if (-not $SkipBrowser) {
  $browserExe = Resolve-BrowserExe
  $browserArguments = @(
    "--new-window",
    "--app=$windowUrl",
    "--disable-http-cache",
    "--window-size=1480,960"
  )

  Write-LaunchLog "Opening desktop app window in $browserExe"
  Start-Process -FilePath $browserExe -ArgumentList $browserArguments | Out-Null
}
