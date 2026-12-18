@echo off
setlocal enabledelayedexpansion
pushd "%~dp0"

echo ============================================================
echo   OportunIA - Instalacion Local (Windows)
echo ============================================================
echo.

REM 1. Detectar Python >= 3.12 (py -3 o python)
set "PY_CMD="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if !errorlevel!==0 (
        set "PY_CMD=py -3"
    )
)

if not defined PY_CMD (
    where python >nul 2>&1
    if %errorlevel%==0 (
        python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
        if !errorlevel!==0 (
            set "PY_CMD=python"
        )
    )
)

if not defined PY_CMD (
    echo [ERROR] No se encontro Python 3.12 o superior en el PATH.
    echo Instala Python 3.12+ desde https://www.python.org/downloads/ y marca "Add Python to PATH".
    goto :manual_fallback
)
echo [OK] Python detectado: %PY_CMD%

REM 2. Detectar Node.js >= 20 y npm.cmd
where node >nul 2>&1
if not %errorlevel%==0 (
    echo [ERROR] No se encontro Node.js en el PATH.
    echo Instala Node.js 20 LTS o superior desde https://nodejs.org/
    goto :manual_fallback
)

node -e "const major=parseInt(process.versions.node.split('.')[0],10); process.exit(major>=20?0:1)" >nul 2>&1
if not %errorlevel%==0 (
    echo [ERROR] Se requiere Node.js version 20 o superior. Version actual:
    node -v
    goto :manual_fallback
)

where npm.cmd >nul 2>&1
if not %errorlevel%==0 (
    echo [ERROR] No se encontro npm.cmd en el PATH.
    goto :manual_fallback
)
for /f "delims=" %%v in ('node -v') do echo [OK] Node.js detectado: %%v

REM 3. Preparar directorios locales
if not exist "data" mkdir "data"
if not exist "backups" mkdir "backups"
if not exist "logs" mkdir "logs"

REM 4. Crear .env si no existe (sin sobreescribir configuracion previa)
if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo [OK] Archivo .env creado desde .env.example. Revisa tu ticket de Mercado Publico en .env.
    ) else (
        echo [ADVERTENCIA] No se encontro .env.example; deberas crear .env manualmente.
    )
) else (
    echo [OK] Archivo .env existente conservado sin modificaciones.
)

REM 5. Crear entorno virtual backend\.venv si no existe
if not exist "backend\.venv\Scripts\python.exe" (
    echo [*] Creando entorno virtual en backend\.venv ...
    %PY_CMD% -m venv "backend\.venv"
    if not %errorlevel%==0 (
        echo [ERROR] Fallo la creacion del entorno virtual backend\.venv.
        goto :manual_fallback
    )
) else (
    echo [OK] Entorno virtual backend\.venv ya existe.
)

REM 6. Instalar dependencias Python del backend
echo [*] Instalando dependencias Python del backend...
pushd "backend"
".venv\Scripts\python.exe" -m pip install --upgrade pip
if not %errorlevel%==0 (
    popd
    echo [ERROR] No se pudo actualizar pip en backend\.venv.
    goto :manual_fallback
)

".venv\Scripts\python.exe" -m pip install -e ".[dev]"
if not %errorlevel%==0 (
    popd
    echo [ERROR] Fallo pip install -e ".[dev]" en backend.
    goto :manual_fallback
)

REM 7. Ejecutar migraciones Alembic
echo [*] Aplicando migraciones de base de datos (alembic upgrade head)...
".venv\Scripts\alembic.exe" upgrade head
if not %errorlevel%==0 (
    popd
    echo [ERROR] Fallo alembic upgrade head.
    goto :manual_fallback
)
popd
echo [OK] Backend instalado y migraciones aplicadas.

REM 8. Instalar y compilar frontend
echo [*] Instalando dependencias del frontend (npm.cmd install)...
pushd "frontend"
call npm.cmd install
if not %errorlevel%==0 (
    popd
    echo [ERROR] Fallo npm.cmd install en frontend.
    goto :manual_fallback
)

echo [*] Compilando frontend (npm.cmd run build)...
call npm.cmd run build
if not %errorlevel%==0 (
    popd
    echo [ERROR] Fallo npm.cmd run build en frontend.
    goto :manual_fallback
)
popd
echo [OK] Frontend instalado y compilado correctamente.

echo.
echo ============================================================
echo   Instalacion completada con exito
echo ============================================================
echo Proximos pasos:
echo   1. Verifica tu MERCADO_PUBLICO_TICKET en el archivo .env
echo   2. Ejecuta "iniciar.bat" para abrir OportunIA en tu navegador
echo   3. Ejecuta "detener.bat" cuando quieras cerrar los servidores
echo.
popd
exit /b 0

:manual_fallback
echo.
echo ------------------------------------------------------------
echo   Instrucciones de instalacion manual (respaldo)
echo ------------------------------------------------------------
echo   1. cd backend
echo   2. python -m venv .venv
echo   3. .venv\Scripts\python.exe -m pip install -e ".[dev]"
echo   4. .venv\Scripts\alembic.exe upgrade head
echo   5. cd ..\frontend
echo   6. npm.cmd install
echo   7. npm.cmd run build
echo   8. Copia .env.example a .env si aun no existe
echo ------------------------------------------------------------
popd
exit /b 1
