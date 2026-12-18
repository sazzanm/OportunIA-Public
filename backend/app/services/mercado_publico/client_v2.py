from __future__ import annotations

import random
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


class CompraAgilV2Client:
    """Cliente seguro para API V2 de Compra Ágil (api2.mercadopublico.cl)."""

    def __init__(
        self,
        quota_manager: QuotaManager,
        *,
        ticket: str | None = None,
        base_url: str | None = None,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 3,
        sleep_fn=time.sleep,
    ) -> None:
        settings = get_settings()
        self.quota = quota_manager
        self.ticket = ticket if ticket is not None else settings.get_ticket_value()
        self.base_url = (base_url or settings.mp_v2_base_url).rstrip("/")
        self.transport = transport
        self.max_retries = max_retries
        self.sleep_fn = sleep_fn

    def _require_ticket(self) -> str:
        if not self.ticket:
            raise TicketMissingError(
                "No se ha configurado MERCADO_PUBLICO_TICKET en el archivo .env."
            )
        return self.ticket

    def _get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        is_manual: bool = False,
    ) -> dict[str, Any]:
        ticket = self._require_ticket()
        url = f"{self.base_url}/{path.lstrip('/')}"
        headers = {"ticket": ticket, "Accept": "application/json"}
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}

        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            is_retry = attempt > 0
            self.quota.check_can_request("v2_compra_agil", is_manual=is_manual)

            try:
                with httpx.Client(timeout=30.0, transport=self.transport) as client:
                    response = client.get(url, headers=headers, params=clean_params)
            except httpx.HTTPError as exc:
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                last_exc = exc
                if attempt < self.max_retries - 1:
                    delay = (0.75 * (2**attempt)) + random.uniform(0.05, 0.35)
                    self.sleep_fn(delay)
                    continue
                raise MercadoPublicoAPIError(
                    f"Error de red consultando API Compra Ágil V2: {exc}",
                    secret=ticket,
                ) from exc

            if response.status_code == 429:
                retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                self.quota.mark_rate_limited("v2_compra_agil", retry_after_seconds=retry_after)
                raise RateLimitError(
                    "Cuota diaria agotada en API Compra Ágil V2 (HTTP 429). Consultas suspendidas.",
                    retry_after_seconds=retry_after,
                    secret=ticket,
                )

            if response.status_code in (401, 403):
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                raise TicketInvalidError(
                    f"Ticket rechazado por API Compra Ágil V2 (HTTP {response.status_code}).",
                    http_status=response.status_code,
                    api_code=str(response.status_code),
                    secret=ticket,
                )

            if response.status_code >= 500:
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                if attempt < self.max_retries - 1:
                    delay = (1.0 * (2**attempt)) + random.uniform(0.1, 0.5)
                    self.sleep_fn(delay)
                    continue
                raise MercadoPublicoAPIError(
                    f"Error del servidor en API Compra Ágil V2 (HTTP {response.status_code}).",
                    http_status=response.status_code,
                    secret=ticket,
                )

            if response.status_code >= 400:
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                err_detail = _extract_v2_error(response, ticket)
                raise MercadoPublicoAPIError(
                    f"Error en API Compra Ágil V2 (HTTP {response.status_code}): {err_detail}",
                    http_status=response.status_code,
                    secret=ticket,
                )

            if not response.content or not response.text.strip():
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                raise MercadoPublicoAPIError(
                    "API Compra Ágil V2 devolvió una respuesta vacía.",
                    http_status=response.status_code,
                    secret=ticket,
                )

            try:
                data = response.json()
            except ValueError as exc:
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                raise MercadoPublicoAPIError(
                    "API Compra Ágil V2 devolvió JSON inválido.",
                    http_status=response.status_code,
                    secret=ticket,
                ) from exc

            if not isinstance(data, dict) or data.get("success") == "NOK":
                self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=True)
                errors = data.get("errors") if isinstance(data, dict) else None
                msg = errors[0].get("mensaje") if isinstance(errors, list) and errors else "Respuesta NOK"
                raise MercadoPublicoAPIError(
                    f"API Compra Ágil V2 reportó error: {redact_secrets(str(msg), [ticket])}",
                    http_status=response.status_code,
                    secret=ticket,
                )

            self.quota.record_request("v2_compra_agil", is_retry=is_retry, is_error=False)
            return data

        raise MercadoPublicoAPIError(
            f"No fue posible completar la consulta a API Compra Ágil V2: {last_exc}",
            secret=ticket,
        )

    def list_compra_agil(
        self,
        *,
        ttl_cambio_ms: int | None = None,
        cambio_desde: str | None = None,
        cambio_hasta: str | None = None,
        publicado_desde: str | None = None,
        publicado_hasta: str | None = None,
        estado: str | None = None,
        region: int | str | None = None,
        id_codigo: str | None = None,
        q: str | None = None,
        tamano_pagina: int = 50,
        numero_pagina: int = 1,
        ordenar_por: str | None = "FechaUltimaModificacion",
        is_manual: bool = False,
    ) -> dict[str, Any]:
        if ttl_cambio_ms is not None and (cambio_desde or cambio_hasta):
            raise ValueError("ttl_cambio_ms y cambio_desde/cambio_hasta son mutuamente excluyentes.")
        if id_codigo and q:
            raise ValueError("id y q son mutuamente excluyentes en API Compra Ágil V2.")

        params: dict[str, Any] = {
            "ttl_cambio_ms": ttl_cambio_ms,
            "cambio_desde": cambio_desde,
            "cambio_hasta": cambio_hasta,
            "publicado_desde": publicado_desde,
            "publicado_hasta": publicado_hasta,
            "estado": estado,
            "region": region,
            "id": id_codigo,
            "q": q,
            "tamano_pagina": max(10, min(int(tamano_pagina), 50)),
            "numero_pagina": max(1, int(numero_pagina)),
            "ordenar_por": ordenar_por,
        }
        return self._get("/v2/compra-agil", params=params, is_manual=is_manual)

    def fetch_compra_agil_detail(self, codigo: str, *, is_manual: bool = False) -> dict[str, Any]:
        return self._get(f"/v2/compra-agil/{codigo}", is_manual=is_manual)

    def test_connection(self) -> dict[str, Any]:
        start = time.perf_counter()
        data = self.list_compra_agil(
            estado="publicada",
            tamano_pagina=10,
            numero_pagina=1,
            is_manual=True,
        )
        latency_ms = round((time.perf_counter() - start) * 1000)
        payload = data.get("payload") or {}
        items = payload.get("items") or []
        pag = payload.get("paginacion") or {}
        total = pag.get("total_resultados", len(items))
        return {
            "status": "ok",
            "http_status": 200,
            "latency_ms": latency_ms,
            "sample_count": len(items),
            "message": f"Conexión exitosa. Total de Compras Ágiles publicadas informadas: {total}.",
        }


def _parse_retry_after(raw: str | None) -> int | None:
    if not raw:
        return None
    try:
        return max(1, int(raw.strip()))
    except ValueError:
        return None


def _extract_v2_error(response: httpx.Response, ticket: str) -> str:
    try:
        body = response.json()
        errors = body.get("errors") or []
        if errors and isinstance(errors, list):
            err = errors[0]
            msg = str(err.get("mensaje") or response.text)
            detalle = err.get("detalle")
            full_msg = f"{msg} ({detalle})" if detalle else msg
            return redact_secrets(full_msg, [ticket])
    except ValueError:
        pass
    return redact_secrets(response.text[:200], [ticket])
