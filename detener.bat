@echo off
setlocal enabledelayedexpansion
pushd "%~dp0"

echo ============================================================
echo   OportunIA - Deteniendo Servicios Locales
echo ============================================================
echo.

if not exist "data\.oportunia_pids.json" (
    echo [INFO] No se encontro data\.oportunia_pids.json. No hay procesos registrados para detener.
    popd
    exit /b 0
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$root = (Get-Location).Path;" ^
  "$pidsFile = Join-Path $root 'data\.oportunia_pids.json';" ^
  "$info = Get-Content $pidsFile -Raw | ConvertFrom-Json;" ^
  "$targets = @(@{ name='Backend'; pid=$info.backend_pid }, @{ name='Frontend'; pid=$info.frontend_pid });" ^
  "foreach ($t in $targets) {" ^
  "  if (-not $t.pid) { continue };" ^
  "  $proc = Get-Process -Id $t.pid -ErrorAction SilentlyContinue;" ^
  "  if ($null -eq $proc) {" ^
  "    Write-Host ('[INFO] ' + $t.name + ' (PID ' + $t.pid + ') ya no estaba en ejecucion.');" ^
  "    continue;" ^
  "  };" ^
  "  $cim = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $t.pid) -ErrorAction SilentlyContinue;" ^
  "  $cmd = if ($cim) { [string]$cim.CommandLine } else { '' };" ^
  "  $belongsToProject = ($proc.ProcessName -match '^(python|node|cmd)$') -and (($cmd -eq '') -or ($cmd -like '*uvicorn*') -or ($cmd -like '*vite*') -or ($cmd -like ('*' + (Split-Path $root -Leaf) + '*')));" ^
  "  if ($belongsToProject) {" ^
  "    & taskkill.exe /PID $t.pid /T /F | Out-Null;" ^
  "    Write-Host ('[OK] ' + $t.name + ' detenido (PID ' + $t.pid + ').');" ^
  "  } else {" ^
  "    Write-Host ('[ADVERTENCIA] PID ' + $t.pid + ' (' + $proc.ProcessName + ') no coincide con procesos de OportunIA; omitido por seguridad.');" ^
  "  }" ^
  "};" ^
  "Remove-Item $pidsFile -Force -ErrorAction SilentlyContinue;" ^
  "Write-Host '[OK] Archivo data\.oportunia_pids.json eliminado.';"

if not %errorlevel%==0 (
    echo [ERROR] Ocurrio un problema al detener los procesos registrados.
    popd
    exit /b 1
)

popd
exit /b 0
