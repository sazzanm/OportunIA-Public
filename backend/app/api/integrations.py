from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.schemas.api import ConnectionDiagnosticOut, TestConnectionOut
from app.services.mercado_publico.client_v1 import MercadoPublicoV1Client
from app.services.mercado_publico.client_v2 import CompraAgilV2Client
from app.services.mercado_publico.errors import (
    MercadoPublicoAPIError,
    RateLimitError,
    TicketInvalidError,
    TicketMissingError,
)
from app.services.mercado_publico.quota import QuotaManager

router = APIRouter(prefix="/integrations", tags=["integrations"])


def _run_probe(api_key_name: str, label: str, fn) -> ConnectionDiagnosticOut:
    try:
        res = fn()
        return ConnectionDiagnosticOut(
            api_key_name=api_key_name,
            label=label,
            status=str(res.get("status", "ok")),
            http_status=res.get("http_status"),
            latency_ms=res.get("latency_ms"),
            sample_count=res.get("sample_count"),
            message=str(res.get("message", "Conexión verificada.")),
        )
    except TicketMissingError as exc:
        return ConnectionDiagnosticOut(
            api_key_name=api_key_name,
            label=label,
            status="missing_ticket",
            http_status=None,
            latency_ms=None,
            sample_count=None,
            message=exc.message,
        )
    except TicketInvalidError as exc:
        return ConnectionDiagnosticOut(
            api_key_name=api_key_name,
            label=label,
            status="invalid_ticket",
            http_status=exc.http_status,
            latency_ms=None,
            sample_count=None,
            message=exc.message,
        )
    except RateLimitError as exc:
        return ConnectionDiagnosticOut(
            api_key_name=api_key_name,
            label=label,
            status="rate_limited",
            http_status=429,
            latency_ms=None,
            sample_count=None,
            message=exc.message,
        )
    except MercadoPublicoAPIError as exc:
        return ConnectionDiagnosticOut(
            api_key_name=api_key_name,
            label=label,
            status="error",
            http_status=exc.http_status,
            latency_ms=None,
            sample_count=None,
            message=exc.message,
        )


@router.post("/test-connection", response_model=TestConnectionOut)
def test_connection(db: Session = Depends(get_db)) -> TestConnectionOut:
    settings = get_settings()
    quota = QuotaManager(db)
    v1 = MercadoPublicoV1Client(quota)
    v2 = CompraAgilV2Client(quota)

    today_ddmmaaaa = datetime.now(ZoneInfo(settings.app_timezone)).strftime("%d%m%Y")
    results = [
        _run_probe("v2_compra_agil", "API V2 — Compra Ágil", v2.test_connection),
        _run_probe("v1_licitaciones", "API V1 — Licitaciones", v1.test_licitaciones_connection),
        _run_probe(
            "v1_oc",
            "API V1 — Órdenes de Compra",
            lambda: v1.test_ordenes_connection(today_ddmmaaaa),
        ),
    ]

    return TestConnectionOut(
        ticket_configured=bool(settings.get_ticket_status()["configured"]),
        results=results,
        quota_summary=quota.get_summary(),
    )
