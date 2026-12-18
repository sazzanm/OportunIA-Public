# OportunIA

Plataforma personal de inteligencia comercial para **Mercado Público Chile**, ejecutada localmente en Windows con arquitectura abierta, SQLite (WAL + FTS5) y sin servicios externos de pago ni telemetría.

> **Estado actual:** **Proyecto completo (Hitos 1, 2, 3 y 4 completados y verificados)**. Incluye integración oficial API V1 y V2, motor determinista de clasificación/elegibilidad/Capital $0, programación local APScheduler, notificaciones deduplicadas, Kanban de 15 etapas, calendario `.ics`, Órdenes de Compra e inteligencia de mercado, procesamiento seguro de documentos (`PDF/DOCX/XLSX/CSV/TXT`), defensa anti-*prompt-injection* (Caso M), IA local opcional con Ollama (GPU), borradores exportables (`PDF/DOCX/XLSX/Markdown`), respaldos/restauración SQLite y scripts Windows.

## Requisitos en Windows

- **Python 3.12+** (en este equipo se utiliza `py` -> Python 3.14.4; evitar el binario `python` de MSYS2 si no tiene `pip`).
- **Node.js 20+** (ejecutar comandos vía `npm.cmd` si PowerShell restringe scripts `.ps1`).
- Un **ticket de acceso** gratuito de Mercado Público (<https://www.chilecompra.cl/api/>).
- **Opcional — IA Local:** [Ollama](https://ollama.com/) instalado localmente (`OLLAMA_BASE_URL=http://127.0.0.1:11434`). Para una GPU **GPU de 8 GB** se recomiendan modelos cuantizados en español (`qwen2.5:7b`, `qwen3:8b`, `qwen2.5:3b`). OportunIA funciona al **100%** aunque Ollama no esté instalado o esté apagado.
- **Opcional — OCR:** Tesseract OCR en `PATH` para PDFs escaneados sin capa de texto digital.

## Instalación rápida en Windows (recomendada)

1. Haz doble clic (o ejecuta en PowerShell/CMD) en **`instalar.bat`**.
   - Comprueba Python y Node.js.
   - Crea `backend\.venv`, instala dependencias y aplica migraciones (`alembic upgrade head`).
   - Copia `.env.example` a `.env` solo si no existe todavía.
   - Instala dependencias y compila el frontend (`frontend\dist`).
2. Edita **`.env`** en la raíz del proyecto y pega tu ticket real en `MERCADO_PUBLICO_TICKET=`.
3. Inicia la aplicación ejecutando **`iniciar.bat`** (inicia backend `127.0.0.1:8000` y frontend `127.0.0.1:5173`, espera disponibilidad y abre tu navegador).
4. Para detener únicamente los procesos de OportunIA, ejecuta **`detener.bat`**.

## Instalación y ejecución manual (si algún script `.bat` falla)

1. **Configurar variables locales (sin subir `.env` a Git):**
   ```powershell
   Copy-Item .env.example .env
   ```
   Edita `.env` y asigna tu ticket real en `MERCADO_PUBLICO_TICKET=`.

2. **Backend (FastAPI + SQLite WAL/FTS5 + Alembic):**
   ```powershell
   py -m venv backend\.venv
   cd backend
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   ```

3. **Frontend (React + TypeScript + Vite + Tailwind):**
   ```powershell
   cd frontend
   npm.cmd install
   npm.cmd run dev
   ```
   Abre en tu navegador: `http://127.0.0.1:5173`

## Configuración de Ollama local (opcional, sin descargas automáticas)

OportunIA nunca descarga modelos automáticamente. Si instalas Ollama manualmente:
```powershell
ollama pull qwen2.5:7b
```
Luego abre **Configuración → IA Local y Respaldos**, selecciona el modelo instalado, activa `AI_ENABLED` y guarda. Si Ollama no responde, el sistema vuelve automáticamente al análisis determinista sin interrupciones.

## Sincronización programada con Windows Task Scheduler (opcional)

Además del programador interno APScheduler mientras la app está abierta, dispones de [scripts/sync_tarea_programada.ps1](scripts/sync_tarea_programada.ps1) para ejecutar sincronizaciones CLI desde el Programador de tareas de Windows sin modificar automáticamente el arranque del sistema.

## Pruebas automatizadas

- **Backend (Pytest — 49 pruebas incluyendo Casos A–M):**
  ```powershell
  cd backend
  .\.venv\Scripts\pytest.exe -v
  ```
- **Frontend (Vitest + Build TypeScript):**
  ```powershell
  cd frontend
  npm.cmd run test -- --run
  npm.cmd run build
  ```
- **End-to-End (Playwright + Chromium, requiere backend y frontend levantados):**
  ```powershell
  cd frontend
  npm.cmd run test:e2e
  ```

## Documentación técnica

- [Especificación completa](docs/SPEC.md)
- [Integración API Mercado Público V1 y V2](docs/mercado-publico-api.md)
- [Reglas comerciales y tributarias](docs/reglas-comerciales.md)
- [Arquitectura y ADRs](docs/arquitectura.md)

## Atribución, seguridad y privacidad

- Datos oficiales obtenidos desde la **Dirección de Compras y Contratación Pública (ChileCompra)** / Mercado Público.
- OportunIA **nunca postula ni envía ofertas automáticamente** en Mercado Público; tampoco guarda ClaveÚnica ni automatiza acceso al SII.
- El ticket se almacena únicamente en `.env`, jamás se envía al navegador y se redacta automáticamente en logs, respuestas de análisis IA y errores.
- Los documentos externos se procesan con validación estricta de tipo/tamaño, bloqueo de macros VBA/SSRF y aislamiento frente a *prompt injection* (Caso M).
