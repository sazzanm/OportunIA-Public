from __future__ import annotations

import logging
import re
from collections.abc import Iterable

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

TICKET_QUERY_RE = re.compile(r"(ticket=)([^&\s\"']+)", re.IGNORECASE)
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "testserver"}
ALLOWED_CORS_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
]


def redact_secrets(text: str, extra_secrets: Iterable[str | None] = ()) -> str:
    """Redacta cualquier ticket o secreto conocido dentro de textos, URLs o errores."""
    if not text:
        return text
    sanitized = TICKET_QUERY_RE.sub(r"\1***REDACTED***", text)
    for secret in extra_secrets:
        if secret and len(secret.strip()) >= 4:
            sanitized = sanitized.replace(secret.strip(), "***REDACTED***")
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Filtro de logging que impide la escritura de credenciales en logs locales."""

    def __init__(self, secret_provider) -> None:
        super().__init__()
        self._secret_provider = secret_provider

    def filter(self, record: logging.LogRecord) -> bool:
        secret = self._secret_provider()
        secrets = [secret] if secret else []
        try:
            rendered = record.getMessage()
            record.msg = redact_secrets(rendered, secrets)
            record.args = None
        except Exception:
            if isinstance(record.msg, str):
                record.msg = redact_secrets(record.msg, secrets)
            record.args = None
        return True


def configure_logging(secret_provider) -> None:
    """Configura logging local seguro con redacción automática de secretos."""
    redactor = SecretRedactingFilter(secret_provider)
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )
    for logger_name in ("", "httpx", "httpcore", "uvicorn", "uvicorn.access", "uvicorn.error"):
        lg = logging.getLogger(logger_name)
        if not any(isinstance(f, SecretRedactingFilter) for f in lg.filters):
            lg.addFilter(redactor)
        for handler in lg.handlers:
            if not any(isinstance(f, SecretRedactingFilter) for f in handler.filters):
                handler.addFilter(redactor)


class LocalHostGuardMiddleware(BaseHTTPMiddleware):
    """Rechaza solicitudes cuyo Host no corresponda al entorno local."""

    async def dispatch(self, request: Request, call_next):
        raw_host = request.headers.get("host", "")
        hostname = raw_host.split(":", 1)[0].strip().lower()
        if hostname not in ALLOWED_HOSTS:
            return JSONResponse(
                status_code=403,
                content={"detail": "Acceso permitido únicamente desde localhost."},
            )
        return await call_next(request)
