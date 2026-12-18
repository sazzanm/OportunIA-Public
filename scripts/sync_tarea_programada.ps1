<#
.SYNOPSIS
    Sincronización autónoma por CLI para OportunIA (compatible con Programador de Tareas de Windows).

.DESCRIPTION
    Ejecuta una corrida incremental única de Compra Ágil y/o Licitaciones usando el backend local
    (respetando SYNC_ENABLED y la cuota diaria configurada en SQLite) sin exponer credenciales en logs.
    Este script NO registra tareas programadas automáticamente.

.EXAMPLE
    # Ejecución manual desde PowerShell en la raíz del proyecto:
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\sync_tarea_programada.ps1

.EXAMPLE
    # Registro MANUAL opcional en el Programador de Tareas de Windows (ejecutar solo si el usuario lo desea):
    # schtasks /Create /TN "OportunIA_Sync_Local" /SC HOURLY /MO 1 /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"C:\ruta\OportunIA\scripts\sync_tarea_programada.ps1\""
    #
    # Para eliminar la tarea manual posteriormente:
    # schtasks /Delete /TN "OportunIA_Sync_Local" /F
#>

[CmdletBinding()]
param(
    [ValidateSet("all", "compra_agil", "licitaciones")]
    [string]$Source = "all",
    [int]$MaxPages = 2,
    [int]$EnrichLimit = 10,
    [string]$Region = ""
)

$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BackendDir = Join-Path $ProjectRoot "backend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$LogsDir = Join-Path $ProjectRoot "logs"
$LogFile = Join-Path $LogsDir "sync_scheduled.log"

if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null
}

function Write-SafeLog {
    param([string]$Message)
    $stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "[$stamp] $Message"
    Write-Output $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

if (-not (Test-Path $PythonExe)) {
    Write-SafeLog "ERROR: No se encontró $PythonExe. Ejecuta instalar.bat primero."
    exit 1
}

$RunnerCode = @'
import json
import os
import sys

from app.core.config import get_settings
from app.core.security import configure_logging, redact_secrets
from app.database.session import get_session_factory
from app.services.synchronization.sync_service import SyncService

settings = get_settings()
configure_logging(settings.get_ticket_value)
secret = settings.get_ticket_value()

if not settings.sync_enabled:
    print(json.dumps({"status": "skipped", "reason": "SYNC_ENABLED=false"}, ensure_ascii=False))
    sys.exit(0)

if not secret:
    print(json.dumps({"status": "skipped", "reason": "MERCADO_PUBLICO_TICKET no configurado"}, ensure_ascii=False))
    sys.exit(0)

source = os.environ.get("OPORTUNIA_SYNC_SOURCE", "all")
max_pages = int(os.environ.get("OPORTUNIA_SYNC_MAX_PAGES", "2"))
enrich_limit = int(os.environ.get("OPORTUNIA_SYNC_ENRICH_LIMIT", "10"))
region_raw = os.environ.get("OPORTUNIA_SYNC_REGION", "").strip()
region = int(region_raw) if region_raw else None

with get_session_factory()() as db:
    service = SyncService(db)
    try:
        run = service.run_sync(
            source=source,
            trigger="task_scheduler_cli",
            max_pages=max_pages,
            enrich_limit=enrich_limit,
            region=region,
        )
        print(
            json.dumps(
                {
                    "status": run.status,
                    "run_id": run.id,
                    "source": run.source,
                    "records_fetched": run.records_fetched,
                    "records_created": run.records_created,
                    "records_updated": run.records_updated,
                    "api_requests_used": run.api_requests_used,
                    "error_message": redact_secrets(run.error_message or "", [secret]),
                },
                ensure_ascii=False,
            )
        )
    except Exception as exc:
        safe_err = redact_secrets(str(exc), [secret])
        print(json.dumps({"status": "error", "error": safe_err}, ensure_ascii=False))
        sys.exit(1)
'@

$env:OPORTUNIA_SYNC_SOURCE = $Source
$env:OPORTUNIA_SYNC_MAX_PAGES = [string]$MaxPages
$env:OPORTUNIA_SYNC_ENRICH_LIMIT = [string]$EnrichLimit
$env:OPORTUNIA_SYNC_REGION = $Region

Write-SafeLog "Iniciando sincronización programada (source=$Source, max_pages=$MaxPages, enrich_limit=$EnrichLimit)."

Push-Location $BackendDir
try {
    $output = $RunnerCode | & $PythonExe - 2>&1
    $exitCode = $LASTEXITCODE
    foreach ($line in $output) {
        Write-SafeLog ([string]$line)
    }
    if ($exitCode -ne 0) {
        Write-SafeLog "Sincronización finalizó con código de error $exitCode."
        exit $exitCode
    }
    Write-SafeLog "Sincronización finalizada correctamente."
    exit 0
}
finally {
    Pop-Location
}
