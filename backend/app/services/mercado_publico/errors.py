from __future__ import annotations

from app.core.security import redact_secrets


class MercadoPublicoAPIError(Exception):
    """Error base en comunicación con APIs de Mercado Público."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int | None = None,
        api_code: str | int | None = None,
        secret: str | None = None,
    ) -> None:
        safe_msg = redact_secrets(message, [secret] if secret else ())
        super().__init__(safe_msg)
        self.message = safe_msg
        self.http_status = http_status
        self.api_code = api_code


class TicketMissingError(MercadoPublicoAPIError):
    """No hay ticket configurado en .env."""


class TicketInvalidError(MercadoPublicoAPIError):
    """El ticket fue rechazado por la API (203 en V1, 401/403 en V2)."""


class QuotaExhaustedError(MercadoPublicoAPIError):
    """Se alcanzó el presupuesto diario local o la reserva manual."""


class RateLimitError(MercadoPublicoAPIError):
    """La API respondió HTTP 429 (cuota diaria agotada)."""

    def __init__(
        self,
        message: str,
        *,
        retry_after_seconds: int | None = None,
        http_status: int = 429,
        secret: str | None = None,
    ) -> None:
        super().__init__(message, http_status=http_status, api_code="429", secret=secret)
        self.retry_after_seconds = retry_after_seconds
