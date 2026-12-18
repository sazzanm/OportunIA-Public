from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from docx import Document as DocxDocument
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.api import backups as backups_api
from app.api import proposals as proposals_api
from app.core.config import reload_settings
from app.database.session import get_session_factory
from app.models.documents_ai import PROPOSAL_DRAFT_TYPES, DocumentFinding, ProposalDraft
from app.models.intelligence import FinancialEstimate, OpportunityScore
from app.models.opportunity import Opportunity, OpportunityDocument, OpportunityItem
from app.models.tracking import Submission
from app.services.backups.service import validate_backup_filename


def _build_hito4_test_app() -> FastAPI:
    app = FastAPI(title="OportunIA Hito 4 Test App")
    app.include_router(proposals_api.router, prefix="/api")
    app.include_router(backups_api.router, prefix="/api")
    return app


@pytest.fixture()
def hito4_client(isolated_db, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    backups_dir = tmp_path / "backups"
    monkeypatch.setenv("OPORTUNIA_BACKUPS_DIR", str(backups_dir))
    app = _build_hito4_test_app()
    with TestClient(app) as client:
        yield client, backups_dir


def _seed_rich_opportunity(db, *, with_budget: bool = True) -> tuple[Opportunity, Submission]:
    opp = Opportunity(
        source="mercado_publico",
        mechanism="compra_agil",
        external_code="CA-2026-4410",
        process_type="COT",
        title="Servicio de automatización de reportes y soporte TI",
        description="Se requiere implementar flujo automatizado en Python y soporte técnico a equipos.",
        status_code="publicada",
        status_label="Publicada",
        buyer_name="Municipalidad de Rancagua",
        buyer_rut="69.081.200-K",
        region_code=6,
        region_name="O'Higgins",
        commune="Rancagua",
        delivery_address="Comercio 123, Rancagua",
        delivery_days=15,
        published_at=datetime.now(timezone.utc) - timedelta(days=1),
        closing_at=datetime.now(timezone.utc) + timedelta(days=5),
        questions_end_at=datetime.now(timezone.utc) + timedelta(days=2),
        budget_amount=Decimal("950000") if with_budget else None,
        budget_amount_clp=Decimal("950000") if with_budget else None,
        budget_visible=True if with_budget else False,
        payment_terms_raw="30 días contra recepción conforme",
        official_url="https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs=CA-2026-4410",
    )
    db.add(opp)
    db.flush()

    db.add(
        OpportunityItem(
            opportunity_id=opp.id,
            correlative=1,
            name="Desarrollo módulo de reportes",
            description="Script Python y exportación CSV/Excel",
            unit_of_measure="Servicio",
            quantity=Decimal("1"),
        )
    )
    db.add(
        FinancialEstimate(
            opportunity_id=opp.id,
            budget_includes_tax=True,
            proposed_offer_clp=Decimal("900000") if with_budget else None,
            transport_cost_clp=Decimal("15000"),
            estimated_hours=Decimal("24"),
            hourly_rate_clp=Decimal("25000"),
            payment_days_estimated=30,
            retention_rate_pct=Decimal("15.25"),
            tax_doc_type="boleta_honorarios",
            max_working_capital_clp=Decimal("15000"),
            gross_income_clp=Decimal("900000") if with_budget else None,
            retention_amount_clp=Decimal("137250") if with_budget else None,
            net_cash_received_clp=Decimal("762750") if with_budget else None,
            direct_costs_clp=Decimal("15000"),
            estimated_profit_clp=Decimal("747750") if with_budget else None,
            effective_hourly_income_clp=Decimal("31156") if with_budget else None,
            is_incomplete=not with_budget,
        )
    )
    db.add(
        OpportunityScore(
            opportunity_id=opp.id,
            total_score=86.5,
            priority_tier="alta",
            acquisition_type="servicio",
            modality="mixto",
            primary_category="desarrollo_software",
            eligibility_status="compatible",
            capital_status="verde",
            capital_zero_eligible=True,
            estimated_hours_likely=24.0,
            explanation_summary="Alta compatibilidad técnica y tributaria.",
        )
    )
    doc = OpportunityDocument(
        opportunity_id=opp.id,
        filename="bases_tecnicas.pdf",
        extraction_status="done",
    )
    db.add(doc)
    db.flush()

    db.add(
        DocumentFinding(
            document_id=doc.id,
            opportunity_id=opp.id,
            finding_type="garantia",
            severity="warning",
            page_number=2,
            snippet="Se solicita acreditar experiencia previa o adjuntar declaración jurada simple.",
            matched_rule="req_experiencia_o_declaracion",
        )
    )
    sub = Submission(
        opportunity_id=opp.id,
        title=opp.title,
        stage="preparando_propuesta",
        deadline_at=opp.closing_at,
        published_budget_clp=opp.budget_amount_clp,
        offered_amount_clp=Decimal("900000") if with_budget else None,
        checklist_json=json.dumps([{"label": "Declaración jurada simple", "done": False}]),
    )
    db.add(sub)
    db.commit()
    db.refresh(opp)
    db.refresh(sub)
    return opp, sub


def test_generate_all_proposal_types_without_hallucinations(hito4_client):
    client, _ = hito4_client
    with get_session_factory()() as db:
        opp, sub = _seed_rich_opportunity(db, with_budget=True)
        opp_id, sub_id = opp.id, sub.id

    assert len(PROPOSAL_DRAFT_TYPES) == 9

    for draft_type in PROPOSAL_DRAFT_TYPES:
        resp = client.post(
            "/api/proposals/generate",
            json={
                "opportunity_id": opp_id,
                "submission_id": sub_id,
                "draft_type": draft_type,
                "use_ai": False,
            },
        )
        assert resp.status_code == 200, f"Fallo en {draft_type}: {resp.text}"
        data = resp.json()
        assert data["draft_type"] == draft_type
        assert data["generation_mode"] == "deterministic"
        assert data["model_name"] is None
        md = data["content_markdown"]

        # Debe usar datos reales del proceso y perfil
        assert "CA-2026-4410" in md
        assert "Municipalidad de Rancagua" in md
        # No debe inventar clientes ni RUT del oferente
        assert "76.123.456" not in md
        assert "[PENDIENTE DE COMPLETAR:" in md
        assert len(data["incomplete_fields"]) >= 1

        if draft_type in ("propuesta_tecnica", "cotizacion", "carta_presentacion"):
            assert any("RUT del oferente" in field for field in data["incomplete_fields"])
        if draft_type == "propuesta_tecnica":
            assert "Consultoría de software" in md
            assert "620100" in md
            assert "Desarrollo módulo de reportes" in md
            assert any("experiencia" in field.lower() or "contratos" in field.lower() for field in data["incomplete_fields"])

    list_resp = client.get("/api/proposals", params={"opportunity_id": opp_id})
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 9


def test_missing_budget_and_ai_fallback_and_ollama_enrichment(hito4_client, monkeypatch: pytest.MonkeyPatch):
    client, _ = hito4_client
    with get_session_factory()() as db:
        opp, _ = _seed_rich_opportunity(db, with_budget=False)
        opp_id = opp.id

    # Caso 1: use_ai=True pero AI_ENABLED=false -> fallback automático a determinista
    resp = client.post(
        "/api/proposals/generate",
        json={"opportunity_id": opp_id, "draft_type": "cotizacion", "use_ai": True},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["generation_mode"] == "deterministic"
    assert any("oferta" in f.lower() or "valor" in f.lower() for f in data["incomplete_fields"])

    # Caso 2: AI_ENABLED=true + modelo configurado + fallo de red -> fallback determinista
    monkeypatch.setenv("AI_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")
    reload_settings()

    def _fail_post(*args, **kwargs):
        raise httpx.ConnectError("Ollama apagado")

    monkeypatch.setattr(httpx, "post", _fail_post)
    resp_fail = client.post(
        "/api/proposals/generate",
        json={"opportunity_id": opp_id, "draft_type": "carta_presentacion", "use_ai": True},
    )
    assert resp_fail.status_code == 200
    assert resp_fail.json()["generation_mode"] == "deterministic"

    # Caso 3: Ollama responde localmente manteniendo marcadores pendientes
    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "response": (
                    "# Carta de Presentación Mejorada\n\n"
                    "Estimados Municipalidad de Rancagua, presento postulación al proceso CA-2026-4410.\n\n"
                    "- RUT: [PENDIENTE DE COMPLETAR: RUT del oferente]\n"
                    "- Firma: [PENDIENTE DE COMPLETAR: Firma y nombre completo del oferente]\n"
                )
            }

    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _FakeResp())
    resp_ai = client.post(
        "/api/proposals/generate",
        json={"opportunity_id": opp_id, "draft_type": "carta_presentacion", "use_ai": True},
    )
    assert resp_ai.status_code == 200
    ai_data = resp_ai.json()
    assert ai_data["generation_mode"] == "ollama"
    assert ai_data["model_name"] == "llama3.1:8b"
    assert "RUT del oferente" in ai_data["incomplete_fields"]

    reload_settings()


def test_update_delete_and_export_all_formats(hito4_client):
    client, _ = hito4_client
    with get_session_factory()() as db:
        opp, _ = _seed_rich_opportunity(db, with_budget=True)
        opp_id = opp.id

    gen = client.post(
        "/api/proposals/generate",
        json={
            "opportunity_id": opp_id,
            "draft_type": "propuesta_tecnica",
            "title": "Propuesta Técnica Español Ñandú",
            "use_ai": False,
        },
    )
    assert gen.status_code == 200
    draft = gen.json()
    draft_id = draft["id"]

    # PUT actualiza contenido y recalcula incomplete_fields
    updated_md = (
        "# Propuesta Técnica Español Ñandú\n\n"
        "## Alcance\n"
        "Descripción técnica completa con caracteres chilenos: áéíóúñÁÉÍÓÚÑ.\n\n"
        "- RUT: 12.345.678-9\n"
        "- Anexo firmado: [PENDIENTE DE COMPLETAR: Adjuntar anexo N°2]\n"
    )
    put_resp = client.put(
        f"/api/proposals/{draft_id}",
        json={"title": "Propuesta Técnica Editada", "content_markdown": updated_md},
    )
    assert put_resp.status_code == 200
    put_data = put_resp.json()
    assert put_data["title"] == "Propuesta Técnica Editada"
    assert put_data["incomplete_fields"] == ["Adjuntar anexo N°2"]

    # Exportar MD
    md_resp = client.get(f"/api/proposals/{draft_id}/export", params={"format": "md"})
    assert md_resp.status_code == 200
    assert 'attachment; filename="' in md_resp.headers["content-disposition"]
    assert md_resp.headers["content-disposition"].endswith('.md"')
    md_text = md_resp.content.decode("utf-8")
    assert "REVISIÓN HUMANA" in md_text.upper()
    assert "áéíóúñÁÉÍÓÚÑ" in md_text

    # Exportar DOCX (magic bytes PK\x03\x04)
    docx_resp = client.get(f"/api/proposals/{draft_id}/export", params={"format": "docx"})
    assert docx_resp.status_code == 200
    assert docx_resp.content.startswith(b"PK\x03\x04")
    doc = DocxDocument(io.BytesIO(docx_resp.content))
    full_docx_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Propuesta Técnica Editada" in full_docx_text
    assert "REVISIÓN HUMANA" in full_docx_text.upper()
    assert len(doc.tables) >= 1

    # Exportar PDF (magic bytes %PDF-)
    pdf_resp = client.get(f"/api/proposals/{draft_id}/export", params={"format": "pdf"})
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")
    assert len(pdf_resp.content) > 1000

    # Exportar XLSX (magic bytes PK\x03\x04 + 3 hojas obligatorias)
    xlsx_resp = client.get(f"/api/proposals/{draft_id}/export", params={"format": "xlsx"})
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content.startswith(b"PK\x03\x04")
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    assert wb.sheetnames == ["Resumen", "Contenido", "Checklist_Incompletos"]
    ws_check = wb["Checklist_Incompletos"]
    assert ws_check["B2"].value == "Adjuntar anexo N°2"

    # Eliminar borrador
    del_resp = client.delete(f"/api/proposals/{draft_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"status": "deleted", "id": draft_id}
    assert client.get(f"/api/proposals/{draft_id}").status_code == 404


def test_backup_alter_restore_cycle_and_path_traversal_protection(hito4_client):
    client, backups_dir = hito4_client

    # Crear datos iniciales antes del backup
    with get_session_factory()() as db:
        opp, _ = _seed_rich_opportunity(db, with_budget=True)
        opp_id = opp.id

    gen = client.post(
        "/api/proposals/generate",
        json={
            "opportunity_id": opp_id,
            "draft_type": "cotizacion",
            "title": "Cotización Pre-Backup",
            "use_ai": False,
        },
    )
    assert gen.status_code == 200
    draft_id = gen.json()["id"]

    # 1. Crear respaldo
    bkp_resp = client.post("/api/backups")
    assert bkp_resp.status_code == 200
    bkp_data = bkp_resp.json()
    bkp_filename = bkp_data["filename"]
    assert bkp_filename.startswith("oportunia_backup_")
    assert bkp_filename.endswith(".db")
    assert bkp_data["size_bytes"] > 0
    assert len(bkp_data["sha256_short"]) >= 8
    assert (backups_dir / bkp_filename).is_file()

    # 2. Listar y descargar respaldo
    list_resp = client.get("/api/backups")
    assert list_resp.status_code == 200
    assert any(item["filename"] == bkp_filename for item in list_resp.json())

    dl_resp = client.get(f"/api/backups/{bkp_filename}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.content.startswith(b"SQLite format 3\x00")

    # 3. Alterar base de datos posterior al respaldo
    del_resp = client.delete(f"/api/proposals/{draft_id}")
    assert del_resp.status_code == 200
    with get_session_factory()() as db:
        db.add(
            Opportunity(
                source="mercado_publico",
                mechanism="compra_agil",
                external_code="CA-FAKE-9999",
                title="Oportunidad creada después del respaldo",
                status_code="publicada",
                official_url="https://example.com/fake",
            )
        )
        db.commit()

    assert client.get(f"/api/proposals/{draft_id}").status_code == 404

    # 4. Restaurar respaldo y verificar recuperación exacta
    restore_resp = client.post(f"/api/backups/{bkp_filename}/restore")
    assert restore_resp.status_code == 200
    restore_data = restore_resp.json()
    assert restore_data["status"] == "restored"
    assert restore_data["restored_filename"] == bkp_filename
    assert restore_data["integrity_check"] == "ok"
    assert restore_data["pre_restore_backup"] is not None
    assert restore_data["pre_restore_backup"].startswith("pre_restore_")
    assert (backups_dir / restore_data["pre_restore_backup"]).is_file()

    # Datos originales recuperados y alteración revertida
    restored_draft = client.get(f"/api/proposals/{draft_id}")
    assert restored_draft.status_code == 200
    assert restored_draft.json()["title"] == "Cotización Pre-Backup"
    with get_session_factory()() as db:
        fake = db.query(Opportunity).filter(Opportunity.external_code == "CA-FAKE-9999").first()
        assert fake is None

    # 5. Archivo corrupto rechazado en restore
    corrupt_file = backups_dir / "corrupto.db"
    corrupt_file.write_bytes(b"NO_ES_SQLITE_VALIDO")
    corrupt_resp = client.post("/api/backups/corrupto.db/restore")
    assert corrupt_resp.status_code == 400

    # 6. Protección contra path traversal y nombres inválidos
    for bad_name in ["..%2F.env", "..%5C.env", "bad..db", "not_db.txt", "sub%2Ffile.db"]:
        r_dl = client.get(f"/api/backups/{bad_name}/download")
        assert r_dl.status_code in (400, 404)
        r_res = client.post(f"/api/backups/{bad_name}/restore")
        assert r_res.status_code in (400, 404)
        r_del = client.delete(f"/api/backups/{bad_name}")
        assert r_del.status_code in (400, 404)

    for raw_bad in ["../.env", "..\\.env", "a..b.db", "sub/a.db", "a.txt", ""]:
        with pytest.raises(ValueError):
            validate_backup_filename(raw_bad, backups_dir)

    # 7. Eliminar respaldo corrupto vía API
    del_bkp = client.delete("/api/backups/corrupto.db")
    assert del_bkp.status_code == 200
    assert del_bkp.json() == {"status": "deleted", "filename": "corrupto.db"}
