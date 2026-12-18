from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api import market as market_api
from app.database.session import get_session_factory
from app.main import create_app
from app.models.market import PurchaseOrder, PurchaseOrderItem, ResaleQuote, Supplier
from app.models.opportunity import Buyer, Opportunity
from app.services.market.analytics import (
    calculate_resale_metrics,
    compute_market_intelligence,
)
from app.services.market.oc_sync_service import sync_purchase_orders_by_date
from app.services.mercado_publico.client_v1 import MercadoPublicoV1Client
from app.services.mercado_publico.normalizer_oc import (
    OC_DISPATCH_TYPES,
    OC_PAYMENT_TERMS,
    OC_STATUS_LABELS,
    classify_oc_lifecycle,
    normalize_oc_item,
    parse_oc_response,
)
from app.services.mercado_publico.quota import QuotaManager


@pytest.fixture()
def market_client(isolated_db):
    app = create_app()
    existing_paths = {getattr(route, "path", None) for route in app.routes}
    if "/api/market/intelligence" not in existing_paths:
        app.include_router(market_api.router, prefix="/api")
    with TestClient(app) as client:
        yield client


def _sample_oc_detail_payload(
    *,
    oc_code: str = "7112-100-SE26",
    title: str = "Adquisición de notebooks corporativos",
    status_code: int = 6,
    currency: str = "CLP",
    net: str = "1000000",
    tax: str = "190000",
    total: str = "1190000",
    forma_pago: int = 2,
    tipo_despacho: int = 7,
    buyer_code: str = "7112",
    buyer_name: str = "Ilustre Municipalidad de Rancagua",
    buyer_rut: str = "69.080.200-K",
    supplier_code: str = "SUP-01",
    supplier_rut: str = "76.111.222-3",
    supplier_name: str = "Tecnología Chile SpA",
    created_at: str = "2026-11-10T10:00:00",
    items: list[dict] | None = None,
) -> dict:
    return {
        "Cantidad": 1,
        "FechaCreacion": created_at,
        "Version": "v1",
        "Listado": [
            {
                "Codigo": oc_code,
                "Nombre": title,
                "CodigoEstado": status_code,
                "CodigoLicitacion": "7112-10-COT26",
                "Descripcion": f"Detalle {title}",
                "Tipo": "SE",
                "TipoMoneda": currency,
                "Descuentos": "0",
                "Cargos": "0",
                "TotalNeto": net,
                "PorcentajeIva": 19,
                "Impuestos": tax,
                "Total": total,
                "FormaPago": forma_pago,
                "TipoDespacho": tipo_despacho,
                "Fechas": {
                    "FechaCreacion": created_at,
                    "FechaEnvio": "2026-11-10T12:00:00",
                    "FechaAceptacion": "2026-11-11T09:00:00" if status_code in (6, 12) else None,
                    "FechaCancelacion": "2026-11-11T15:00:00" if status_code == 9 else None,
                },
                "Comprador": {
                    "CodigoOrganismo": buyer_code,
                    "NombreOrganismo": buyer_name,
                    "RutUnidad": buyer_rut,
                    "CodigoUnidad": "3120",
                    "NombreUnidad": "Departamento TI",
                    "DireccionUnidad": "Plaza de los Héroes 445",
                    "ComunaUnidad": "Rancagua",
                    "RegionUnidad": "Región del Libertador Bernardo O'Higgins",
                },
                "Proveedor": {
                    "Codigo": supplier_code,
                    "Nombre": supplier_name,
                    "Actividad": "Venta de equipos computacionales",
                    "RutSucursal": supplier_rut,
                    "Comuna": "Santiago",
                    "Region": "Región Metropolitana",
                },
                "Items": {
                    "Cantidad": len(items) if items is not None else 1,
                    "Listado": items
                    if items is not None
                    else [
                        {
                            "Correlativo": 1,
                            "CodigoCategoria": "43211500",
                            "Categoria": "Computadores",
                            "CodigoProducto": "43211503",
                            "EspecificacionComprador": "Notebook 16GB RAM SSD 512GB",
                            "EspecificacionProveedor": "Lenovo ThinkPad E14 Gen 6",
                            "Cantidad": 2,
                            "Moneda": currency,
                            "PrecioNeto": "500000",
                            "Total": "1000000",
                        }
                    ],
                },
            }
        ],
    }


def test_oc_normalizer_status_money_terms_and_currency():
    assert OC_STATUS_LABELS == {
        "4": "Enviada a proveedor",
        "5": "En proceso",
        "6": "Aceptada",
        "9": "Cancelada",
        "12": "Recepción conforme",
        "13": "Pendiente de recepcionar",
        "14": "Recepcionada parcialmente",
        "15": "Recepción conforme incompleta",
    }

    assert classify_oc_lifecycle("9") == "cancelada"
    assert classify_oc_lifecycle(9) == "cancelada"
    for code in ("4", "5", "13"):
        assert classify_oc_lifecycle(code) == "pendiente"
    for code in ("6", "12", "14", "15"):
        assert classify_oc_lifecycle(code) == "aceptada"
    assert classify_oc_lifecycle("999") == "desconocido"
    assert classify_oc_lifecycle(None) == "desconocido"

    assert OC_PAYMENT_TERMS == {
        "1": "15 días",
        "2": "30 días",
        "39": "Otra",
        "46": "50 días",
        "47": "60 días",
    }
    for dispatch_code in ("7", "9", "12", "14", "20", "21", "22"):
        assert dispatch_code in OC_DISPATCH_TYPES

    # Detalle CLP
    payload_clp = _sample_oc_detail_payload(
        forma_pago=47,
        tipo_despacho=14,
        net="1000000.50",
        tax="190000.10",
        total="1190000.60",
    )
    parsed = parse_oc_response(payload_clp, is_detail=True)
    assert len(parsed) == 1
    oc = parsed[0]
    assert oc.oc_code == "7112-100-SE26"
    assert oc.status_code == "6"
    assert oc.status_label == "Aceptada"
    assert oc.payment_terms == "60 días"
    assert oc.dispatch_type == "Retiramos de su bodega"
    assert oc.net_amount == Decimal("1000000.50")
    assert oc.tax_amount == Decimal("190000.10")
    assert oc.total_amount == Decimal("1190000.60")
    assert oc.total_amount_clp == Decimal("1190000.60")
    assert oc.region_code == 6
    assert len(oc.items) == 1
    assert oc.items[0].unit_price_net == Decimal("500000")
    assert oc.items[0].quantity == Decimal("2")
    assert oc.items[0].total_amount == Decimal("1000000")

    # Moneda extranjera USD no debe adivinar tipo de cambio
    payload_usd = _sample_oc_detail_payload(
        oc_code="7112-101-SE26",
        currency="USD",
        net="1000",
        tax="0",
        total="1000",
    )
    oc_usd = parse_oc_response(payload_usd, is_detail=True)[0]
    assert oc_usd.currency == "USD"
    assert oc_usd.total_amount == Decimal("1000")
    assert oc_usd.total_amount_clp is None

    # List item resumido
    list_item = normalize_oc_item(
        {"Codigo": "555-1-SE26", "Nombre": "Servicio soporte", "CodigoEstado": 4},
        is_detail=False,
    )
    assert list_item.oc_code == "555-1-SE26"
    assert list_item.status_label == "Enviada a proveedor"
    assert list_item.detail_fetched is False


def test_oc_sync_deduplication_and_enrichment(market_client, monkeypatch):
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append({"path": request.url.path, "params": params})
        assert request.url.path.endswith("/ordenesdecompra.json")

        if "fecha" in params:
            return httpx.Response(
                200,
                json={
                    "Cantidad": 2,
                    "Version": "v1",
                    "Listado": [
                        {"Codigo": "100-1-SE26", "Nombre": "Servicio TI 1", "CodigoEstado": 6},
                        {"Codigo": "100-2-SE26", "Nombre": "Servicio TI 2", "CodigoEstado": 9},
                    ],
                },
            )
        if params.get("codigo") == "100-1-SE26":
            return httpx.Response(
                200,
                json=_sample_oc_detail_payload(
                    oc_code="100-1-SE26",
                    title="Servicio TI 1",
                    status_code=6,
                ),
            )
        if params.get("codigo") == "100-2-SE26":
            return httpx.Response(
                200,
                json=_sample_oc_detail_payload(
                    oc_code="100-2-SE26",
                    title="Servicio TI 2",
                    status_code=9,
                ),
            )
        return httpx.Response(404, json={"Codigo": 404, "Mensaje": "No encontrado"})

    transport = httpx.MockTransport(handler)
    with get_session_factory()() as db:
        client = MercadoPublicoV1Client(QuotaManager(db), transport=transport)
        first = sync_purchase_orders_by_date(
            db,
            fecha_ddmmaaaa="17122026",
            enrich_limit=1,
            client=client,
            is_manual=True,
        )
        assert first == {
            "fecha": "17122026",
            "fetched": 2,
            "created": 2,
            "updated": 0,
            "enriched": 1,
        }

        # Segunda sincronización sobre la misma fecha: 0 creadas, sin duplicados, enriquece la pendiente
        second = sync_purchase_orders_by_date(
            db,
            fecha_ddmmaaaa="17122026",
            enrich_limit=5,
            client=client,
            is_manual=True,
        )
        assert second == {
            "fecha": "17122026",
            "fetched": 2,
            "created": 0,
            "updated": 2,
            "enriched": 1,
        }

        # Tercera sincronización: todo enriquecido, no duplica ítems ni compradores/proveedores
        third = sync_purchase_orders_by_date(
            db,
            fecha_ddmmaaaa="17122026",
            enrich_limit=5,
            client=client,
            is_manual=True,
        )
        assert third["created"] == 0
        assert third["enriched"] == 0

        assert db.scalar(select(func.count(PurchaseOrder.id))) == 2
        assert db.scalar(select(func.count(PurchaseOrderItem.id))) == 2
        assert db.scalar(select(func.count(Buyer.id))) == 1
        assert db.scalar(select(func.count(Supplier.id))) == 1

    # También probar endpoint HTTP POST /api/market/sync-oc con cliente mockeado
    monkeypatch.setattr(
        "app.services.market.oc_sync_service.MercadoPublicoV1Client",
        lambda quota: MercadoPublicoV1Client(quota, transport=transport),
    )
    resp = market_client.post(
        "/api/market/sync-oc",
        json={"fecha_ddmmaaaa": "17122026", "enrich_limit": 2},
    )
    assert resp.status_code == 200
    assert resp.json()["fetched"] == 2
    assert resp.json()["created"] == 0


def test_market_intelligence_stats_lifecycle_and_insufficient_sample(market_client):
    with get_session_factory()() as db:
        buyer_a = Buyer(name="Municipalidad de Rancagua", rut="69.080.200-K", region_code=6, region_name="O'Higgins")
        buyer_b = Buyer(name="Hospital Regional", rut="61.608.100-5", region_code=6, region_name="O'Higgins")
        sup_a = Supplier(rut="76.100.100-1", name="Proveedor Alfa SpA", code="SUP-A")
        sup_b = Supplier(rut="76.200.200-2", name="Proveedor Beta Ltda", code="SUP-B")
        db.add_all([buyer_a, buyer_b, sup_a, sup_b])
        db.flush()

        # 3 órdenes aceptadas (CLP) + 1 cancelada (9) + 1 pendiente (4) => muestra CLP válida = 4 (<5 => insufficient_sample=True)
        po1 = PurchaseOrder(
            oc_code="OC-001",
            title="Soporte TI municipal",
            status_code="6",
            status_label="Aceptada",
            buyer_id=buyer_a.id,
            buyer_name=buyer_a.name,
            buyer_rut=buyer_a.rut,
            region_code=6,
            supplier_id=sup_a.id,
            supplier_name=sup_a.name,
            supplier_rut=sup_a.rut,
            currency="CLP",
            total_amount=Decimal("1000000"),
            total_amount_clp=Decimal("1000000"),
            created_at_source=datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc),
        )
        po1.items.append(
            PurchaseOrderItem(
                correlative=1,
                buyer_spec="Notebook ThinkPad 16GB",
                supplier_spec="Notebook ThinkPad E14",
                quantity=Decimal("1"),
                total_amount=Decimal("1000000"),
            )
        )
        po1.items.append(
            PurchaseOrderItem(
                correlative=2,
                buyer_spec="Mouse inalámbrico ThinkPad",
                supplier_spec="Mouse USB",
                quantity=Decimal("1"),
                total_amount=Decimal("20000"),
            )
        )

        po2 = PurchaseOrder(
            oc_code="OC-002",
            title="Compra notebook ThinkPad",
            status_code="12",
            status_label="Recepción conforme",
            buyer_id=buyer_a.id,
            buyer_name=buyer_a.name,
            buyer_rut=buyer_a.rut,
            region_code=6,
            supplier_id=sup_a.id,
            supplier_name=sup_a.name,
            supplier_rut=sup_a.rut,
            currency="CLP",
            total_amount=Decimal("2000000"),
            total_amount_clp=Decimal("2000000"),
            created_at_source=datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc),
        )
        po3 = PurchaseOrder(
            oc_code="OC-003",
            title="Equipamiento notebook oficina",
            status_code="14",
            status_label="Recepcionada parcialmente",
            buyer_id=buyer_b.id,
            buyer_name=buyer_b.name,
            buyer_rut=buyer_b.rut,
            region_code=6,
            supplier_id=sup_b.id,
            supplier_name=sup_b.name,
            supplier_rut=sup_b.rut,
            currency="CLP",
            total_amount=Decimal("3000000"),
            total_amount_clp=Decimal("3000000"),
            created_at_source=datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc),
        )
        po4 = PurchaseOrder(
            oc_code="OC-004",
            title="Notebook gerencia",
            status_code="4",
            status_label="Enviada a proveedor",
            buyer_id=buyer_b.id,
            buyer_name=buyer_b.name,
            buyer_rut=buyer_b.rut,
            region_code=6,
            supplier_id=sup_b.id,
            supplier_name=sup_b.name,
            supplier_rut=sup_b.rut,
            currency="CLP",
            total_amount=Decimal("4000000"),
            total_amount_clp=Decimal("4000000"),
            created_at_source=datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc),
        )
        po_cancel = PurchaseOrder(
            oc_code="OC-005",
            title="Notebook anulado",
            status_code="9",
            status_label="Cancelada",
            buyer_id=buyer_a.id,
            buyer_name=buyer_a.name,
            buyer_rut=buyer_a.rut,
            region_code=6,
            supplier_id=sup_a.id,
            supplier_name=sup_a.name,
            supplier_rut=sup_a.rut,
            currency="CLP",
            total_amount=Decimal("99000000"),
            total_amount_clp=Decimal("99000000"),
            created_at_source=datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc),
        )
        db.add_all([po1, po2, po3, po4, po_cancel])
        db.commit()

        # Búsqueda por spec de ítem ("ThinkPad") no debe duplicar po1 aunque tenga 2 ítems que calzan
        spec_search = compute_market_intelligence(db, q="ThinkPad")
        assert spec_search["total_matched"] == 2
        assert spec_search["sample_size"] == 2

    # Consulta vía API excluyendo canceladas (default): 4 muestras => insufficient_sample=True
    resp = market_client.get("/api/market/intelligence", params={"q": "notebook"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_matched"] == 5
    assert data["accepted_count"] == 3
    assert data["pending_count"] == 1
    assert data["cancelled_count"] == 1
    assert data["sample_size"] == 4
    assert data["insufficient_sample"] is True
    assert data["sample_warning"] is not None
    assert Decimal(str(data["min_clp"])) == Decimal("1000000.00")
    assert Decimal(str(data["max_clp"])) == Decimal("4000000.00")
    assert Decimal(str(data["median_clp"])) == Decimal("2500000.00")
    assert Decimal(str(data["p25_clp"])) == Decimal("1750000.00")
    assert Decimal(str(data["p75_clp"])) == Decimal("3250000.00")
    assert [m["month"] for m in data["monthly_trend"]] == ["2026-10", "2026-11"]
    assert len(data["top_buyers"]) == 2
    assert len(data["top_suppliers"]) == 2

    # Agregamos 1 quinta orden aceptada para alcanzar >= 5 muestras
    with get_session_factory()() as db:
        po6 = PurchaseOrder(
            oc_code="OC-006",
            title="Notebook área técnica",
            status_code="6",
            status_label="Aceptada",
            region_code=6,
            currency="CLP",
            total_amount=Decimal("5000000"),
            total_amount_clp=Decimal("5000000"),
            created_at_source=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
        )
        db.add(po6)
        db.commit()

    resp5 = market_client.get("/api/market/intelligence", params={"q": "notebook"})
    assert resp5.status_code == 200
    d5 = resp5.json()
    assert d5["sample_size"] == 5
    assert d5["insufficient_sample"] is False
    assert d5["sample_warning"] is None
    assert Decimal(str(d5["p25_clp"])) == Decimal("2000000.00")
    assert Decimal(str(d5["median_clp"])) == Decimal("3000000.00")
    assert Decimal(str(d5["p75_clp"])) == Decimal("4000000.00")

    # Con include_cancelled=True incluye la OC-005 de 99M
    resp_inc = market_client.get(
        "/api/market/intelligence",
        params={"q": "notebook", "include_cancelled": "true"},
    )
    assert resp_inc.status_code == 200
    assert resp_inc.json()["sample_size"] == 6
    assert Decimal(str(resp_inc.json()["max_clp"])) == Decimal("99000000.00")


def test_buyers_watch_and_suppliers_aggregation(market_client):
    with get_session_factory()() as db:
        b1 = Buyer(
            organism_code="B-01",
            rut="69.000.001-1",
            name="Servicio de Salud O'Higgins",
            region_code=6,
            region_name="O'Higgins",
            commune="Rancagua",
        )
        b2 = Buyer(
            organism_code="B-02",
            rut="69.000.002-2",
            name="Municipalidad de Santiago",
            region_code=13,
            region_name="Metropolitana",
            commune="Santiago",
        )
        s1 = Supplier(
            code="S-01",
            rut="76.555.444-3",
            name="Soluciones Digitales SpA",
            activity="Desarrollo de software",
            region_name="Metropolitana",
        )
        db.add_all([b1, b2, s1])
        db.flush()

        opp = Opportunity(
            source="mercado_publico",
            mechanism="compra_agil",
            external_code="B1-OPP-1",
            title="Portal web salud",
            status_code="publicada",
            buyer_id=b1.id,
            buyer_name=b1.name,
            region_code=6,
            official_url="https://buscador.mercadopublico.cl/ficha?code=B1-OPP-1",
        )
        po1 = PurchaseOrder(
            oc_code="OC-B1-1",
            title="Desarrollo módulo clínico",
            status_code="6",
            buyer_id=b1.id,
            buyer_name=b1.name,
            supplier_id=s1.id,
            supplier_name=s1.name,
            currency="CLP",
            total_amount=Decimal("2500000"),
            total_amount_clp=Decimal("2500000"),
        )
        po2 = PurchaseOrder(
            oc_code="OC-B2-1",
            title="Mantención sistema",
            status_code="12",
            buyer_id=b2.id,
            buyer_name=b2.name,
            supplier_id=s1.id,
            supplier_name=s1.name,
            currency="CLP",
            total_amount=Decimal("1500000"),
            total_amount_clp=Decimal("1500000"),
        )
        po_cancel = PurchaseOrder(
            oc_code="OC-B1-CANCEL",
            title="OC cancelada",
            status_code="9",
            buyer_id=b1.id,
            buyer_name=b1.name,
            supplier_id=s1.id,
            supplier_name=s1.name,
            currency="CLP",
            total_amount=Decimal("9000000"),
            total_amount_clp=Decimal("9000000"),
        )
        db.add_all([opp, po1, po2, po_cancel])
        db.commit()
        b1_id, s1_id = b1.id, s1.id

    # Toggle watch ON
    w_on = market_client.post(f"/api/market/buyers/{b1_id}/watch")
    assert w_on.status_code == 200
    assert w_on.json()["is_watched"] is True

    # Filtrar watched_only + region_code
    buyers_watched = market_client.get(
        "/api/market/buyers",
        params={"watched_only": "true", "region_code": 6},
    )
    assert buyers_watched.status_code == 200
    assert len(buyers_watched.json()) == 1
    assert buyers_watched.json()[0]["id"] == b1_id
    assert buyers_watched.json()[0]["opportunities_count"] == 1
    assert Decimal(str(buyers_watched.json()[0]["total_amount_clp"])) == Decimal("2500000.00")

    # Detalle comprador
    b_detail = market_client.get(f"/api/market/buyers/{b1_id}")
    assert b_detail.status_code == 200
    assert len(b_detail.json()["recent_opportunities"]) == 1
    assert len(b_detail.json()["recent_orders"]) == 2
    assert len(b_detail.json()["top_suppliers"]) == 1

    # Toggle watch OFF
    w_off = market_client.post(f"/api/market/buyers/{b1_id}/watch")
    assert w_off.status_code == 200
    assert w_off.json()["is_watched"] is False

    # Proveedores agregados (excluye OC cancelada del monto total)
    sups = market_client.get("/api/market/suppliers", params={"q": "Soluciones"})
    assert sups.status_code == 200
    assert len(sups.json()) == 1
    sup_row = sups.json()[0]
    assert sup_row["id"] == s1_id
    assert sup_row["purchase_orders_count"] == 3
    assert sup_row["accepted_orders_count"] == 2
    assert sup_row["cancelled_orders_count"] == 1
    assert sup_row["distinct_buyers_count"] == 2
    assert Decimal(str(sup_row["total_amount_clp"])) == Decimal("4000000.00")

    sup_detail = market_client.get(f"/api/market/suppliers/{s1_id}")
    assert sup_detail.status_code == 200
    assert len(sup_detail.json()["top_buyers"]) == 2


def test_resale_quotes_crud_and_calculations(market_client):
    # Cálculo sin crédito confirmado y pago comprador a 45 días -> capital completo + riesgo alto
    metrics_upfront = calculate_resale_metrics(
        {
            "quantity": 2,
            "unit_cost_clp": Decimal("500000"),
            "includes_vat": True,
            "has_stock": True,
            "shipping_cost_clp": Decimal("20000"),
            "installation_cost_clp": Decimal("30000"),
            "warranty_cost_clp": Decimal("0"),
            "target_margin_pct": Decimal("25"),
            "supplier_payment_days": 0,
            "buyer_payment_days": 45,
            "confirmed_credit": False,
        }
    )
    assert metrics_upfront["total_cost_clp"] == Decimal("1050000.00")
    assert metrics_upfront["minimum_sale_price_clp"] == Decimal("1050000.00")
    assert metrics_upfront["suggested_offer_clp"] == Decimal("1312500.00")
    assert metrics_upfront["estimated_profit_clp"] == Decimal("262500.00")
    assert metrics_upfront["max_working_capital_clp"] == Decimal("1050000.00")
    assert metrics_upfront["financing_days"] == 45
    assert metrics_upfront["risk_label"] == "alto"

    # Cálculo con crédito confirmado >= días comprador + stock -> capital trabajo 0 y riesgo bajo
    metrics_credit = calculate_resale_metrics(
        {
            "quantity": 1,
            "unit_cost_clp": Decimal("100000"),
            "includes_vat": False,  # +19% IVA => 119.000
            "has_stock": True,
            "shipping_cost_clp": Decimal("1000"),
            "target_margin_pct": Decimal("20"),
            "supplier_payment_days": 45,
            "buyer_payment_days": 30,
            "confirmed_credit": True,
        }
    )
    assert metrics_credit["merchandise_cost_clp"] == Decimal("119000.00")
    assert metrics_credit["total_cost_clp"] == Decimal("120000.00")
    assert metrics_credit["suggested_offer_clp"] == Decimal("144000.00")
    assert metrics_credit["estimated_profit_clp"] == Decimal("24000.00")
    assert metrics_credit["max_working_capital_clp"] == Decimal("0.00")
    assert metrics_credit["financing_days"] == 0
    assert metrics_credit["risk_label"] == "bajo"

    # CRUD HTTP /api/market/resale-quotes
    create_resp = market_client.post(
        "/api/market/resale-quotes",
        json={
            "product_name": "Switch Cisco 24P",
            "brand": "Cisco",
            "model": "CBS250-24T",
            "sku": "CBS250-24T-4G",
            "quantity": 2,
            "distributor": "Ingram Micro",
            "unit_cost_clp": "400000",
            "includes_vat": True,
            "has_stock": True,
            "shipping_cost_clp": "15000",
            "installation_cost_clp": "25000",
            "warranty_cost_clp": "10000",
            "target_margin_pct": "20",
            "supplier_payment_days": 30,
            "buyer_payment_days": 30,
            "confirmed_credit": True,
        },
    )
    assert create_resp.status_code == 200
    created = create_resp.json()
    quote_id = created["id"]
    assert Decimal(str(created["metrics"]["total_cost_clp"])) == Decimal("850000.00")
    assert Decimal(str(created["metrics"]["suggested_offer_clp"])) == Decimal("1020000.00")
    assert Decimal(str(created["metrics"]["max_working_capital_clp"])) == Decimal("0.00")
    assert created["metrics"]["risk_label"] == "bajo"

    list_resp = market_client.get("/api/market/resale-quotes")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["id"] == quote_id

    del_resp = market_client.delete(f"/api/market/resale-quotes/{quote_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    list_after = market_client.get("/api/market/resale-quotes")
    assert list_after.status_code == 200
    assert list_after.json() == []
