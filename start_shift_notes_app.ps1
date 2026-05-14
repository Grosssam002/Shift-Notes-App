param(
  [string]$HostAddress = "127.0.0.1",
  [int]$Port = 8109
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectRoot

$runtimeDir = Join-Path $projectRoot "runtime"
if (-not (Test-Path -LiteralPath $runtimeDir)) {
  New-Item -ItemType Directory -Path $runtimeDir | Out-Null
}

$logFile = Join-Path $runtimeDir "shift_notes_app.log"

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
    if (Test-Path -LiteralPath $candidate) {
      if (Test-PythonRuntime $candidate) {
        return $candidate
      }
    }
  }

  foreach ($commandName in @("py", "python")) {
    $command = Get-Command $commandName -ErrorAction SilentlyContinue
    if ($command -and (Test-PythonRuntime $command.Source)) {
      return $command.Source
    }
  }

  throw "No suitable Python runtime was found. Install the Shift Notes dependencies first, then run this launcher again."
}

$pythonExe = Resolve-PythonExe
$env:SHIFT_NOTES_APP_HOST = $HostAddress
$env:SHIFT_NOTES_APP_PORT = [string]$Port

$startedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -LiteralPath $logFile -Value "`n[$startedAt] Starting Shift Notes on $HostAddress`:$Port"

$stdoutLog = Join-Path $runtimeDir ("shift_notes_stdout_{0}.log" -f $Port)
$stderrLog = Join-Path $runtimeDir ("shift_notes_stderr_{0}.log" -f $Port)

try {
  $process = Start-Process `
    -FilePath $pythonExe `
    -ArgumentList "app.py" `
    -WorkingDirectory $projectRoot `
    -RedirectStandardOutput $stdoutLog `
    -RedirectStandardError $stderrLog `
    -WindowStyle Hidden `
    -PassThru `
    -Wait
  $exitCode = $process.ExitCode
} finally {
  if (Test-Path -LiteralPath $stdoutLog) {
    Get-Content -LiteralPath $stdoutLog | Add-Content -LiteralPath $logFile
    Remove-Item -LiteralPath $stdoutLog -Force
  }
  if (Test-Path -LiteralPath $stderrLog) {
    Get-Content -LiteralPath $stderrLog | Add-Content -LiteralPath $logFile
    Remove-Item -LiteralPath $stderrLog -Force
  }
}

$stoppedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -LiteralPath $logFile -Value "[$stoppedAt] Shift Notes stopped with exit code $exitCode"

exit $exitCode
