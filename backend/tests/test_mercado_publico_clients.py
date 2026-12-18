from __future__ import annotations

import httpx
import pytest

from app.database.session import get_session_factory
from app.services.mercado_publico.client_v1 import MercadoPublicoV1Client
from app.services.mercado_publico.client_v2 import CompraAgilV2Client
from app.services.mercado_publico.errors import RateLimitError, TicketInvalidError
from app.services.mercado_publico.normalizer import (
    normalize_compra_agil_item,
    normalize_licitacion_item,
)
from app.services.mercado_publico.quota import QuotaManager
from tests.conftest import load_fixture


def test_v1_detects_http_203_invalid_ticket(isolated_db):
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(203, json={"Codigo": 203, "Mensaje": "Ticket no válido."})
    )
    with get_session_factory()() as db:
        quota = QuotaManager(db)
        client = MercadoPublicoV1Client(quota, ticket="BAD-TICKET", transport=transport, max_retries=1)
        with pytest.raises(TicketInvalidError):
            client.fetch_licitaciones_activas(is_manual=True)


def test_v2_detects_429_and_suspends_quota(isolated_db):
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            429,
            headers={"Retry-After": "120"},
            json={
                "success": "NOK",
                "trace": None,
                "payload": None,
                "errors": [{"codigo": "429", "mensaje": "Límite diario"}],
            },
        )
    )
    with get_session_factory()() as db:
        quota = QuotaManager(db)
        client = CompraAgilV2Client(quota, ticket="TEST-1234", transport=transport, max_retries=1)
        with pytest.raises(RateLimitError):
            client.list_compra_agil(is_manual=True)

        summary = quota.get_summary()
        assert summary["is_any_suspended"] is True
        assert summary["requests_used"] == 1

        # Segunda llamada queda bloqueada sin tocar red
        with pytest.raises(RateLimitError):
            client.list_compra_agil(is_manual=True)


def test_normalize_compra_agil_preserves_unknown_call_and_oc_id():
    list_data = load_fixture("compra_agil_list.json")["payload"]["items"]
    first = normalize_compra_agil_item(list_data[0], is_detail=False)
    second = normalize_compra_agil_item(list_data[1], is_detail=False)

    assert first.call_number == 2
    assert first.official_url == "https://buscador.mercadopublico.cl/ficha?code=1057539-228-COT26"
    assert second.call_number is None  # Nunca inferido
    assert second.budget_amount_clp is None

    detail_data = load_fixture("compra_agil_detail.json")["payload"]
    detail_norm = normalize_compra_agil_item(detail_data, is_detail=True)
    assert detail_norm.related_oc_id == 987654
    assert detail_norm.related_oc_code is None
    assert len(detail_norm.items) == 1
    assert len(detail_norm.documents) == 1


def test_normalize_licitacion_detail_extracts_items_and_url():
    raw = load_fixture("licitacion_detail.json")["Listado"][0]
    norm = normalize_licitacion_item(raw, is_detail=True)

    assert norm.external_code == "2214-45-L126"
    assert norm.region_code == 6
    assert norm.budget_amount_clp == 3200000
    assert norm.official_url.endswith("idlicitacion=2214-45-L126")
    assert len(norm.items) == 1
