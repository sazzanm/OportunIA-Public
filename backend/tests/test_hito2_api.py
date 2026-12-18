from __future__ import annotations

import importlib.util
import json
import sys
import threading
import time
import types
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.database.session import get_session_factory
from app.main import create_app
from app.models.intelligence import (
    FinancialEstimate,
    KeywordCategory,
    OpportunityEvidence,
    OpportunityScore,
)
from app.models.opportunity import Opportunity
from app.models.sync import SyncRun
from app.services.mercado_publico.normalizer import NormalizedOpportunity
from app.services.synchronization import sync_service


def _create_sample_opportunity(
    db,
    *,
    code: str,
    title: str,
    budget_clp: Decimal | None = Decimal("1500000"),
    status_code: str = "publicada",
    mechanism: str = "compra_agil",
) -> Opportunity:
    opp = Opportunity(
        source="mercado_publico",
        mechanism=mechanism,
        external_code=code,
        process_type="COT",
        title=title,
        description=f"Descripción de {title}",
        status_code=status_code,
        status_label="Publicada",
        buyer_name="Servicio de Salud Test",
        region_code=6,
        region_name="O'Higgins",
        commune="Rancagua",
        published_at=datetime.now(timezone.utc) - timedelta(hours=5),
        closing_at=datetime.now(timezone.utc) + timedelta(days=3),
        budget_amount=budget_clp,
        budget_amount_clp=budget_clp,
        budget_visible=budget_clp is not None,
        official_url=f"https://www.mercadopublico.cl/test/{code}",
        detail_fetched=True,
        content_hash=f"hash-{code}",
    )
    db.add(opp)
    db.flush()
    return opp


def _attach_score(
    db,
    opp: Opportunity,
    *,
    total_score: float,
    capital_status: str = "verde",
    capital_zero_eligible: bool = True,
    priority_tier: str = "alta",
    primary_category: str = "desarrollo_software",
    has_hard_blocker: bool = False,
    eligibility_status: str = "elegible",
    modality: str = "remoto",
) -> OpportunityScore:
    score = OpportunityScore(
        opportunity_id=opp.id,
        relevance_score=total_score,
        technical_score=22.0,
        financial_score=23.0,
        admin_tax_score=18.0,
        individual_score=9.0,
        profitability_score=8.0,
        location_score=5.0,
        time_score=4.0,
        total_score=total_score,
        priority_tier=priority_tier,
        acquisition_type="servicio",
        modality=modality,
        categories_json=json.dumps([primary_category]),
        primary_category=primary_category,
        eligibility_status=eligibility_status,
        eligibility_flags_json="[]",
        has_hard_blocker=has_hard_blocker,
        capital_status=capital_status,
        capital_zero_eligible=capital_zero_eligible,
        estimated_capital_required_clp=Decimal("0") if capital_zero_eligible else Decimal("600000"),
        estimated_profit_min_clp=Decimal("600000"),
        estimated_profit_likely_clp=Decimal("900000"),
        estimated_profit_max_clp=Decimal("1200000"),
        estimated_hours_likely=30.0,
        information_quality_score=85.0,
        analysis_confidence=0.85,
        explanation_summary=f"Resumen técnico para {opp.title}",
        matched_signals_json=json.dumps(["desarrollo de software"]),
        blockers_json="[]" if not has_hard_blocker else json.dumps(["Exclusión detectada"]),
        warnings_json="[]",
    )
    db.add(score)
    db.flush()
    return score


def _ensure_orchestrator_for_api_test(monkeypatch) -> bool:
    """Usa el orchestrator real si existe; si Subagent A aún no lo crea, provee un stub temporal."""
    if importlib.util.find_spec("app.services.intelligence.orchestrator") is not None:
        return True

    fake_pkg = types.ModuleType("app.services.intelligence")
    fake_mod = types.ModuleType("app.services.intelligence.orchestrator")

    def analyze_opportunities(db, opportunity_ids=None, batch_size=500):
        q = db.query(Opportunity)
        if opportunity_ids is not None:
            q = q.filter(Opportunity.id.in_(opportunity_ids))
        opps = q.all()
        relevant = 0
        capital_zero = 0
        for opp in opps:
            sc = db.get(OpportunityScore, opp.id)
            if sc is None:
                sc = _attach_score(db, opp, total_score=72.0)
            if sc.priority_tier != "poco_relevante" and not sc.has_hard_blocker:
                relevant += 1
            if sc.capital_zero_eligible:
                capital_zero += 1
        db.commit()
        return {"analyzed": len(opps), "relevant": relevant, "capital_zero": capital_zero}

    def analyze_single_opportunity(db, opp, *, commit=True):
        sc = db.get(OpportunityScore, opp.id)
        if sc is None:
            sc = _attach_score(db, opp, total_score=75.0)
        if commit:
            db.commit()
            db.refresh(sc)
        return sc

    def recalculate_with_manual_finance(db, opp, estimate):
        direct_costs = (
            (estimate.materials_cost_clp or Decimal("0"))
            + (estimate.merchandise_cost_clp or Decimal("0"))
            + (estimate.licenses_cost_clp or Decimal("0"))
            + (estimate.tools_cost_clp or Decimal("0"))
            + (estimate.transport_cost_clp or Decimal("0"))
        )
        offer = estimate.proposed_offer_clp or opp.budget_amount_clp or Decimal("1000000")
        estimate.direct_costs_clp = direct_costs
        estimate.gross_income_clp = offer
        estimate.estimated_profit_clp = offer - direct_costs
        estimate.max_working_capital_clp = direct_costs
        estimate.is_incomplete = False
        sc = db.get(OpportunityScore, opp.id)
        if sc is None:
            sc = _attach_score(db, opp, total_score=70.0)
        sc.estimated_capital_required_clp = direct_costs
        sc.capital_zero_eligible = direct_costs == Decimal("0")
        sc.capital_status = "verde" if direct_costs == Decimal("0") else "rojo"
        sc.estimated_profit_likely_clp = estimate.estimated_profit_clp
        db.commit()
        return sc

    def simulate_scenarios(db):
        return [
            {
                "scenario_key": "actual",
                "name": "Situación actual",
                "compatible_count": 2,
                "capital_zero_count": 1,
                "delta_compatible": 0,
                "delta_capital_zero": 0,
            },
            {
                "scenario_key": "primera_categoria_factura",
                "name": "Con Primera Categoría / Factura",
                "compatible_count": 3,
                "capital_zero_count": 1,
                "delta_compatible": 1,
                "delta_capital_zero": 0,
            },
        ]

    fake_mod.analyze_opportunities = analyze_opportunities
    fake_mod.analyze_single_opportunity = analyze_single_opportunity
    fake_mod.recalculate_with_manual_finance = recalculate_with_manual_finance
    fake_mod.simulate_scenarios = simulate_scenarios

    monkeypatch.setitem(sys.modules, "app.services.intelligence", fake_pkg)
    monkeypatch.setitem(sys.modules, "app.services.intelligence.orchestrator", fake_mod)
    return False


def test_sync_run_background_returns_immediately_and_cleans_stale_runs(api_client, monkeypatch):
    started_event = threading.Event()
    release_event = threading.Event()

    def fake_execute(run_id, source, trigger, max_pages, enrich_limit, region):
        started_event.set()
        release_event.wait(timeout=3.0)
        try:
            with get_session_factory()() as bg_db:
                run = bg_db.get(SyncRun, run_id)
                if run is not None:
                    run.status = "success"
                    run.stage = "completed"
                    run.progress_message = "Completada en test."
                    run.finished_at = datetime.now(timezone.utc)
                    bg_db.commit()
        finally:
            if sync_service._SYNC_RUN_LOCK.locked():
                sync_service._SYNC_RUN_LOCK.release()

    monkeypatch.setattr(sync_service, "_execute_sync_run", fake_execute)

    t0 = time.perf_counter()
    resp = api_client.post(
        "/api/sync/run",
        json={"source": "all", "max_pages": 1, "enrich_limit": 0},
    )
    elapsed = time.perf_counter() - t0

    assert resp.status_code == 200
    assert elapsed < 1.0
    data = resp.json()
    assert data["status"] == "running"
    assert data["stage"] == "starting"

    assert started_event.wait(timeout=2.0)

    conflict = api_client.post(
        "/api/sync/run",
        json={"source": "all", "max_pages": 1, "enrich_limit": 0},
    )
    assert conflict.status_code == 409

    status_active = api_client.get("/api/sync/status").json()
    assert status_active["active_run"] is not None
    assert status_active["active_run"]["id"] == data["id"]

    release_event.set()
    for _ in range(40):
        st = api_client.get("/api/sync/status").json()
        if st["active_run"] is None:
            break
        time.sleep(0.05)

    st_done = api_client.get("/api/sync/status").json()
    assert st_done["active_run"] is None
    assert st_done["recent_runs"][0]["status"] == "success"

    # Verificar limpieza de SyncRun huérfano en lifespan de arranque
    with get_session_factory()() as db:
        stale = SyncRun(
            source="all",
            trigger="manual",
            status="running",
            stage="compra_agil",
            progress_message="Colgada...",
        )
        db.add(stale)
        db.commit()
        stale_id = stale.id

    with TestClient(create_app()) as restarted_client:
        st_after_restart = restarted_client.get("/api/sync/status").json()
        assert st_after_restart["active_run"] is None

    with get_session_factory()() as db:
        reloaded = db.get(SyncRun, stale_id)
        assert reloaded is not None
        assert reloaded.status == "interrupted"
        assert reloaded.progress_message == "Interrumpida por reinicio del servidor."


def test_sync_skips_fts_rewrite_when_content_hash_unchanged(isolated_db, monkeypatch):
    fts_calls = {"count": 0}
    orig_fts = sync_service.upsert_opportunity_fts

    def spy_fts(db, opp):
        fts_calls["count"] += 1
        return orig_fts(db, opp)

    monkeypatch.setattr(sync_service, "upsert_opportunity_fts", spy_fts)

    norm = NormalizedOpportunity(
        source="mercado_publico",
        mechanism="compra_agil",
        external_code="1057539-999-COT26",
        title="Desarrollo de sistema web institucional",
        status_code="publicada",
        official_url="https://www.mercadopublico.cl/test/999",
        detail_fetched=False,
        raw_json='{"codigo":"1057539-999-COT26"}',
        content_hash="abc123identicalhash",
    )

    with get_session_factory()() as db:
        svc = sync_service.SyncService(db)
        opp1, created1, updated1 = svc.upsert_normalized_opportunity(norm)
        db.commit()
        assert created1 is True
        assert updated1 is False
        assert fts_calls["count"] == 1

        opp2, created2, updated2 = svc.upsert_normalized_opportunity(norm)
        db.commit()
        assert opp2.id == opp1.id
        assert created2 is False
        assert updated2 is False
        assert fts_calls["count"] == 1


def test_keywords_crud_exclusions_and_export_import(api_client):
    cats_resp = api_client.get("/api/keywords/categories")
    assert cats_resp.status_code == 200
    cats = cats_resp.json()
    assert len(cats) == 12
    dev_cat = next(c for c in cats if c["slug"] == "desarrollo_software")

    # Crear keyword
    create_kw = api_client.post(
        "/api/keywords",
        json={
            "category_id": dev_cat["id"],
            "term": "FastAPI Avanzado",
            "concept_group": "frameworks",
            "match_mode": "word",
            "weight": 1.6,
            "is_active": True,
        },
    )
    assert create_kw.status_code == 200
    kw = create_kw.json()
    assert kw["normalized_term"] == "fastapi avanzado"

    # Actualizar keyword
    upd_kw = api_client.put(
        f"/api/keywords/{kw['id']}",
        json={"weight": 2.0, "is_active": False},
    )
    assert upd_kw.status_code == 200
    assert upd_kw.json()["weight"] == 2.0
    assert upd_kw.json()["is_active"] is False

    # Eliminar keyword
    del_kw = api_client.delete(f"/api/keywords/{kw['id']}")
    assert del_kw.status_code == 200
    assert del_kw.json()["deleted"] is True

    # Exclusiones CRUD
    excl_list = api_client.get("/api/keywords/exclusions")
    assert excl_list.status_code == 200
    assert len(excl_list.json()) > 0

    create_excl = api_client.post(
        "/api/keywords/exclusions",
        json={
            "term": "mantención de piscinas",
            "reason": "Fuera de rubro TI",
            "is_contextual": True,
            "override_categories": ["desarrollo_software"],
        },
    )
    assert create_excl.status_code == 200
    excl = create_excl.json()
    assert excl["normalized_term"] == "mantencion de piscinas"

    upd_excl = api_client.put(
        f"/api/keywords/exclusions/{excl['id']}",
        json={"is_active": False},
    )
    assert upd_excl.status_code == 200
    assert upd_excl.json()["is_active"] is False

    del_excl = api_client.delete(f"/api/keywords/exclusions/{excl['id']}")
    assert del_excl.status_code == 200

    # Export & Import
    exported = api_client.get("/api/keywords/export")
    assert exported.status_code == 200
    export_payload = exported.json()
    assert len(export_payload["categories"]) == 12

    import_payload = {
        "version": "1.0",
        "categories": [
            {
                "slug": "desarrollo_software",
                "keywords": [
                    {
                        "term": "arquitectura hexagonal",
                        "concept_group": "arquitectura_sw",
                        "match_mode": "word",
                        "weight": 1.4,
                        "is_active": True,
                    }
                ],
            }
        ],
        "exclusions": [
            {
                "term": "fumigacion urbana",
                "reason": "Control de plagas",
                "is_contextual": True,
                "override_categories": ["desarrollo_software"],
                "is_active": True,
            }
        ],
    }
    imported = api_client.post("/api/keywords/import", json=import_payload)
    assert imported.status_code == 200
    imp_data = imported.json()
    assert imp_data["keywords_created"] == 1
    assert imp_data["exclusions_created"] == 1


def test_favorites_notes_and_saved_searches(api_client):
    with get_session_factory()() as db:
        opp = _create_sample_opportunity(
            db,
            code="FAV-001",
            title="Desarrollo de portal web municipal",
        )
        _attach_score(db, opp, total_score=84.5)
        db.commit()
        opp_id = opp.id

    # Toggle favorito ON
    tog_on = api_client.post(f"/api/favorites/{opp_id}/toggle")
    assert tog_on.status_code == 200
    assert tog_on.json() == {"opportunity_id": opp_id, "is_favorite": True}

    # Crear 2 notas personales
    n1 = api_client.post(f"/api/opportunities/{opp_id}/notes", json={"content": "Revisar bases técnicas"})
    n2 = api_client.post(f"/api/opportunities/{opp_id}/notes", json={"content": "Cotizar antes del viernes"})
    assert n1.status_code == 200
    assert n2.status_code == 200

    notes = api_client.get(f"/api/opportunities/{opp_id}/notes")
    assert notes.status_code == 200
    assert len(notes.json()) == 2

    # Listar favoritos con score y conteo de notas
    favs = api_client.get("/api/favorites")
    assert favs.status_code == 200
    fav_items = favs.json()
    assert len(fav_items) == 1
    assert fav_items[0]["opportunity_id"] == opp_id
    assert fav_items[0]["note_count"] == 2
    assert fav_items[0]["analysis"]["score"] == 84.5

    # Eliminar nota y toggle OFF
    del_note = api_client.delete(f"/api/opportunities/{opp_id}/notes/{n1.json()['id']}")
    assert del_note.status_code == 200

    tog_off = api_client.post(f"/api/favorites/{opp_id}/toggle")
    assert tog_off.status_code == 200
    assert tog_off.json() == {"opportunity_id": opp_id, "is_favorite": False}
    assert api_client.get("/api/favorites").json() == []

    # Búsquedas guardadas CRUD
    saved_create = api_client.post(
        "/api/saved-searches",
        json={"name": "Capital $0 Remoto", "filters": {"capital_zero_only": True, "modality": "remoto"}},
    )
    assert saved_create.status_code == 200
    saved = saved_create.json()
    assert saved["filters"]["capital_zero_only"] is True

    saved_list = api_client.get("/api/saved-searches")
    assert saved_list.status_code == 200
    assert len(saved_list.json()) == 1

    saved_del = api_client.delete(f"/api/saved-searches/{saved['id']}")
    assert saved_del.status_code == 200
    assert api_client.get("/api/saved-searches").json() == []


def test_opportunities_filters_detail_and_dashboard_summary(api_client):
    with get_session_factory()() as db:
        opp1 = _create_sample_opportunity(db, code="OPP-CAP0", title="Software a medida API REST")
        _attach_score(
            db,
            opp1,
            total_score=88.0,
            capital_status="verde",
            capital_zero_eligible=True,
            priority_tier="prioritaria",
            primary_category="desarrollo_software",
            modality="remoto",
        )
        db.add(
            OpportunityEvidence(
                opportunity_id=opp1.id,
                evidence_type="keyword",
                source_field="title",
                snippet="Software a medida",
                rule_code="KW_DEV",
                impact="positive",
            )
        )

        opp2 = _create_sample_opportunity(db, code="OPP-AMARILLO", title="Instalación de redes escolares")
        _attach_score(
            db,
            opp2,
            total_score=58.0,
            capital_status="amarillo",
            capital_zero_eligible=False,
            priority_tier="relevante",
            primary_category="redes",
            modality="presencial",
        )

        opp3 = _create_sample_opportunity(db, code="OPP-IRR", title="Suministro de artículos de aseo")
        _attach_score(
            db,
            opp3,
            total_score=5.0,
            capital_status="rojo",
            capital_zero_eligible=False,
            priority_tier="poco_relevante",
            primary_category=None,
            has_hard_blocker=True,
            eligibility_status="no_elegible",
            modality="desconocido",
        )
        db.commit()
        opp1_id = opp1.id

    # Filtro capital_zero_only=true
    cap0 = api_client.get("/api/opportunities", params={"capital_zero_only": "true"})
    assert cap0.status_code == 200
    assert cap0.json()["total"] == 1
    assert cap0.json()["items"][0]["external_code"] == "OPP-CAP0"
    assert cap0.json()["items"][0]["analysis"]["capital_zero_eligible"] is True

    # Filtro hide_irrelevant=true y sort_by=score_desc
    filtered = api_client.get(
        "/api/opportunities",
        params={"hide_irrelevant": "true", "sort_by": "score_desc"},
    )
    assert filtered.status_code == 200
    codes = [item["external_code"] for item in filtered.json()["items"]]
    assert codes == ["OPP-CAP0", "OPP-AMARILLO"]

    # Detalle enriquecido
    detail = api_client.get(f"/api/opportunities/{opp1_id}")
    assert detail.status_code == 200
    det_json = detail.json()
    assert det_json["analysis"]["total_score"] == 88.0
    assert len(det_json["evidences"]) == 1
    assert det_json["is_favorite"] is False

    # Dashboard extendido
    dash = api_client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    dash_json = dash.json()
    assert dash_json["compatible_count"] == 2
    assert dash_json["capital_zero_count"] == 1
    assert dash_json["irrelevant_count"] == 1
    assert len(dash_json["today_priority"]) == 2
    assert dash_json["today_priority"][0]["external_code"] == "OPP-CAP0"
    assert dash_json["recommended"][0]["analysis"]["score"] == 88.0
    assert any(c["category"] == "desarrollo_software" for c in dash_json["charts"]["by_category"])


def test_financial_estimate_override_feedback_and_simulate(api_client, monkeypatch):
    _ensure_orchestrator_for_api_test(monkeypatch)

    with get_session_factory()() as db:
        opp = _create_sample_opportunity(
            db,
            code="FIN-001",
            title="Automatización de reportes Power BI",
            budget_clp=Decimal("2000000"),
        )
        _attach_score(db, opp, total_score=80.0, primary_category="analisis_datos")
        db.commit()
        opp_id = opp.id

    # Override financiero manual
    put_fin = api_client.put(
        f"/api/opportunities/{opp_id}/financial-estimate",
        json={
            "proposed_offer_clp": 1800000,
            "materials_cost_clp": 150000,
            "estimated_hours": 40,
            "hourly_rate_clp": 25000,
            "tax_doc_type": "factura_afecta",
        },
    )
    assert put_fin.status_code == 200
    fin_json = put_fin.json()
    assert fin_json["is_manual_override"] is True
    assert fin_json["tax_doc_type"] == "factura_afecta"
    assert Decimal(str(fin_json["direct_costs_clp"])) >= Decimal("150000")

    get_fin = api_client.get(f"/api/opportunities/{opp_id}/financial-estimate")
    assert get_fin.status_code == 200
    assert get_fin.json()["is_manual_override"] is True

    # Feedback + reset
    fb = api_client.post(
        f"/api/opportunities/{opp_id}/feedback",
        json={"feedback_type": "acertada", "comment": "Calza exacto con mi perfil"},
    )
    assert fb.status_code == 200
    assert fb.json()["feedback_type"] == "acertada"

    reset = api_client.delete("/api/feedback/reset", params={"opportunity_id": opp_id})
    assert reset.status_code == 200
    assert reset.json()["reset"] is True
    assert reset.json()["deleted_count"] == 1

    # Reanalyze & Simulate
    reanalyze = api_client.post("/api/analysis/reanalyze")
    assert reanalyze.status_code == 200
    assert reanalyze.json()["analyzed"] >= 1

    sim = api_client.post("/api/profile/simulate")
    assert sim.status_code == 200
    assert len(sim.json()) >= 1
