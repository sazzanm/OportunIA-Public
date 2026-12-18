# Arquitectura y Registro de Decisiones (ADR) — OportunIA

## 1. Visión de arquitectura

OportunIA es una aplicación de escritorio local (navegador + servidor local) para **un único usuario** en Windows, sin servicios externos de pago, sin Docker obligatorio y sin telemetría.

```
[React + Vite + Tailwind (127.0.0.1:5173)]
                  │ HTTP /api (Vite proxy en dev)
                  ▼
[FastAPI + Uvicorn (127.0.0.1:8000)]
   ├── Core: Config (.env), Secret Redaction, Host/CORS Guard
   ├── Services: Mercado Público V1 & V2, QuotaManager, Normalizer, SyncService
   └── Database: SQLAlchemy 2 (sync) + SQLite WAL + FTS5 + Alembic
```

---

## 2. Registro de Decisiones de Arquitectura (ADR)

### ADR-001: Python 3.14 + SQLAlchemy 2 síncrono + SQLite WAL + FTS5
- **Contexto:** En la estación Windows, el comando `python` apunta a MSYS2 sin `pip`, mientras `py` apunta a Python 3.14.4 nativo con `pip` y SQLite `3.50.4` (`FTS5` compilado y tokenizer `unicode61 remove_diacritics 2`).
- **Decisión:** Usar `py` para crear `backend\.venv`, SQLAlchemy 2.0 en modo síncrono (evita dependencia de `greenlet` en 3.14) y SQLite en modo `WAL` con `foreign_keys=ON`, `busy_timeout=5000` y migraciones versionadas en Alembic preparadas para futura migración a PostgreSQL.
- **Consecuencia:** Cero fricción de instalación en Windows, transacciones ACID seguras para concurrencia controlada y búsqueda full-text insensible a tildes en español.

### ADR-002: Seguridad estricta del ticket de Mercado Público
- **Decisión:** El ticket vive únicamente en `.env` (`SecretStr` en Pydantic Settings). Se aplica un filtro global de redacción sobre `logging` y sobre excepciones `httpx` antes de propagar mensajes. El backend escucha en `127.0.0.1`, valida cabeceras `Host` y restringe CORS a orígenes locales.
- **Consecuencia:** `/api/health`, `/api/settings` y las respuestas de error jamás exponen el ticket real.

### ADR-003: Separación estricta de datos reales vs fixtures de prueba
- **Decisión:** Los fixtures sintéticos viven exclusivamente en `backend/tests/fixtures/` y se ejecutan contra bases de datos SQLite temporales por test. La base de datos real `data/oportunia.db` solo recibe el perfil inicial (seed idempotente) y datos sincronizados desde las APIs reales de Mercado Público.

### ADR-004: Normalización conservadora sin inferencias silenciosas
- **Decisión:** Todos los campos monetarios usan `Decimal` (`Numeric(16, 2)` en SQLite). Cuando un campo no existe en la API (ej. `convocatoria` en licitaciones, presupuesto oculto por `VisibilidadMonto=0`, `codigo_orden_compra` nulo en Compra Ágil), se persiste `NULL` y la UI muestra "No informado / Pendiente de verificación".

### ADR-005: Procesamiento documental seguro, anti-Prompt-Injection (Caso M) e IA local opcional
- **Contexto:** Las bases y anexos externos descargados o subidos pueden incluir macros, rutas inseguras o instrucciones maliciosas (*prompt injection*) dirigidas a modelos locales.
- **Decisión:** Validar extensiones (`pdf/docx/xlsx/csv/txt`), tamaño máximo (`20 MB`), cabeceras binarias y ausencia de `vbaProject.bin`; restringir descargas remotas por SSRF exclusivamente a `https` sobre dominios oficiales de `mercadopublico.cl` y `chilecompra.cl` sin IPs privadas/locales; detectar patrones de *prompt injection*, aislar texto documental dentro de `<documento_no_confiable>` y aplicar `redact_secrets` antes y después de consultar Ollama (localhost). Ante ausencia de GPU/Ollama/Tesseract, hacer *fallback* determinista limpio sin descargar modelos sin autorización.

### ADR-006: Respaldos atómicos SQLite WAL-safe y borradores sin alucinaciones
- **Decisión:** Usar `sqlite3.Connection.backup()` para copias consistentes en modo WAL, validar integridad (`PRAGMA integrity_check`) y generar respaldo preventivo `pre_restore_*.db` antes de cualquier restauración. Los borradores de propuestas usan exclusivamente datos reales de `UserProfile`, `Opportunity` y `FinancialEstimate`, marcando explícitamente cada dato faltante como `[PENDIENTE DE COMPLETAR: ...]` para revisión humana obligatoria.

---

## 3. Estado de Hitos

- **Hito 1 (Completado):** Documentación Fase 0, BD + Alembic (`0001`) + FTS5, clientes V1/V2 con cuota, sincronización manual, Dashboard real, Radar con búsqueda FTS5, Detalle de oportunidad, Configuración de conexión y Perfil editable.
- **Hito 2 (Completado):** Migración `0002`, motor de palabras clave editables, clasificador determinista, elegibilidad tributaria/EMT, motor financiero Capital $0 (Verde/Amarillo/Rojo), puntaje explicable 0–100, favoritos, notas y casos de prueba **A–I**.
- **Hito 3 (Completado):** Migración `0003`, programación automática APScheduler, notificaciones deduplicadas con horarios silenciosos, calendario + `.ics`, Kanban de 15 etapas, calculadora de oferta/traslados/reventa, Órdenes de Compra e inteligencia de mercado histórica, casos **J–L**.
- **Hito 4 (Completado):** Migración `0004`, procesamiento documental (`PDF/DOCX/XLSX/CSV/TXT` + detección OCR), protección anti-*prompt-injection* (**Caso M**) y SSRF, integración opcional Ollama (`GPU`) con *fallback* determinista, 9 borradores editables exportables (`MD/DOCX/PDF/XLSX`), respaldos/restauración SQLite y scripts Windows (`instalar.bat`, `iniciar.bat`, `detener.bat`, `scripts/sync_tarea_programada.ps1`).
