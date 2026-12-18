from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.intelligence import Favorite, OpportunityScore
from app.models.opportunity import Opportunity
from app.models.profile import UserProfile
from app.models.tracking import Submission, TaskItem
from app.schemas.hito3_tracking import CalendarEventOut

router = APIRouter(prefix="/calendar", tags=["calendar"])

ACTIVE_STATUSES = ("publicada", "5")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_bound(raw: str | None, *, is_end: bool, tz: ZoneInfo) -> datetime | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    try:
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            parsed_date = date.fromisoformat(text)
            bound_time = time(23, 59, 59, 999999) if is_end else time(0, 0, 0)
            return datetime.combine(parsed_date, bound_time, tzinfo=tz).astimezone(timezone.utc)
        parsed_dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed_dt.tzinfo is None:
            parsed_dt = parsed_dt.replace(tzinfo=tz)
        return parsed_dt.astimezone(timezone.utc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Fecha/hora inválida: {raw}") from exc


def _collect_calendar_events(db: Session) -> list[CalendarEventOut]:
    settings = get_settings()
    tz = ZoneInfo(settings.app_timezone)
    events: list[CalendarEventOut] = []

    submissions = db.scalars(select(Submission)).all()
    favorites = db.scalars(select(Favorite)).all()
    top_active_opps = db.scalars(
        select(Opportunity)
        .outerjoin(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .where(Opportunity.status_code.in_(ACTIVE_STATUSES))
        .order_by(
            OpportunityScore.total_score.is_(None),
            desc(OpportunityScore.total_score),
            Opportunity.closing_at.is_(None),
            asc(Opportunity.closing_at),
        )
        .limit(20)
    ).all()

    sub_opp_ids = {s.opportunity_id for s in submissions if s.opportunity_id is not None}
    fav_opp_ids = {f.opportunity_id for f in favorites}
    top_opp_ids = {o.id for o in top_active_opps}
    relevant_opp_ids = sub_opp_ids | fav_opp_ids | top_opp_ids

    opp_map: dict[int, Opportunity] = {o.id: o for o in top_active_opps}
    missing_opp_ids = relevant_opp_ids - set(opp_map.keys())
    if missing_opp_ids:
        for opp in db.scalars(select(Opportunity).where(Opportunity.id.in_(missing_opp_ids))).all():
            opp_map[opp.id] = opp

    seen_closing_opp_ids: set[int] = set()

    # 1. Cierres y pagos esperados desde postulaciones
    for sub in submissions:
        linked_opp = opp_map.get(sub.opportunity_id) if sub.opportunity_id else None
        closing_dt = sub.deadline_at or (linked_opp.closing_at if linked_opp else None)
        if closing_dt is not None:
            if sub.opportunity_id is not None:
                seen_closing_opp_ids.add(sub.opportunity_id)
            events.append(
                CalendarEventOut(
                    id=f"closing-sub-{sub.id}",
                    event_type="closing",
                    title=f"Cierre postulación: {sub.title}",
                    start_at=_ensure_utc(closing_dt),
                    opportunity_id=sub.opportunity_id,
                    submission_id=sub.id,
                    severity="warning",
                    description=f"Etapa actual: {sub.stage}",
                    action_path="/postulaciones",
                )
            )

        if sub.expected_payment_at is not None:
            events.append(
                CalendarEventOut(
                    id=f"payment-sub-{sub.id}",
                    event_type="payment",
                    title=f"Pago esperado: {sub.title}",
                    start_at=_ensure_utc(sub.expected_payment_at),
                    opportunity_id=sub.opportunity_id,
                    submission_id=sub.id,
                    severity="success",
                    description=f"Estado pago: {sub.payment_status}",
                    action_path="/postulaciones",
                )
            )

    # 2. Cierres, preguntas y respuestas de oportunidades seguidas / favoritas / top-20
    for opp_id in sorted(relevant_opp_ids):
        opp = opp_map.get(opp_id)
        if opp is None:
            continue

        if opp.closing_at is not None and opp.id not in seen_closing_opp_ids:
            seen_closing_opp_ids.add(opp.id)
            is_fav = opp.id in fav_opp_ids
            events.append(
                CalendarEventOut(
                    id=f"closing-opp-{opp.id}",
                    event_type="closing",
                    title=f"Cierre {'★ ' if is_fav else ''}{opp.external_code}: {opp.title[:100]}",
                    start_at=_ensure_utc(opp.closing_at),
                    opportunity_id=opp.id,
                    severity="warning" if is_fav else "info",
                    description=opp.buyer_name,
                    action_path=f"/oportunidades/{opp.id}",
                )
            )

        if opp.questions_end_at is not None:
            events.append(
                CalendarEventOut(
                    id=f"questions-opp-{opp.id}",
                    event_type="questions",
                    title=f"Fin preguntas {opp.external_code}: {opp.title[:90]}",
                    start_at=_ensure_utc(opp.questions_end_at),
                    opportunity_id=opp.id,
                    severity="info",
                    description=opp.buyer_name,
                    action_path=f"/oportunidades/{opp.id}",
                )
            )

        if opp.answers_at is not None:
            events.append(
                CalendarEventOut(
                    id=f"answers-opp-{opp.id}",
                    event_type="answers",
                    title=f"Publicación respuestas {opp.external_code}: {opp.title[:90]}",
                    start_at=_ensure_utc(opp.answers_at),
                    opportunity_id=opp.id,
                    severity="info",
                    description=opp.buyer_name,
                    action_path=f"/oportunidades/{opp.id}",
                )
            )

    # 3. Tareas con fecha límite
    tasks = db.scalars(select(TaskItem).where(TaskItem.due_at.is_not(None))).all()
    for task in tasks:
        if task.due_at is None:
            continue
        events.append(
            CalendarEventOut(
                id=f"task-{task.id}",
                event_type="task",
                title=f"Tarea: {task.title}",
                start_at=_ensure_utc(task.due_at),
                opportunity_id=task.opportunity_id,
                submission_id=task.submission_id,
                task_id=task.id,
                severity="warning" if (task.priority == "alta" and not task.is_completed) else "info",
                description=task.notes,
                action_path="/postulaciones",
            )
        )

    # 4. Vencimiento de acreditación Mercado Público
    profile = db.scalar(select(UserProfile).limit(1))
    if profile is not None and profile.mp_accreditation_valid_until is not None:
        acc_dt = datetime.combine(
            profile.mp_accreditation_valid_until,
            time(9, 0),
            tzinfo=tz,
        ).astimezone(timezone.utc)
        events.append(
            CalendarEventOut(
                id=f"accreditation-{profile.id}",
                event_type="accreditation",
                title="Vencimiento acreditación Mercado Público",
                start_at=acc_dt,
                all_day=True,
                severity="danger",
                description=f"Acreditación vigente hasta {profile.mp_accreditation_valid_until.isoformat()}",
                action_path="/configuracion?tab=profile",
            )
        )

    events.sort(key=lambda ev: ev.start_at)
    return events


def _escape_ics_text(value: str | None) -> str:
    if not value:
        return ""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


@router.get("/events", response_model=list[CalendarEventOut])
def list_calendar_events(
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CalendarEventOut]:
    tz = ZoneInfo(get_settings().app_timezone)
    start_dt = _parse_bound(start, is_end=False, tz=tz)
    end_dt = _parse_bound(end, is_end=True, tz=tz)

    allowed_types: set[str] | None = None
    if event_type and event_type.strip():
        allowed_types = {part.strip().lower() for part in event_type.split(",") if part.strip()}
        if "delivery" in allowed_types:
            allowed_types.add("payment")

    events = _collect_calendar_events(db)
    filtered: list[CalendarEventOut] = []
    for ev in events:
        if start_dt is not None and ev.start_at < start_dt:
            continue
        if end_dt is not None and ev.start_at > end_dt:
            continue
        if allowed_types is not None and ev.event_type.lower() not in allowed_types:
            continue
        filtered.append(ev)
    return filtered


@router.get("/export.ics")
def export_calendar_ics(db: Session = Depends(get_db)) -> Response:
    tz = ZoneInfo(get_settings().app_timezone)
    events = _collect_calendar_events(db)
    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//OportunIA//Calendario Comercial//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:OportunIA Calendario",
    ]

    for ev in events:
        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:{ev.id}@oportunia.local")
        lines.append(f"DTSTAMP:{now_stamp}")
        if ev.all_day:
            local_date = ev.start_at.astimezone(tz).date()
            lines.append(f"DTSTART;VALUE=DATE:{local_date.strftime('%Y%m%d')}")
        else:
            lines.append(f"DTSTART:{ev.start_at.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}")
        lines.append(f"SUMMARY:{_escape_ics_text(ev.title)}")
        if ev.description:
            lines.append(f"DESCRIPTION:{_escape_ics_text(ev.description)}")
        lines.append(f"CATEGORIES:{_escape_ics_text(ev.event_type.upper())}")
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    ics_content = "\r\n".join(lines) + "\r\n"

    return Response(
        content=ics_content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="oportunia-calendario.ics"'},
    )
