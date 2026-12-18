from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import calendar as calendar_api
from app.api import notifications as notifications_api
from app.api import scheduler as scheduler_api
from app.api import submissions as submissions_api
from app.database.session import get_session_factory
from app.main import create_app
from app.models.intelligence import Favorite, OpportunityScore
from app.models.opportunity import Opportunity, OpportunityVersion
from app.models.profile import AppSetting, UserProfile
from app.models.sync import ApiUsage, SyncRun
from app.models.tracking import SUBMISSION_STAGES, Notification, Submission, SubmissionHistory
from app.services.mercado_publico.client_v1 import MercadoPublicoV1Client
from app.services.mercado_publico.client_v2 import CompraAgilV2Client
from app.services.mercado_publico.quota import QuotaManager
from app.services.notifications.service import create_notification_if_new, scan_and_emit_notifications
from app.services.synchronization.sync_service import SyncService
from app.tasks.scheduler import LocalSchedulerManager, get_scheduler
from tests.conftest import load_fixture


def _build_hito3_test_app() -> FastAPI:
    app = FastAPI(title="OportunIA Hito 3 Test App")
    app.include_router(submissions_api.router, prefix="/api")
    app.include_router(calendar_api.router, prefix="/api")
    app.include_router(notifications_api.router, prefix="/api")
    app.include_router(scheduler_api.router, prefix="/api")
    return app


@pytest.fixture()
def hito3_client(isolated_db):
    app = _build_hito3_test_app()
    with TestClient(app) as client:
        yield client


def _make_opp(
    db,
    *,
    code: str,
    title: str,
    status_code: str = "publicada",
    mechanism: str = "compra_agil",
    closing_at: datetime | None = None,
    questions_end_at: datetime | None = None,
    answers_at: datetime | None = None,
    call_number: int | None = None,
    budget_clp: Decimal = Decimal("1200000"),
) -> Opportunity:
    opp = Opportunity(
        source="mercado_publico",
        mechanism=mechanism,
        external_code=code,
        process_type="COT" if mechanism == "compra_agil" else "L1",
        title=title,
        description=f"Detalle de {title}",
        status_code=status_code,
        status_label="Publicada" if status_code in ("publicada", "5") else status_code,
        call_number=call_number,
        buyer_name="Servicio Salud O'Higgins",
        region_code=6,
        region_name="O'Higgins",
        commune="Rancagua",
        published_at=datetime.now(timezone.utc) - timedelta(days=1),
        closing_at=closing_at or (datetime.now(timezone.utc) + timedelta(days=4)),
        questions_end_at=questions_end_at,
        answers_at=answers_at,
        budget_amount=budget_clp,
        budget_amount_clp=budget_clp,
        budget_visible=True,
        official_url=f"https://www.mercadopublico.cl/opp/{code}",
        detail_fetched=True,
        content_hash=f"hash-{code}",
    )
    db.add(opp)
    db.flush()
    return opp


def test_case_j_favorited_opportunity_closing_and_status_change_emits_dedup_notification(isolated_db):
    ca_list = load_fixture("compra_agil_list.json")
    ca_detail_1 = load_fixture("compra_agil_detail.json")
    ca_detail_2 = load_fixture("compra_agil_detail.json")
    ca_detail_2["payload"]["fechas"]["fecha_cierre"] = "2026-12-23T18:00:00Z"

    lic_detail = load_fixture("licitacion_detail.json")
    calls = {"detail": 0}

    def v2_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v2/compra-agil":
            return httpx.Response(200, json=ca_list)
        if req.url.path.endswith("1057539-228-COT26"):
            calls["detail"] += 1
            return httpx.Response(200, json=ca_detail_1 if calls["detail"] == 1 else ca_detail_2)
        return httpx.Response(200, json=ca_detail_1)

    def v1_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=lic_detail)

    with get_session_factory()() as db:
        quota = QuotaManager(db)
        v1 = MercadoPublicoV1Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v1_handler))
        v2 = CompraAgilV2Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v2_handler))
        service = SyncService(db, v1_client=v1, v2_client=v2)

        run1 = service.run_sync(source="compra_agil", max_pages=1, enrich_limit=1)
        assert run1.status == "success"

        opp = db.query(Opportunity).filter_by(external_code="1057539-228-COT26").one()
        old_closing = opp.closing_at
        db.add(Favorite(opportunity_id=opp.id, tag="prioritaria"))
        db.commit()

        # Re-enriquecer con cambio en fecha_cierre -> actualiza registro, guarda versión y notifica
        service.enrich_single_opportunity(opp)
        db.refresh(opp)
        assert opp.closing_at != old_closing

        versions = db.query(OpportunityVersion).filter_by(opportunity_id=opp.id).all()
        assert len(versions) >= 1
        assert any("Modificación de fecha de cierre" in v.change_summary for v in versions)

        notifs = (
            db.query(Notification)
            .filter_by(opportunity_id=opp.id, event_type="closing_date_changed")
            .all()
        )
        assert len(notifs) == 1

        # Repetir misma actualización no genera alerta duplicada
        service.enrich_single_opportunity(opp)
        notifs_after = (
            db.query(Notification)
            .filter_by(opportunity_id=opp.id, event_type="closing_date_changed")
            .all()
        )
        assert len(notifs_after) == 1


def test_case_k_rate_limit_429_suspends_api_preserves_data_and_notifies(isolated_db):
    ca_list = load_fixture("compra_agil_list.json")
    ca_detail = load_fixture("compra_agil_detail.json")
    lic_detail = load_fixture("licitacion_detail.json")

    def v2_ok(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v2/compra-agil":
            return httpx.Response(200, json=ca_list)
        return httpx.Response(200, json=ca_detail)

    def v2_429(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "1800"}, json={"message": "Too Many Requests"})

    def v1_ok(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=lic_detail)

    with get_session_factory()() as db:
        quota = QuotaManager(db)
        v1 = MercadoPublicoV1Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v1_ok))
        v2 = CompraAgilV2Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v2_ok))
        service = SyncService(db, v1_client=v1, v2_client=v2)

        initial_run = service.run_sync(source="all", max_pages=1, enrich_limit=1)
        assert initial_run.status == "success"
        existing_count = db.query(Opportunity).count()
        assert existing_count == 3

        # Ahora Compra Ágil responde 429
        v2_limited = CompraAgilV2Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v2_429))
        service_limited = SyncService(db, v1_client=v1, v2_client=v2_limited)
        rl_run = service_limited.run_sync(source="compra_agil", max_pages=1, enrich_limit=1)

        assert rl_run.status == "rate_limited"
        assert db.query(Opportunity).count() == existing_count

        usage = (
            db.query(ApiUsage)
            .filter_by(usage_date=quota.today_local(), api_name="v2_compra_agil")
            .one()
        )
        assert usage.is_suspended is True
        assert usage.rate_limited_until is not None

        rate_notifs = db.query(Notification).filter_by(event_type="api_rate_limited").all()
        assert len(rate_notifs) == 1
        assert rate_notifs[0].severity == "danger"


def test_case_l_orphan_running_sync_recovers_on_startup_without_duplicates(isolated_db):
    ca_list = load_fixture("compra_agil_list.json")
    ca_detail = load_fixture("compra_agil_detail.json")
    lic_detail = load_fixture("licitacion_detail.json")

    def v2_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v2/compra-agil":
            return httpx.Response(200, json=ca_list)
        return httpx.Response(200, json=ca_detail)

    def v1_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=lic_detail)

    with get_session_factory()() as db:
        quota = QuotaManager(db)
        v1 = MercadoPublicoV1Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v1_handler))
        v2 = CompraAgilV2Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v2_handler))
        service = SyncService(db, v1_client=v1, v2_client=v2)
        run1 = service.run_sync(source="all", max_pages=1, enrich_limit=1)
        assert run1.status == "success"
        count_before = db.query(Opportunity).count()

        # Simular corrida huérfana tras caída inesperada del proceso
        orphan = SyncRun(
            source="compra_agil",
            trigger="scheduled",
            status="running",
            stage="compra_agil",
            progress_message="En ejecución antes de caída...",
        )
        db.add(orphan)
        db.commit()
        orphan_id = orphan.id

    # Al iniciar la aplicación, lifespan marca la corrida huérfana como interrupted
    app = create_app()
    with TestClient(app) as client:
        resp = client.get("/api/sync/status")
        assert resp.status_code == 200
        assert resp.json()["active_run"] is None

    with get_session_factory()() as db:
        recovered = db.get(SyncRun, orphan_id)
        assert recovered is not None
        assert recovered.status == "interrupted"
        assert recovered.finished_at is not None
        assert db.query(Opportunity).count() == count_before

        # Siguiente sync corre sin duplicar oportunidades
        quota = QuotaManager(db)
        v1 = MercadoPublicoV1Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v1_handler))
        v2 = CompraAgilV2Client(quota, ticket="TEST-1234", transport=httpx.MockTransport(v2_handler))
        service = SyncService(db, v1_client=v1, v2_client=v2)
        run2 = service.run_sync(source="all", max_pages=1, enrich_limit=0)
        assert run2.status == "success"
        assert run2.records_created == 0
        assert db.query(Opportunity).count() == count_before


def test_kanban_15_stages_submission_history_amounts_and_tasks_crud(hito3_client):
    with get_session_factory()() as db:
        opp = _make_opp(db, code="KANBAN-001", title="Desarrollo Portal Web Municipal")
        db.commit()
        opp_id = opp.id

    # Crear postulación asociada a oportunidad
    create_resp = hito3_client.post(
        "/api/submissions",
        json={
            "opportunity_id": opp_id,
            "offered_amount_clp": "1150000",
            "estimated_cost_clp": "120000",
            "estimated_hours": "40",
            "checklist": [{"label": "Revisar bases", "done": True}],
            "comment": "Inicio seguimiento",
        },
    )
    assert create_resp.status_code == 200
    sub = create_resp.json()
    sub_id = sub["id"]
    assert sub["stage"] == "detectada"
    assert sub["opportunity"]["external_code"] == "KANBAN-001"
    assert len(sub["checklist"]) == 1
    assert len(sub["history"]) == 1

    # Recorrer todas las 15 etapas del Kanban
    assert len(SUBMISSION_STAGES) == 15
    for stage in SUBMISSION_STAGES[1:]:
        move_resp = hito3_client.post(
            f"/api/submissions/{sub_id}/stage",
            json={"stage": stage, "comment": f"Avanza a {stage}"},
        )
        assert move_resp.status_code == 200
        assert move_resp.json()["stage"] == stage

    detail_resp = hito3_client.get(f"/api/submissions/{sub_id}")
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["history"]) == 15

    # Actualizar montos reales, estado de pago y checklist
    expected_pay = (datetime.now(timezone.utc) + timedelta(days=15)).isoformat()
    put_resp = hito3_client.put(
        f"/api/submissions/{sub_id}",
        json={
            "actual_cost_clp": "95000",
            "actual_hours": "36",
            "income_received_clp": "1150000",
            "payment_status": "pagada",
            "expected_payment_at": expected_pay,
            "checklist": [
                {"label": "Revisar bases", "done": True},
                {"label": "Emitir boleta", "done": True},
            ],
        },
    )
    assert put_resp.status_code == 200
    updated = put_resp.json()
    assert Decimal(str(updated["income_received_clp"])) == Decimal("1150000.00")
    assert updated["payment_status"] == "pagada"
    assert len(updated["checklist"]) == 2

    # Filtro por etapa en listado
    filtered = hito3_client.get("/api/submissions", params={"stage": "descartada"})
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    # CRUD de tareas vinculadas
    t_resp = hito3_client.post(
        "/api/tasks",
        json={
            "submission_id": sub_id,
            "opportunity_id": opp_id,
            "title": "Preparar propuesta técnica",
            "due_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
            "priority": "alta",
        },
    )
    assert t_resp.status_code == 200
    task_id = t_resp.json()["id"]

    t_list = hito3_client.get("/api/tasks", params={"submission_id": sub_id})
    assert t_list.status_code == 200
    assert len(t_list.json()) == 1

    t_put = hito3_client.put(
        f"/api/tasks/{task_id}",
        json={"is_completed": True, "notes": "Enviada en portal"},
    )
    assert t_put.status_code == 200
    assert t_put.json()["is_completed"] is True

    t_del = hito3_client.delete(f"/api/tasks/{task_id}")
    assert t_del.status_code == 200
    assert hito3_client.get("/api/tasks").json() == []

    # Eliminar postulación
    s_del = hito3_client.delete(f"/api/submissions/{sub_id}")
    assert s_del.status_code == 200
    assert hito3_client.get(f"/api/submissions/{sub_id}").status_code == 404


def test_calendar_events_aggregation_and_ics_export(hito3_client):
    now_utc = datetime.now(timezone.utc)
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CAL-100",
            title="Sistema de Gestión Documental",
            closing_at=now_utc + timedelta(days=5),
            questions_end_at=now_utc + timedelta(days=1),
            answers_at=now_utc + timedelta(days=2),
        )
        db.add(Favorite(opportunity_id=opp.id))
        sub = Submission(
            opportunity_id=opp.id,
            title="Postulación CAL-100",
            stage="preparando_propuesta",
            deadline_at=now_utc + timedelta(days=5),
            expected_payment_at=now_utc + timedelta(days=25),
        )
        db.add(sub)
        db.flush()
        db.add(
            SubmissionHistory(
                submission_id=sub.id,
                from_stage=None,
                to_stage="preparando_propuesta",
                comment="Creada",
            )
        )
        db.commit()
        sub_id = sub.id
        opp_id = opp.id

    hito3_client.post(
        "/api/tasks",
        json={
            "submission_id": sub_id,
            "opportunity_id": opp_id,
            "title": "Subir anexos firmados",
            "due_at": (now_utc + timedelta(days=3)).isoformat(),
            "priority": "alta",
        },
    )

    events_resp = hito3_client.get("/api/calendar/events")
    assert events_resp.status_code == 200
    events = events_resp.json()
    event_types = {ev["event_type"] for ev in events}
    assert {"closing", "questions", "answers", "payment", "task", "accreditation"}.issubset(event_types)

    acc_events = [ev for ev in events if ev["event_type"] == "accreditation"]
    assert len(acc_events) == 1
    assert "2027-03-31" in acc_events[0]["description"]

    # Filtro por rango y event_type
    acc_filtered = hito3_client.get(
        "/api/calendar/events",
        params={"start": "2027-03-01", "end": "2027-03-31", "event_type": "accreditation"},
    )
    assert acc_filtered.status_code == 200
    assert len(acc_filtered.json()) == 1

    # Exportación RFC 5545 .ics
    ics_resp = hito3_client.get("/api/calendar/export.ics")
    assert ics_resp.status_code == 200
    assert "text/calendar" in ics_resp.headers["content-type"]
    assert 'filename="oportunia-calendario.ics"' in ics_resp.headers["content-disposition"]
    body = ics_resp.text
    assert body.startswith("BEGIN:VCALENDAR")
    assert "BEGIN:VEVENT" in body
    assert "END:VEVENT" in body
    assert "END:VCALENDAR" in body
    assert "20270331" in body


def test_notifications_scan_deduplication_preferences_and_read_endpoints(hito3_client):
    now_utc = datetime(2026, 12, 17, 15, 0, 0, tzinfo=timezone.utc)
    with get_session_factory()() as db:
        # 1. Cierre en 5h + 2do llamado Compra Ágil + Capital $0 + High score
        opp = _make_opp(
            db,
            code="NOTIF-2CALL",
            title="Automatización de reportes IA",
            mechanism="compra_agil",
            call_number=2,
            closing_at=now_utc + timedelta(hours=5),
        )
        db.add(
            OpportunityScore(
                opportunity_id=opp.id,
                total_score=84.0,
                priority_tier="alta",
                acquisition_type="servicio",
                modality="remoto",
                eligibility_status="elegible",
                has_hard_blocker=False,
                capital_status="verde",
                capital_zero_eligible=True,
                explanation_summary="Muy compatible",
            )
        )
        # 2. Acreditación por vencer en 15 días
        profile = db.query(UserProfile).first()
        assert profile is not None
        profile.mp_accreditation_valid_until = date(2027, 1, 1)

        # 3. Cuota >= 85% y API suspendida
        db.add(
            ApiUsage(
                usage_date=date(2026, 12, 17),
                api_name="v2_compra_agil",
                requests_count=7000,
                is_suspended=True,
                rate_limited_until=now_utc + timedelta(hours=4),
            )
        )
        db.commit()

        first_scan = scan_and_emit_notifications(db, now_utc=now_utc)
        assert first_scan["deadlines"] >= 1
        assert first_scan["accreditation"] == 1
        assert first_scan["quota"] >= 2
        assert first_scan["opportunities"] >= 3

        second_scan = scan_and_emit_notifications(db, now_utc=now_utc)
        assert second_scan["created"] == 0

    # Endpoints REST de notificaciones
    list_resp = hito3_client.get("/api/notifications")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == first_scan["created"]

    unread_resp = hito3_client.get("/api/notifications/unread-count")
    assert unread_resp.status_code == 200
    assert unread_resp.json()["unread_count"] == len(items)

    first_id = items[0]["id"]
    read_one = hito3_client.post(f"/api/notifications/{first_id}/read")
    assert read_one.status_code == 200
    assert read_one.json()["is_read"] is True

    read_all = hito3_client.post("/api/notifications/read-all")
    assert read_all.status_code == 200
    assert read_all.json()["unread_count"] == 0

    # Preferencias y horario silencioso
    pref_get = hito3_client.get("/api/notifications/preferences")
    assert pref_get.status_code == 200
    assert pref_get.json()["quiet_hours_enabled"] is False

    pref_put = hito3_client.put(
        "/api/notifications/preferences",
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "00:00",
            "quiet_hours_end": "23:59",
            "enabled_events": ["closing_deadline", "api_rate_limited"],
        },
    )
    assert pref_put.status_code == 200
    assert pref_put.json()["quiet_hours_enabled"] is True

    with get_session_factory()() as db:
        # Evento deshabilitado no se emite
        skipped = create_notification_if_new(
            db,
            event_type="second_call_opportunity",
            dedup_key="test:disabled",
            severity="info",
            title="Ignorado",
            message="No debe crearse",
            commit=True,
        )
        assert skipped is None

        # Evento crítico habilitado sigue persistiendo en horario silencioso
        kept = create_notification_if_new(
            db,
            event_type="api_rate_limited",
            dedup_key="test:quiet:critical",
            severity="danger",
            title="Crítico en quiet hours",
            message="Debe persistirse igual",
            commit=True,
        )
        assert kept is not None


def test_scheduler_manager_and_endpoints(hito3_client):
    with get_session_factory()() as db:
        row_ca = db.get(AppSetting, "sync_compra_agil_minutes")
        if row_ca:
            row_ca.value_json = "20"
        row_lic = db.get(AppSetting, "sync_licitaciones_minutes")
        if row_lic:
            row_lic.value_json = "45"
        db.commit()

    manager = get_scheduler()
    assert isinstance(manager, LocalSchedulerManager)
    try:
        manager.start()
        status = manager.get_status()
        assert status["running"] is True
        assert status["paused"] is False
        jobs_by_id = {j["id"]: j for j in status["jobs"]}
        assert set(jobs_by_id.keys()) == {
            "sync_compra_agil",
            "sync_licitaciones",
            "scan_notifications",
        }
        assert jobs_by_id["sync_compra_agil"]["interval_minutes"] == 20
        assert jobs_by_id["sync_licitaciones"]["interval_minutes"] == 45
        assert jobs_by_id["scan_notifications"]["interval_minutes"] == 15

        # Endpoints REST de scheduler
        api_status = hito3_client.get("/api/scheduler/status")
        assert api_status.status_code == 200
        assert api_status.json()["running"] is True

        paused_resp = hito3_client.post("/api/scheduler/pause")
        assert paused_resp.status_code == 200
        assert paused_resp.json()["paused"] is True

        resumed_resp = hito3_client.post("/api/scheduler/resume")
        assert resumed_resp.status_code == 200
        assert resumed_resp.json()["paused"] is False

        rescheduled = manager.reschedule(sync_compra_agil_minutes=10, sync_licitaciones_minutes=60)
        res_jobs = {j["id"]: j for j in rescheduled["jobs"]}
        assert res_jobs["sync_compra_agil"]["interval_minutes"] == 10
        assert res_jobs["sync_licitaciones"]["interval_minutes"] == 60
    finally:
        manager.shutdown(wait=False)
