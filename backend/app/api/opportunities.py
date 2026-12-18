from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import asc, delete, desc, func, or_, select, text
from sqlalchemy.orm import Session

from app.database.fts import build_fts_query
from app.database.session import get_db
from app.models.documents_ai import DocumentChunk
from app.models.intelligence import (
    Favorite,
    FinancialEstimate,
    OpportunityEvidence,
    OpportunityScore,
    PersonalNote,
    UserFeedback,
)
from app.models.opportunity import Opportunity
from app.schemas.api import OpportunityDetailOut, OpportunitySummaryOut
from app.schemas.hito2 import (
    FinancialEstimateOut,
    FinancialEstimateUpdate,
    OpportunityDetailHito2Out,
    OpportunityEvidenceOut,
    OpportunityScoreOut,
    OpportunitySummaryHito2Out,
    PaginatedOpportunitiesHito2Out,
    PersonalNoteCreate,
    PersonalNoteOut,
    UserFeedbackCreate,
    UserFeedbackOut,
    build_analysis_summary,
    build_financial_estimate_out,
    build_score_out,
)
from app.services.mercado_publico.errors import (
    MercadoPublicoAPIError,
    RateLimitError,
    TicketInvalidError,
    TicketMissingError,
)
from app.services.synchronization.sync_service import SyncService

router = APIRouter(prefix="/opportunities", tags=["opportunities"])
feedback_router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.get("", response_model=PaginatedOpportunitiesHito2Out)
def list_opportunities(
    q: str | None = Query(default=None, max_length=200),
    mechanism: str | None = Query(default=None),
    status: str | None = Query(default=None),
    region_code: int | None = Query(default=None, ge=1, le=16),
    call_number: str | None = Query(default=None),  # "1" | "2" | "unknown"
    detail_fetched: bool | None = Query(default=None),
    closing_within_hours: int | None = Query(default=None, ge=1, le=720),
    budget_min: Decimal | None = Query(default=None, ge=0),
    budget_max: Decimal | None = Query(default=None, ge=0),
    capital_zero_only: bool = Query(default=False),
    capital_status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    eligibility_status: str | None = Query(default=None),
    modality: str | None = Query(default=None),
    min_score: float | None = Query(default=None, ge=0, le=100),
    favorites_only: bool = Query(default=False),
    hide_irrelevant: bool = Query(default=False),
    sort_by: str = Query(default="closing_asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedOpportunitiesHito2Out:
    stmt = (
        select(Opportunity, OpportunityScore, Favorite)
        .outerjoin(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .outerjoin(Favorite, Favorite.opportunity_id == Opportunity.id)
    )
    count_stmt = (
        select(func.count(Opportunity.id))
        .outerjoin(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .outerjoin(Favorite, Favorite.opportunity_id == Opportunity.id)
    )
    filters = []

    if q and q.strip():
        fts_expr = build_fts_query(q)
        matched_set: set[int] = set()
        if fts_expr:
            matched_set.update(
                db.scalars(
                    text("SELECT opportunity_id FROM opportunities_fts WHERE opportunities_fts MATCH :expr"),
                    {"expr": fts_expr},
                ).all()
            )
        doc_pat = f"%{q.strip()}%"
        matched_set.update(
            oid
            for oid in db.scalars(
                select(DocumentChunk.opportunity_id).where(
                    DocumentChunk.opportunity_id.is_not(None),
                    DocumentChunk.content.ilike(doc_pat),
                )
            ).all()
            if oid is not None
        )
        if fts_expr or doc_pat:
            if not matched_set:
                return PaginatedOpportunitiesHito2Out(
                    items=[],
                    total=0,
                    page=page,
                    page_size=page_size,
                    total_pages=1,
                )
            filters.append(Opportunity.id.in_(sorted(matched_set)))

    if mechanism:
        filters.append(Opportunity.mechanism == mechanism)
    if status:
        if status == "activas":
            filters.append(Opportunity.status_code.in_(("publicada", "5")))
        else:
            filters.append(Opportunity.status_code == status)
    if region_code is not None:
        filters.append(Opportunity.region_code == region_code)
    if call_number == "1":
        filters.append(Opportunity.call_number == 1)
    elif call_number == "2":
        filters.append(Opportunity.call_number == 2)
    elif call_number == "unknown":
        filters.append(Opportunity.call_number.is_(None))
    if detail_fetched is not None:
        filters.append(Opportunity.detail_fetched.is_(detail_fetched))
    if closing_within_hours is not None:
        now_utc = datetime.now(timezone.utc)
        limit_utc = now_utc + timedelta(hours=closing_within_hours)
        filters.append(Opportunity.closing_at.is_not(None))
        filters.append(Opportunity.closing_at >= now_utc)
        filters.append(Opportunity.closing_at <= limit_utc)
    if budget_min is not None:
        filters.append(Opportunity.budget_amount_clp >= budget_min)
    if budget_max is not None:
        filters.append(Opportunity.budget_amount_clp <= budget_max)

    if capital_zero_only:
        filters.append(OpportunityScore.capital_zero_eligible.is_(True))
    if capital_status:
        filters.append(OpportunityScore.capital_status == capital_status)
    if category:
        filters.append(
            or_(
                OpportunityScore.primary_category == category,
                OpportunityScore.categories_json.contains(f'"{category}"'),
            )
        )
    if eligibility_status:
        filters.append(OpportunityScore.eligibility_status == eligibility_status)
    if modality:
        filters.append(OpportunityScore.modality == modality)
    if min_score is not None:
        filters.append(OpportunityScore.total_score >= min_score)
    if favorites_only:
        filters.append(Favorite.id.is_not(None))
    if hide_irrelevant:
        filters.append(
            or_(
                OpportunityScore.opportunity_id.is_(None),
                OpportunityScore.priority_tier != "poco_relevante",
            )
        )

    for flt in filters:
        stmt = stmt.where(flt)
        count_stmt = count_stmt.where(flt)

    total = db.scalar(count_stmt) or 0
    total_pages = max(1, (total + page_size - 1) // page_size)

    if sort_by == "score_desc":
        stmt = stmt.order_by(
            OpportunityScore.total_score.is_(None),
            desc(OpportunityScore.total_score),
            Opportunity.closing_at.is_(None),
            asc(Opportunity.closing_at),
            desc(Opportunity.id),
        )
    elif sort_by == "recent":
        stmt = stmt.order_by(desc(Opportunity.published_at), desc(Opportunity.id))
    elif sort_by == "budget_desc":
        stmt = stmt.order_by(Opportunity.budget_amount_clp.is_(None), desc(Opportunity.budget_amount_clp))
    else:
        stmt = stmt.order_by(Opportunity.closing_at.is_(None), asc(Opportunity.closing_at), desc(Opportunity.id))

    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    items: list[OpportunitySummaryHito2Out] = []
    for opp, score, fav in rows:
        base = OpportunitySummaryOut.model_validate(opp).model_dump()
        items.append(
            OpportunitySummaryHito2Out(
                **base,
                analysis=build_analysis_summary(score),
                is_favorite=fav is not None,
            )
        )

    return PaginatedOpportunitiesHito2Out(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def _compute_missing_fields(opp: Opportunity) -> list[str]:
    missing: list[str] = []
    if not opp.detail_fetched:
        missing.append("Detalle completo aún no descargado desde la API")
    if opp.budget_amount_clp is None:
        missing.append("Presupuesto oficial no informado u oculto")
    if opp.mechanism == "compra_agil" and opp.call_number is None:
        missing.append("Número de llamado (1° EMT / 2° abierto) pendiente de verificación")
    if not opp.payment_terms_raw:
        missing.append("Modalidad / plazo de pago no informado en API")
    if not opp.items:
        missing.append("Listado detallado de productos/servicios sin cargar")
    return missing


def _build_detail_hito2(opp: Opportunity, db: Session) -> OpportunityDetailHito2Out:
    base = OpportunityDetailOut.model_validate(opp).model_dump()
    base["missing_fields"] = _compute_missing_fields(opp)

    score = db.get(OpportunityScore, opp.id)
    evidences = db.scalars(
        select(OpportunityEvidence)
        .where(OpportunityEvidence.opportunity_id == opp.id)
        .order_by(OpportunityEvidence.id.asc())
    ).all()
    estimate = db.scalar(
        select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id)
    )
    notes = db.scalars(
        select(PersonalNote)
        .where(PersonalNote.opportunity_id == opp.id)
        .order_by(desc(PersonalNote.created_at), desc(PersonalNote.id))
    ).all()
    fav = db.scalar(select(Favorite).where(Favorite.opportunity_id == opp.id))
    feedbacks = db.scalars(
        select(UserFeedback)
        .where(UserFeedback.opportunity_id == opp.id)
        .order_by(desc(UserFeedback.created_at), desc(UserFeedback.id))
    ).all()

    return OpportunityDetailHito2Out(
        **base,
        analysis=build_score_out(score),
        evidences=[OpportunityEvidenceOut.model_validate(ev) for ev in evidences],
        financial_estimate=build_financial_estimate_out(estimate),
        notes=[PersonalNoteOut.model_validate(n) for n in notes],
        is_favorite=fav is not None,
        feedbacks=[UserFeedbackOut.model_validate(fb) for fb in feedbacks],
    )


@router.get("/{opportunity_id}", response_model=OpportunityDetailHito2Out)
def get_opportunity_detail(opportunity_id: int, db: Session = Depends(get_db)) -> OpportunityDetailHito2Out:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
    return _build_detail_hito2(opp, db)


@router.post("/{opportunity_id}/enrich", response_model=OpportunityDetailHito2Out)
def enrich_opportunity(opportunity_id: int, db: Session = Depends(get_db)) -> OpportunityDetailHito2Out:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
    service = SyncService(db)
    try:
        updated = service.enrich_single_opportunity(opp)
    except (TicketMissingError, TicketInvalidError) as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    except RateLimitError as exc:
        raise HTTPException(status_code=429, detail=exc.message) from exc
    except MercadoPublicoAPIError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc

    return _build_detail_hito2(updated, db)


@router.get("/{opportunity_id}/notes", response_model=list[PersonalNoteOut])
def list_opportunity_notes(opportunity_id: int, db: Session = Depends(get_db)) -> list[PersonalNoteOut]:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
    notes = db.scalars(
        select(PersonalNote)
        .where(PersonalNote.opportunity_id == opportunity_id)
        .order_by(desc(PersonalNote.created_at), desc(PersonalNote.id))
    ).all()
    return [PersonalNoteOut.model_validate(n) for n in notes]


@router.post("/{opportunity_id}/notes", response_model=PersonalNoteOut)
def create_opportunity_note(
    opportunity_id: int,
    payload: PersonalNoteCreate,
    db: Session = Depends(get_db),
) -> PersonalNoteOut:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="La nota no puede estar vacía.")
    note = PersonalNote(opportunity_id=opportunity_id, content=content)
    db.add(note)
    db.commit()
    db.refresh(note)
    return PersonalNoteOut.model_validate(note)


@router.delete("/{opportunity_id}/notes/{note_id}")
def delete_opportunity_note(
    opportunity_id: int,
    note_id: int,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    note = db.scalar(
        select(PersonalNote).where(
            PersonalNote.id == note_id,
            PersonalNote.opportunity_id == opportunity_id,
        )
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Nota personal no encontrada.")
    db.delete(note)
    db.commit()
    return {"deleted": True, "id": note_id}


@router.post("/{opportunity_id}/feedback")
def submit_opportunity_feedback(
    opportunity_id: int,
    payload: UserFeedbackCreate,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")

    fb = UserFeedback(
        opportunity_id=opportunity_id,
        feedback_type=payload.feedback_type,
        comment=payload.comment.strip() if payload.comment else None,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)

    score_out: OpportunityScoreOut | None = None
    try:
        from app.services.intelligence.orchestrator import analyze_single_opportunity

        score = analyze_single_opportunity(db, opp, commit=True)
        score_out = build_score_out(score)
    except ImportError:
        pass

    fb_data = UserFeedbackOut.model_validate(fb).model_dump()
    return {
        **fb_data,
        "analysis": score_out.model_dump() if score_out else None,
    }


@feedback_router.delete("/reset")
def reset_feedback(
    opportunity_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if opportunity_id is not None:
        opp = db.get(Opportunity, opportunity_id)
        if opp is None:
            raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
        res = db.execute(
            delete(UserFeedback).where(UserFeedback.opportunity_id == opportunity_id)
        )
        db.commit()
        deleted_count = int(res.rowcount or 0)
        reanalyzed_count = 0
        try:
            from app.services.intelligence.orchestrator import analyze_single_opportunity

            analyze_single_opportunity(db, opp, commit=True)
            reanalyzed_count = 1
        except ImportError:
            pass
        return {
            "reset": True,
            "deleted_count": deleted_count,
            "reanalyzed_count": reanalyzed_count,
        }

    affected_ids = list(
        db.scalars(select(UserFeedback.opportunity_id).distinct()).all()
    )
    res = db.execute(delete(UserFeedback))
    db.commit()
    deleted_count = int(res.rowcount or 0)
    reanalyzed_count = 0
    if affected_ids:
        try:
            from app.services.intelligence.orchestrator import analyze_opportunities

            stats = analyze_opportunities(db, opportunity_ids=affected_ids)
            reanalyzed_count = int(stats.get("analyzed", len(affected_ids)))
        except ImportError:
            pass
    return {
        "reset": True,
        "deleted_count": deleted_count,
        "reanalyzed_count": reanalyzed_count,
    }


@router.get("/{opportunity_id}/financial-estimate", response_model=FinancialEstimateOut)
def get_financial_estimate(opportunity_id: int, db: Session = Depends(get_db)) -> FinancialEstimateOut:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")

    estimate = db.scalar(
        select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opportunity_id)
    )
    if estimate is None:
        try:
            from app.services.intelligence.orchestrator import analyze_single_opportunity

            analyze_single_opportunity(db, opp, commit=True)
            estimate = db.scalar(
                select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opportunity_id)
            )
        except ImportError:
            pass

    if estimate is None:
        raise HTTPException(status_code=404, detail="Estimación financiera aún no calculada.")
    out = build_financial_estimate_out(estimate)
    assert out is not None
    return out


@router.put("/{opportunity_id}/financial-estimate", response_model=FinancialEstimateOut)
def update_financial_estimate(
    opportunity_id: int,
    payload: FinancialEstimateUpdate,
    db: Session = Depends(get_db),
) -> FinancialEstimateOut:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")

    try:
        from app.services.intelligence.orchestrator import recalculate_with_manual_finance
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Motor de cálculo financiero aún no disponible.",
        ) from exc

    estimate = db.scalar(
        select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opportunity_id)
    )
    if estimate is None:
        estimate = FinancialEstimate(opportunity_id=opportunity_id)
        db.add(estimate)

    update_fields = payload.model_dump(exclude_unset=True)
    for field_name, val in update_fields.items():
        if val is not None or field_name == "budget_includes_tax":
            setattr(estimate, field_name, val)

    if not estimate.tax_doc_type:
        estimate.tax_doc_type = "boleta_honorarios"
    estimate.is_manual_override = True
    db.flush()

    recalculate_with_manual_finance(db, opp, estimate)
    db.commit()
    db.refresh(estimate)

    out = build_financial_estimate_out(estimate)
    assert out is not None
    return out
