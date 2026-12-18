@echo off
setlocal enabledelayedexpansion
pushd "%~dp0"

echo ============================================================
echo   OportunIA - Iniciando Servicios Locales
echo ============================================================
echo.

if not exist "backend\.venv\Scripts\python.exe" (
    echo [ERROR] No existe backend\.venv\Scripts\python.exe.
    echo Ejecuta primero "instalar.bat".
    popd
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo [ERROR] No existe frontend\node_modules.
    echo Ejecuta primero "instalar.bat".
    popd
    exit /b 1
)

if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"

set "PIDS_FILE=%~dp0data\.oportunia_pids.json"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$root = (Get-Location).Path;" ^
  "$pidsFile = Join-Path $root 'data\.oportunia_pids.json';" ^
  "if (Test-Path $pidsFile) {" ^
  "  try {" ^
  "    $prev = Get-Content $pidsFile -Raw | ConvertFrom-Json;" ^
  "    $alive = @();" ^
  "    foreach ($id in @($prev.backend_pid, $prev.frontend_pid)) {" ^
  "      if ($id -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) { $alive += $id }" ^
  "    };" ^
  "    if ($alive.Count -gt 0) {" ^
  "      Write-Host ('[AVISO] Ya existen procesos activos de OportunIA (PIDs: ' + ($alive -join ', ') + '). Ejecuta detener.bat antes de reiniciar.');" ^
  "      exit 2" ^
  "    }" ^
  "  } catch {}" ^
  "};" ^
  "$backendDir = Join-Path $root 'backend';" ^
  "$frontendDir = Join-Path $root 'frontend';" ^
  "$logsDir = Join-Path $root 'logs';" ^
  "$pyExe = Join-Path $backendDir '.venv\Scripts\python.exe';" ^
  "$viteJs = Join-Path $frontendDir 'node_modules\vite\bin\vite.js';" ^
  "$beOut = Join-Path $logsDir 'backend_stdout.log';" ^
  "$beErr = Join-Path $logsDir 'backend_stderr.log';" ^
  "$feOut = Join-Path $logsDir 'frontend_stdout.log';" ^
  "$feErr = Join-Path $logsDir 'frontend_stderr.log';" ^
  "Write-Host '[*] Iniciando backend FastAPI en http://127.0.0.1:8000 ...';" ^
  "$beProc = Start-Process -FilePath $pyExe -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory $backendDir -WindowStyle Hidden -RedirectStandardOutput $beOut -RedirectStandardError $beErr -PassThru;" ^
  "Write-Host '[*] Iniciando frontend Vite en http://127.0.0.1:5173 ...';" ^
  "if (Test-Path $viteJs) {" ^
  "  $nodeCmd = (Get-Command node -ErrorAction Stop).Source;" ^
  "  $feProc = Start-Process -FilePath $nodeCmd -ArgumentList $viteJs,'--host','127.0.0.1','--port','5173' -WorkingDirectory $frontendDir -WindowStyle Hidden -RedirectStandardOutput $feOut -RedirectStandardError $feErr -PassThru;" ^
  "} else {" ^
  "  $feProc = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c','npm.cmd','run','dev' -WorkingDirectory $frontendDir -WindowStyle Hidden -RedirectStandardOutput $feOut -RedirectStandardError $feErr -PassThru;" ^
  "};" ^
  "$payload = @{ backend_pid = $beProc.Id; frontend_pid = $feProc.Id; project_root = $root; started_at = (Get-Date).ToString('o') } | ConvertTo-Json;" ^
  "Set-Content -Path $pidsFile -Value $payload -Encoding UTF8;" ^
  "$deadline = (Get-Date).AddSeconds(45);" ^
  "$beReady = $false; $feReady = $false;" ^
  "while ((Get-Date) -lt $deadline) {" ^
  "  if ($beProc.HasExited) { throw 'El backend finalizo inesperadamente. Revisa logs\backend_stderr.log' };" ^
  "  if ($feProc.HasExited) { throw 'El frontend finalizo inesperadamente. Revisa logs\frontend_stderr.log' };" ^
  "  if (-not $beReady) {" ^
  "    try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { $beReady = $true } } catch {}" ^
  "  };" ^
  "  if (-not $feReady) {" ^
  "    try { $r2 = Invoke-WebRequest -Uri 'http://127.0.0.1:5173' -UseBasicParsing -TimeoutSec 2; if ($r2.StatusCode -eq 200) { $feReady = $true } } catch {}" ^
  "  };" ^
  "  if ($beReady -and $feReady) { break };" ^
  "  Start-Sleep -Milliseconds 700;" ^
  "};" ^
  "if (-not ($beReady -and $feReady)) {" ^
  "  foreach ($id in @($beProc.Id, $feProc.Id)) { try { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue } catch {} };" ^
  "  Remove-Item $pidsFile -Force -ErrorAction SilentlyContinue;" ^
  "  throw ('Tiempo de espera agotado. Backend listo=' + $beReady + ', Frontend listo=' + $feReady + '. Revisa la carpeta logs.');" ^
  "};" ^
  "Write-Host ('[OK] Servicios activos. Backend PID=' + $beProc.Id + ', Frontend PID=' + $feProc.Id);"

set "PS_EXIT=%errorlevel%"
if %PS_EXIT%==2 (
    start "" "http://127.0.0.1:5173"
    popd
    exit /b 0
)
if not %PS_EXIT%==0 (
    echo [ERROR] No se pudo iniciar OportunIA correctamente. Revisa logs\backend_stderr.log y logs\frontend_stderr.log.
    popd
    exit /b 1
)

echo [*] Abriendo OportunIA en el navegador: http://127.0.0.1:5173
start "" "http://127.0.0.1:5173"
echo [OK] Para detener ambos servicios ejecuta "detener.bat".
popd
exit /b 0
