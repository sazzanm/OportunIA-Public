from __future__ import annotations

import logging
import random
import threading
import time
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.security import redact_secrets
from app.services.mercado_publico.errors import (
    MercadoPublicoAPIError,
    RateLimitError,
    TicketInvalidError,
    TicketMissingError,
)
from app.services.mercado_publico.quota import QuotaManager

logger = logging.getLogger(__name__)

# Concurrencia estricta inicial = 1 para la API V1 (evita error 10500 y 429 de ráfaga)
_V1_CONCURRENCY_SEMAPHORE = threading.Semaphore(1)
_V1_LAST_REQUEST_MONOTONIC = 0.0


class MercadoPublicoV1Client:
    """Cliente seguro para API V1 de Mercado Público (Licitaciones y Órdenes de Compra)."""

    def __init__(
        self,
        quota_manager: QuotaManager,
        *,
        ticket: str | None = None,
        base_url: str | None = None,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 3,
        sleep_fn=time.sleep,
        min_interval_seconds: float | None = None,
    ) -> None:
        settings = get_settings()
        self.quota = quota_manager
        self.ticket = ticket if ticket is not None else settings.get_ticket_value()
        self.base_url = (base_url or settings.mp_v1_base_url).rstrip("/")
        self.transport = transport
        self.max_retries = max_retries
        self.sleep_fn = sleep_fn
        # Espaciado real de 1.1s entre llamadas a V1; en MockTransport de tests es 0 para velocidad
        self.min_interval_seconds = (
            min_interval_seconds
            if min_interval_seconds is not None
            else (0.0 if transport is not None else 1.1)
        )

    def _require_ticket(self) -> str:
        if not self.ticket:
            raise TicketMissingError(
                "No se ha configurado MERCADO_PUBLICO_TICKET en el archivo .env."
            )
        return self.ticket

    def _get(
        self,
        resource: str,
        params: dict[str, Any],
        *,
        api_name: str,
        is_manual: bool = False,
    ) -> dict[str, Any]:
        ticket = self._require_ticket()
        url = f"{self.base_url}/{resource.lstrip('/')}"
        query = {**params, "ticket": ticket}

        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            is_retry = attempt > 0
            self.quota.check_can_request(api_name, is_manual=is_manual)

            try:
                global _V1_LAST_REQUEST_MONOTONIC
                with _V1_CONCURRENCY_SEMAPHORE:
                    if self.min_interval_seconds > 0:
                        elapsed = time.monotonic() - _V1_LAST_REQUEST_MONOTONIC
                        if elapsed < self.min_interval_seconds:
                            self.sleep_fn(self.min_interval_seconds - elapsed)
                    try:
                        with httpx.Client(timeout=30.0, transport=self.transport) as client:
                            response = client.get(url, params=query)
                    finally:
                        _V1_LAST_REQUEST_MONOTONIC = time.monotonic()
            except httpx.HTTPError as exc:
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                last_exc = exc
                if attempt < self.max_retries - 1:
                    delay = (0.75 * (2**attempt)) + random.uniform(0.05, 0.35)
                    self.sleep_fn(delay)
                    continue
                raise MercadoPublicoAPIError(
                    f"Error de red consultando API V1 ({resource}): {exc}",
                    secret=ticket,
                ) from exc

            if response.status_code == 429:
                retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                if attempt < self.max_retries - 1:
                    delay = float(retry_after) if retry_after else (2.5 * (attempt + 1) + random.uniform(0.2, 0.7))
                    self.sleep_fn(delay)
                    continue
                # En API V1 un 429 sin Retry-After suele ser throttling de ráfaga; enfriamiento acotado (60s)
                cooldown = retry_after if retry_after else 60
                self.quota.mark_rate_limited(api_name, retry_after_seconds=cooldown)
                raise RateLimitError(
                    f"API V1 limitó temporalmente las solicitudes (HTTP 429). Enfriamiento de {cooldown}s.",
                    retry_after_seconds=cooldown,
                    secret=ticket,
                )

            if response.status_code == 203:
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                raise TicketInvalidError(
                    "El ticket de Mercado Público es inválido o fue rechazado por API V1 (HTTP 203).",
                    http_status=203,
                    api_code=203,
                    secret=ticket,
                )

            if response.status_code >= 500:
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                if attempt < self.max_retries - 1:
                    delay = (1.0 * (2**attempt)) + random.uniform(0.1, 0.5)
                    self.sleep_fn(delay)
                    continue
                raise MercadoPublicoAPIError(
                    f"Error del servidor en API V1 (HTTP {response.status_code}).",
                    http_status=response.status_code,
                    secret=ticket,
                )

            if response.status_code >= 400:
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                raise MercadoPublicoAPIError(
                    f"Solicitud rechazada por API V1 (HTTP {response.status_code}).",
                    http_status=response.status_code,
                    secret=ticket,
                )

            if not response.content or not response.text.strip():
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                raise MercadoPublicoAPIError(
                    "API V1 devolvió una respuesta vacía.",
                    http_status=response.status_code,
                    secret=ticket,
                )

            try:
                data = response.json()
            except ValueError as exc:
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                raise MercadoPublicoAPIError(
                    "API V1 devolvió una respuesta JSON inválida.",
                    http_status=response.status_code,
                    secret=ticket,
                ) from exc

            if not isinstance(data, dict):
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                raise MercadoPublicoAPIError(
                    "Estructura inesperada en respuesta de API V1.",
                    http_status=response.status_code,
                    secret=ticket,
                )

            # Manejo de errores lógicos V1 (Codigo 203 = ticket inválido, 10500 = peticiones simultáneas)
            api_code = data.get("Codigo")
            api_msg = str(data.get("Mensaje") or "")
            if api_code == 203:
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                raise TicketInvalidError(
                    f"Ticket inválido según API V1: {redact_secrets(api_msg, [ticket])}",
                    http_status=response.status_code,
                    api_code=203,
                    secret=ticket,
                )
            if api_code == 10500 or "simultáneas" in api_msg.lower():
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                if attempt < self.max_retries - 1:
                    delay = (1.5 * (2**attempt)) + random.uniform(0.2, 0.7)
                    self.sleep_fn(delay)
                    continue
                raise MercadoPublicoAPIError(
                    "API V1 indicó límite de peticiones simultáneas (código 10500).",
                    http_status=response.status_code,
                    api_code=api_code,
                    secret=ticket,
                )
            if api_code is not None and "Listado" not in data:
                self.quota.record_request(api_name, is_retry=is_retry, is_error=True)
                raise MercadoPublicoAPIError(
                    f"Error API V1 ({api_code}): {redact_secrets(api_msg, [ticket])}",
                    http_status=response.status_code,
                    api_code=api_code,
                    secret=ticket,
                )

            self.quota.record_request(api_name, is_retry=is_retry, is_error=False)
            return data

        raise MercadoPublicoAPIError(
            f"No fue posible completar la consulta a API V1: {last_exc}",
            secret=ticket,
        )

    def fetch_licitaciones_activas(self, *, is_manual: bool = False) -> dict[str, Any]:
        return self._get(
            "licitaciones.json",
            {"estado": "activas"},
            api_name="v1_licitaciones",
            is_manual=is_manual,
        )

    def fetch_licitaciones_by_date(
        self,
        fecha_ddmmaaaa: str,
        *,
        estado: str | None = None,
        codigo_organismo: str | None = None,
        is_manual: bool = False,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"fecha": fecha_ddmmaaaa}
        if estado:
            params["estado"] = estado
        if codigo_organismo:
            params["CodigoOrganismo"] = codigo_organismo
        return self._get(
            "licitaciones.json",
            params,
            api_name="v1_licitaciones",
            is_manual=is_manual,
        )

    def fetch_licitacion_detail(self, codigo: str, *, is_manual: bool = False) -> dict[str, Any]:
        return self._get(
            "licitaciones.json",
            {"codigo": codigo},
            api_name="v1_licitaciones",
            is_manual=is_manual,
        )

    def fetch_ordenes_by_date(
        self,
        fecha_ddmmaaaa: str,
        *,
        estado: str | None = None,
        is_manual: bool = False,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"fecha": fecha_ddmmaaaa}
        if estado:
            params["estado"] = estado
        return self._get(
            "ordenesdecompra.json",
            params,
            api_name="v1_oc",
            is_manual=is_manual,
        )

    def test_licitaciones_connection(self) -> dict[str, Any]:
        start = time.perf_counter()
        data = self.fetch_licitaciones_activas(is_manual=True)
        latency_ms = round((time.perf_counter() - start) * 1000)
        listado = data.get("Listado") or []
        return {
            "status": "ok",
            "http_status": 200,
            "latency_ms": latency_ms,
            "sample_count": len(listado),
            "message": f"Conexión exitosa. Se detectaron {len(listado)} licitaciones activas.",
        }

    def test_ordenes_connection(self, fecha_ddmmaaaa: str) -> dict[str, Any]:
        start = time.perf_counter()
        data = self.fetch_ordenes_by_date(fecha_ddmmaaaa, is_manual=True)
        latency_ms = round((time.perf_counter() - start) * 1000)
        listado = data.get("Listado") or []
        return {
            "status": "ok",
            "http_status": 200,
            "latency_ms": latency_ms,
            "sample_count": len(listado),
            "message": f"Conexión exitosa (ruta ordenesdecompra.json). Registros del día: {len(listado)}.",
        }


def _parse_retry_after(raw: str | None) -> int | None:
    if not raw:
        return None
    try:
        return max(1, int(raw.strip()))
    except ValueError:
        return None
