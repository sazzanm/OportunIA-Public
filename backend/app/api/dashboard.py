from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.intelligence import Favorite, KeywordCategory, OpportunityScore
from app.models.opportunity import Opportunity
from app.models.profile import UserProfile
from app.models.sync import SyncRun
from app.schemas.api import OpportunitySummaryOut
from app.schemas.hito2 import OpportunitySummaryHito2Out, build_analysis_summary
from app.services.mercado_publico.normalizer import REGION_CODE_TO_NAME
from app.services.mercado_publico.quota import QuotaManager

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

ACTIVE_STATUSES = ("publicada", "5")


def _serialize_summary_hito2(
    opp: Opportunity,
    score: OpportunityScore | None,
    fav: Favorite | None,
) -> dict[str, object]:
    base = OpportunitySummaryOut.model_validate(opp).model_dump()
    return OpportunitySummaryHito2Out(
        **base,
        analysis=build_analysis_summary(score),
        is_favorite=fav is not None,
    ).model_dump()


@router.get("/summary")
def dashboard_summary(db: Session = Depends(get_db)) -> dict[str, object]:
    settings = get_settings()
    tz = ZoneInfo(settings.app_timezone)
    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(tz)
    today_start_utc = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    in_24h = now_utc + timedelta(hours=24)
    in_72h = now_utc + timedelta(hours=72)

    total_opportunities = db.scalar(select(func.count(Opportunity.id))) or 0
    active_count = (
        db.scalar(
            select(func.count(Opportunity.id)).where(Opportunity.status_code.in_(ACTIVE_STATUSES))
        )
        or 0
    )
    new_today = (
        db.scalar(
            select(func.count(Opportunity.id)).where(Opportunity.first_seen_at >= today_start_utc)
        )
        or 0
    )
    compra_agil_active = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.mechanism == "compra_agil",
                Opportunity.status_code.in_(ACTIVE_STATUSES),
            )
        )
        or 0
    )
    licitaciones_active = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.mechanism == "licitacion",
                Opportunity.status_code.in_(ACTIVE_STATUSES),
            )
        )
        or 0
    )
    second_call_active = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.mechanism == "compra_agil",
                Opportunity.status_code.in_(ACTIVE_STATUSES),
                Opportunity.call_number == 2,
            )
        )
        or 0
    )
    closing_24h = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.status_code.in_(ACTIVE_STATUSES),
                Opportunity.closing_at.is_not(None),
                Opportunity.closing_at >= now_utc,
                Opportunity.closing_at <= in_24h,
            )
        )
        or 0
    )
    closing_72h = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.status_code.in_(ACTIVE_STATUSES),
                Opportunity.closing_at.is_not(None),
                Opportunity.closing_at >= now_utc,
                Opportunity.closing_at <= in_72h,
            )
        )
        or 0
    )
    pending_detail = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.status_code.in_(ACTIVE_STATUSES),
                Opportunity.detail_fetched.is_(False),
            )
        )
        or 0
    )

    # Contadores de inteligencia comercial (Hito 2)
    compatible_count = (
        db.scalar(
            select(func.count(Opportunity.id))
            .join(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
            .where(
                Opportunity.status_code.in_(ACTIVE_STATUSES),
                OpportunityScore.has_hard_blocker.is_(False),
                OpportunityScore.priority_tier != "poco_relevante",
            )
        )
        or 0
    )
    capital_zero_count = (
        db.scalar(
            select(func.count(Opportunity.id))
            .join(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
            .where(
                Opportunity.status_code.in_(ACTIVE_STATUSES),
                OpportunityScore.capital_zero_eligible.is_(True),
                OpportunityScore.has_hard_blocker.is_(False),
                OpportunityScore.priority_tier != "poco_relevante",
            )
        )
        or 0
    )
    irrelevant_count = (
        db.scalar(
            select(func.count(Opportunity.id))
            .join(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
            .where(
                Opportunity.status_code.in_(ACTIVE_STATUSES),
                OpportunityScore.priority_tier == "poco_relevante",
            )
        )
        or 0
    )

    # Top 5 prioridad de hoy (viables, sin bloqueos duros, ordenadas por score)
    today_priority_rows = db.execute(
        select(Opportunity, OpportunityScore, Favorite)
        .join(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .outerjoin(Favorite, Favorite.opportunity_id == Opportunity.id)
        .where(
            Opportunity.status_code.in_(ACTIVE_STATUSES),
            OpportunityScore.has_hard_blocker.is_(False),
            OpportunityScore.priority_tier != "poco_relevante",
        )
        .order_by(
            desc(OpportunityScore.total_score),
            Opportunity.closing_at.is_(None),
            asc(Opportunity.closing_at),
            desc(Opportunity.id),
        )
        .limit(5)
    ).all()

    # Top 12 recomendadas ordenadas por score descendente (con fallback a cierre próximo)
    recommended_rows = db.execute(
        select(Opportunity, OpportunityScore, Favorite)
        .outerjoin(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .outerjoin(Favorite, Favorite.opportunity_id == Opportunity.id)
        .where(Opportunity.status_code.in_(ACTIVE_STATUSES))
        .order_by(
            OpportunityScore.total_score.is_(None),
            desc(OpportunityScore.total_score),
            Opportunity.closing_at.is_(None),
            asc(Opportunity.closing_at),
            desc(Opportunity.last_synced_at),
        )
        .limit(12)
    ).all()

    # Distribuciones reales para gráficos
    mech_rows = db.execute(
        select(Opportunity.mechanism, func.count(Opportunity.id)).group_by(Opportunity.mechanism)
    ).all()
    by_mechanism = [
        {
            "mechanism": "Compra Ágil" if m == "compra_agil" else "Licitaciones",
            "count": count,
        }
        for m, count in mech_rows
    ]

    reg_rows = db.execute(
        select(Opportunity.region_code, Opportunity.region_name, func.count(Opportunity.id))
        .group_by(Opportunity.region_code, Opportunity.region_name)
        .order_by(desc(func.count(Opportunity.id)))
        .limit(8)
    ).all()
    by_region = [
        {
            "region": rname or (REGION_CODE_TO_NAME.get(rcode) if rcode else "Sin región"),
            "count": count,
        }
        for rcode, rname, count in reg_rows
    ]

    cat_names = {
        cat.slug: cat.name
        for cat in db.scalars(select(KeywordCategory)).all()
    }
    cat_rows = db.execute(
        select(OpportunityScore.primary_category, func.count(OpportunityScore.opportunity_id))
        .where(
            OpportunityScore.primary_category.is_not(None),
            OpportunityScore.priority_tier != "poco_relevante",
        )
        .group_by(OpportunityScore.primary_category)
        .order_by(desc(func.count(OpportunityScore.opportunity_id)))
    ).all()
    by_category = [
        {
            "category": slug,
            "name": cat_names.get(slug, slug),
            "count": count,
        }
        for slug, count in cat_rows
        if slug
    ]

    # Alertas reales "Requieren tu atención"
    attention_items: list[dict[str, object]] = []
    ticket_configured = bool(settings.get_ticket_status()["configured"])
    if not ticket_configured:
        attention_items.append(
            {
                "severity": "warning",
                "title": "Ticket de Mercado Público no configurado",
                "description": "Agrega MERCADO_PUBLICO_TICKET en .env para habilitar las consultas y sincronizaciones reales.",
                "action_path": "/configuracion",
            }
        )

    profile = db.scalar(select(UserProfile).limit(1))
    days_to_accreditation: int | None = None
    if profile and profile.mp_accreditation_valid_until:
        days_to_accreditation = (profile.mp_accreditation_valid_until - now_local.date()).days
        if days_to_accreditation <= 90:
            attention_items.append(
                {
                    "severity": "warning" if days_to_accreditation <= 30 else "info",
                    "title": f"Acreditación de proveedor vence en {days_to_accreditation} días",
                    "description": f"Vigencia registrada hasta el {profile.mp_accreditation_valid_until.strftime('%d-%m-%Y')}.",
                    "action_path": "/configuracion",
                }
            )

    if closing_24h > 0:
        attention_items.append(
            {
                "severity": "danger",
                "title": f"{closing_24h} oportunidades activas vencen en menos de 24 horas",
                "description": "Revisa plazos y antecedentes antes del cierre oficial.",
                "action_path": "/radar?closing_within_hours=24",
            }
        )

    if pending_detail > 0:
        attention_items.append(
            {
                "severity": "info",
                "title": f"{pending_detail} procesos activos aún tienen solo resumen",
                "description": "Puedes cargar el detalle oficial bajo demanda para inspeccionar ítems y adjuntos.",
                "action_path": "/radar",
            }
        )

    last_sync = db.scalar(
        select(SyncRun)
        .where(SyncRun.status.in_(("success", "partial")))
        .order_by(desc(SyncRun.finished_at))
        .limit(1)
    )
    quota = QuotaManager(db)

    return {
        "ticket_configured": ticket_configured,
        "last_sync_at": (last_sync.finished_at or last_sync.started_at).isoformat() if last_sync else None,
        "quota": quota.get_summary(),
        "compatible_count": compatible_count,
        "capital_zero_count": capital_zero_count,
        "irrelevant_count": irrelevant_count,
        "kpis": {
            "total_opportunities": total_opportunities,
            "active_count": active_count,
            "new_today": new_today,
            "compra_agil_active": compra_agil_active,
            "licitaciones_active": licitaciones_active,
            "second_call_active": second_call_active,
            "closing_24h": closing_24h,
            "closing_72h": closing_72h,
            "pending_detail": pending_detail,
            "days_to_accreditation": days_to_accreditation,
            "compatible_count": compatible_count,
            "capital_zero_count": capital_zero_count,
            "irrelevant_count": irrelevant_count,
        },
        "today_priority": [
            _serialize_summary_hito2(opp, score, fav)
            for opp, score, fav in today_priority_rows
        ],
        "recommended": [
            _serialize_summary_hito2(opp, score, fav)
            for opp, score, fav in recommended_rows
        ],
        "attention_items": attention_items,
        "charts": {
            "by_mechanism": by_mechanism,
            "by_region": by_region,
            "by_category": by_category,
        },
    }
