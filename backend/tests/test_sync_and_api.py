from __future__ import annotations

import httpx

from app.database.session import get_session_factory
from app.models.opportunity import Opportunity, OpportunityVersion
from app.services.mercado_publico.client_v1 import MercadoPublicoV1Client
from app.services.mercado_publico.client_v2 import CompraAgilV2Client
from app.services.mercado_publico.quota import QuotaManager
from app.services.synchronization.sync_service import SyncService
from tests.conftest import load_fixture


def test_sync_deduplicates_tracks_closing_change_and_searches_fts(api_client):
    ca_list = load_fixture("compra_agil_list.json")
    ca_detail = load_fixture("compra_agil_detail.json")
    lic_detail = load_fixture("licitacion_detail.json")

    ca_detail_modified = load_fixture("compra_agil_detail.json")
    ca_detail_modified["payload"]["fechas"]["fecha_cierre"] = "2026-12-21T18:00:00Z"

    calls = {"ca_detail_count": 0}

    def v2_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v2/compra-agil":
            return httpx.Response(200, json=ca_list)
        if req.url.path.endswith("1057539-228-COT26"):
            calls["ca_detail_count"] += 1
            payload = ca_detail if calls["ca_detail_count"] == 1 else ca_detail_modified
            return httpx.Response(200, json=payload)
        return httpx.Response(200, json=ca_detail)

    def v1_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=lic_detail)

    with get_session_factory()() as db:
        quota = QuotaManager(db)
        v1 = MercadoPublicoV1Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v1_handler))
        v2 = CompraAgilV2Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v2_handler))
        service = SyncService(db, v1_client=v1, v2_client=v2)

        run1 = service.run_sync(source="all", max_pages=1, enrich_limit=2)
        assert run1.status == "success"
        assert run1.records_created == 3

        # Re-ejecutar sin duplicar y detectando cambio en fecha de cierre al enriquecer manualmente
        run2 = service.run_sync(source="all", max_pages=1, enrich_limit=0)
        assert run2.records_created == 0
        assert db.query(Opportunity).count() == 3

        opp = db.query(Opportunity).filter_by(external_code="1057539-228-COT26").one()
        service.enrich_single_opportunity(opp)
        versions = db.query(OpportunityVersion).filter_by(opportunity_id=opp.id).all()
        assert len(versions) >= 1
        assert any("Modificación de fecha de cierre" in v.change_summary for v in versions)

    # Verificar endpoints REST con búsqueda FTS5 y dashboard real
    search_resp = api_client.get("/api/opportunities", params={"q": "institucional"})
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["external_code"] == "1057539-228-COT26"

    dash = api_client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert kpis["total_opportunities"] == 3
    assert kpis["second_call_active"] == 1


def test_profile_get_and_update(api_client):
    resp = api_client.get("/api/profile")
    assert resp.status_code == 200
    profile = resp.json()
    assert profile["commune"] == "Rancagua"
    assert profile["tax_regime"] == "segunda_categoria"
    assert len(profile["tax_activities"]) == 3

    profile["hourly_rate_target_clp"] = 30000
    profile["has_emt_classification"] = True
    put_resp = api_client.put("/api/profile", json=profile)
    assert put_resp.status_code == 200
    assert float(put_resp.json()["hourly_rate_target_clp"]) == 30000.0
    assert put_resp.json()["has_emt_classification"] is True
