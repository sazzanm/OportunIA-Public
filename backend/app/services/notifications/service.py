from __future__ import annotations

import json
import logging
from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.intelligence import Favorite, OpportunityScore
from app.models.opportunity import Opportunity
from app.models.profile import AppSetting, UserProfile
from app.models.sync import ApiUsage
from app.models.tracking import Notification, Submission
from app.services.mercado_publico.quota import QuotaManager

logger = logging.getLogger(__name__)

PREFERENCES_SETTING_KEY = "notification_preferences"
ACTIVE_STATUSES = ("publicada", "5")

ALL_EVENT_TYPES: list[str] = [
    "closing_deadline",
    "closing_date_changed",
    "status_changed",
    "accreditation_expiring",
    "api_quota_high",
    "api_rate_limited",
    "api_suspended",
    "high_score_opportunity",
    "capital_zero_opportunity",
    "second_call_opportunity",
]

DEFAULT_NOTIFICATION_PREFERENCES: dict[str, Any] = {
    "quiet_hours_enabled": False,
    "quiet_hours_start": "22:00",
    "quiet_hours_end": "07:00",
    "enabled_events": list(ALL_EVENT_TYPES),
}


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_hhmm(raw: str, fallback: time) -> time:
    try:
        parts = raw.strip().split(":")
        return time(hour=int(parts[0]), minute=int(parts[1]))
    except (ValueError, IndexError, AttributeError):
        return fallback


def get_notification_preferences(db: Session) -> dict[str, Any]:
    row = db.get(AppSetting, PREFERENCES_SETTING_KEY)
    prefs = {
        "quiet_hours_enabled": DEFAULT_NOTIFICATION_PREFERENCES["quiet_hours_enabled"],
        "quiet_hours_start": DEFAULT_NOTIFICATION_PREFERENCES["quiet_hours_start"],
        "quiet_hours_end": DEFAULT_NOTIFICATION_PREFERENCES["quiet_hours_end"],
        "enabled_events": list(ALL_EVENT_TYPES),
    }
    if row is None:
        return prefs

    try:
        loaded = json.loads(row.value_json)
    except ValueError:
        return prefs

    if isinstance(loaded, dict):
        if "quiet_hours_enabled" in loaded:
            prefs["quiet_hours_enabled"] = bool(loaded["quiet_hours_enabled"])
        if isinstance(loaded.get("quiet_hours_start"), str):
            prefs["quiet_hours_start"] = loaded["quiet_hours_start"]
        if isinstance(loaded.get("quiet_hours_end"), str):
            prefs["quiet_hours_end"] = loaded["quiet_hours_end"]
        if isinstance(loaded.get("enabled_events"), list):
            prefs["enabled_events"] = [str(ev) for ev in loaded["enabled_events"]]
    return prefs


def update_notification_preferences(
    db: Session,
    *,
    quiet_hours_enabled: bool,
    quiet_hours_start: str,
    quiet_hours_end: str,
    enabled_events: list[str] | None = None,
) -> dict[str, Any]:
    resolved_events = (
        [str(ev) for ev in enabled_events]
        if enabled_events is not None
        else get_notification_preferences(db)["enabled_events"]
    )
    payload = {
        "quiet_hours_enabled": bool(quiet_hours_enabled),
        "quiet_hours_start": quiet_hours_start,
        "quiet_hours_end": quiet_hours_end,
        "enabled_events": resolved_events,
    }
    row = db.get(AppSetting, PREFERENCES_SETTING_KEY)
    serialized = json.dumps(payload, ensure_ascii=False)
    if row is None:
        db.add(
            AppSetting(
                key=PREFERENCES_SETTING_KEY,
                value_json=serialized,
                description="Preferencias de alertas y horario silencioso",
            )
        )
    else:
        row.value_json = serialized
    db.commit()
    return get_notification_preferences(db)


def is_in_quiet_hours(prefs: dict[str, Any], now_local: datetime | None = None) -> bool:
    if not prefs.get("quiet_hours_enabled", False):
        return False

    tz = ZoneInfo(get_settings().app_timezone)
    local_dt = now_local.astimezone(tz) if now_local else datetime.now(tz)
    current = local_dt.time()
    start_t = _parse_hhmm(str(prefs.get("quiet_hours_start", "22:00")), time(22, 0))
    end_t = _parse_hhmm(str(prefs.get("quiet_hours_end", "07:00")), time(7, 0))

    if start_t == end_t:
        return True
    if start_t < end_t:
        return start_t <= current < end_t
    # Cruza medianoche (ej: 22:00 -> 07:00)
    return current >= start_t or current < end_t


def _is_event_enabled(prefs: dict[str, Any], event_type: str) -> bool:
    enabled = prefs.get("enabled_events")
    if enabled is None:
        return True
    return event_type in enabled


def create_notification_if_new(
    db: Session,
    *,
    event_type: str,
    dedup_key: str,
    severity: str,
    title: str,
    message: str,
    opportunity_id: int | None = None,
    action_path: str | None = None,
    commit: bool = False,
) -> Notification | None:
    """Crea una notificación in-app solo si `dedup_key` no existe previamente."""
    safe_key = dedup_key[:180]
    existing = db.scalar(select(Notification).where(Notification.dedup_key == safe_key))
    if existing is not None:
        return None

    prefs = get_notification_preferences(db)
    if not _is_event_enabled(prefs, event_type):
        return None

    # Durante horario silencioso se persisten igual las alertas críticas/in-app;
    # las alertas informativas no urgentes se registran limpiamente sin interrumpir.
    quiet_active = is_in_quiet_hours(prefs)
    clean_message = message
    if quiet_active and severity == "info" and "[Horario silencioso]" not in clean_message:
        clean_message = f"{clean_message} [Horario silencioso]"

    notif = Notification(
        event_type=event_type[:60],
        dedup_key=safe_key,
        severity=severity[:20],
        title=title[:255],
        message=clean_message,
        opportunity_id=opportunity_id,
        action_path=action_path[:255] if action_path else None,
        is_read=False,
    )

    try:
        with db.begin_nested():
            db.add(notif)
            db.flush()
    except IntegrityError:
        return None

    if commit:
        db.commit()
        db.refresh(notif)
    return notif


def _deadline_bucket(hours_left: float) -> tuple[str, str] | None:
    if hours_left <= 0:
        return None
    if hours_left <= 6:
        return ("6h", "danger")
    if hours_left <= 24:
        return ("24h", "danger")
    if hours_left <= 48:
        return ("48h", "warning")
    if hours_left <= 72:
        return ("72h", "info")
    return None


def scan_and_emit_notifications(
    db: Session,
    *,
    now_utc: datetime | None = None,
) -> dict[str, int]:
    """Escanea vencimientos, acreditación, cuota API y oportunidades destacadas."""
    ref_utc = _ensure_utc(now_utc) if now_utc is not None else datetime.now(timezone.utc)
    tz = ZoneInfo(get_settings().app_timezone)
    today_local = ref_utc.astimezone(tz).date()

    counts = {
        "created": 0,
        "deadlines": 0,
        "accreditation": 0,
        "quota": 0,
        "opportunities": 0,
    }

    fav_ids = set(db.scalars(select(Favorite.opportunity_id)).all())
    sub_ids = {
        oid
        for oid in db.scalars(
            select(Submission.opportunity_id).where(Submission.opportunity_id.is_not(None))
        ).all()
        if oid is not None
    }
    tracked_ids = fav_ids | sub_ids

    # 1. Cierres próximos (6h, 24h, 48h, 72h) en oportunidades activas, seguidas o de alto puntaje
    horizon_72h = ref_utc + timedelta(hours=72)
    opp_rows = db.execute(
        select(Opportunity, OpportunityScore)
        .outerjoin(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .where(
            Opportunity.closing_at.is_not(None),
            Opportunity.closing_at > ref_utc,
            Opportunity.closing_at <= horizon_72h,
        )
    ).all()

    for opp, score in opp_rows:
        is_tracked = opp.id in tracked_ids
        is_active = opp.status_code in ACTIVE_STATUSES
        is_relevant = (
            is_active
            and score is not None
            and not score.has_hard_blocker
            and score.total_score >= 50
            and score.primary_category != "irrelevante"
            and score.priority_tier != "poco_relevante"
        )
        if not (is_tracked or is_relevant):
            continue

        closing_utc = _ensure_utc(opp.closing_at)  # type: ignore[arg-type]
        hours_left = (closing_utc - ref_utc).total_seconds() / 3600.0
        bucket_info = _deadline_bucket(hours_left)
        if bucket_info is None:
            continue

        bucket, severity = bucket_info
        closing_iso = closing_utc.isoformat()
        dedup_key = f"closing_{bucket}:{opp.id}:{closing_iso}"
        local_str = closing_utc.astimezone(tz).strftime("%d-%m-%Y %H:%M")
        created = create_notification_if_new(
            db,
            event_type="closing_deadline",
            dedup_key=dedup_key,
            severity=severity,
            title=f"Cierre en menos de {bucket}: {opp.external_code}",
            message=f"'{opp.title[:140]}' cierra el {local_str} ({opp.buyer_name or 'Organismo'}).",
            opportunity_id=opp.id,
            action_path=f"/oportunidades/{opp.id}",
            commit=False,
        )
        if created is not None:
            counts["created"] += 1
            counts["deadlines"] += 1

    # 2. Vencimiento de acreditación Mercado Público (90 / 30 / 7 días)
    profile = db.scalar(select(UserProfile).limit(1))
    if profile is not None and profile.mp_accreditation_valid_until is not None:
        days_left = (profile.mp_accreditation_valid_until - today_local).days
        acc_bucket: str | None = None
        acc_severity = "info"
        if days_left < 0:
            acc_bucket = "expired"
            acc_severity = "danger"
        elif days_left <= 7:
            acc_bucket = "7d"
            acc_severity = "danger"
        elif days_left <= 30:
            acc_bucket = "30d"
            acc_severity = "warning"
        elif days_left <= 90:
            acc_bucket = "90d"
            acc_severity = "info"

        if acc_bucket is not None:
            valid_iso = profile.mp_accreditation_valid_until.isoformat()
            msg = (
                f"La acreditación en Mercado Público venció el {valid_iso}."
                if days_left < 0
                else f"Tu acreditación en Mercado Público vence en {days_left} días ({valid_iso})."
            )
            created = create_notification_if_new(
                db,
                event_type="accreditation_expiring",
                dedup_key=f"accreditation:{acc_bucket}:{valid_iso}",
                severity=acc_severity,
                title="Acreditación Mercado Público próxima a vencer"
                if days_left >= 0
                else "Acreditación Mercado Público vencida",
                message=msg,
                action_path="/configuracion?tab=profile",
                commit=False,
            )
            if created is not None:
                counts["created"] += 1
                counts["accreditation"] += 1

    # 3. Uso alto de cuota API (>= 85%) o APIs suspendidas por 429
    quota = QuotaManager(db)
    budget = quota.daily_budget
    usage_rows = db.scalars(select(ApiUsage).where(ApiUsage.usage_date == today_local)).all()
    used_today = sum(r.requests_count for r in usage_rows)
    if budget > 0 and used_today >= (0.85 * budget):
        pct = round((used_today / budget) * 100, 1)
        severity = "danger" if pct >= 95 else "warning"
        created = create_notification_if_new(
            db,
            event_type="api_quota_high",
            dedup_key=f"quota_high:{today_local.isoformat()}",
            severity=severity,
            title=f"Uso elevado de cuota API ({pct}%)",
            message=f"Se han utilizado {used_today} de {budget} solicitudes diarias permitidas.",
            action_path="/configuracion",
            commit=False,
        )
        if created is not None:
            counts["created"] += 1
            counts["quota"] += 1

    for row in usage_rows:
        if row.is_suspended:
            until_txt = (
                row.rate_limited_until.astimezone(tz).strftime("%d-%m-%Y %H:%M")
                if row.rate_limited_until
                else "nuevo aviso"
            )
            created = create_notification_if_new(
                db,
                event_type="api_suspended",
                dedup_key=f"api_suspended:{today_local.isoformat()}:{row.api_name}",
                severity="danger",
                title=f"API suspendida temporalmente: {row.api_name}",
                message=f"Consultas a {row.api_name} suspendidas por límite 429 hasta {until_txt}.",
                action_path="/configuracion",
                commit=False,
            )
            if created is not None:
                counts["created"] += 1
                counts["quota"] += 1

    # 4. Oportunidades destacadas recién analizadas: alta compatibilidad (>=70), Capital $0, o 2° llamado Compra Ágil
    candidate_rows = db.execute(
        select(Opportunity, OpportunityScore)
        .outerjoin(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .where(
            Opportunity.status_code.in_(ACTIVE_STATUSES),
            (Opportunity.closing_at.is_(None)) | (Opportunity.closing_at > ref_utc),
        )
        .order_by(desc(Opportunity.first_seen_at))
    ).all()

    for opp, score in candidate_rows:
        if score is not None and score.total_score >= 70 and not score.has_hard_blocker:
            created = create_notification_if_new(
                db,
                event_type="high_score_opportunity",
                dedup_key=f"high_score:{opp.id}",
                severity="success",
                title=f"Alta compatibilidad ({round(score.total_score)} pts): {opp.external_code}",
                message=f"'{opp.title[:140]}' obtuvo puntaje {round(score.total_score, 1)}/100 sin bloqueos.",
                opportunity_id=opp.id,
                action_path=f"/oportunidades/{opp.id}",
                commit=False,
            )
            if created is not None:
                counts["created"] += 1
                counts["opportunities"] += 1

        if score is not None and score.capital_zero_eligible and not score.has_hard_blocker:
            created = create_notification_if_new(
                db,
                event_type="capital_zero_opportunity",
                dedup_key=f"capital_zero:{opp.id}",
                severity="info",
                title=f"Oportunidad Capital $0: {opp.external_code}",
                message=f"'{opp.title[:140]}' es viable con $0 de capital de trabajo inicial.",
                opportunity_id=opp.id,
                action_path=f"/oportunidades/{opp.id}",
                commit=False,
            )
            if created is not None:
                counts["created"] += 1
                counts["opportunities"] += 1

        if (
            opp.mechanism == "compra_agil"
            and opp.call_number == 2
            and (
                score is None
                or (
                    not score.has_hard_blocker
                    and score.total_score >= 40
                    and score.primary_category != "irrelevante"
                )
            )
        ):
            created = create_notification_if_new(
                db,
                event_type="second_call_opportunity",
                dedup_key=f"second_call:{opp.id}",
                severity="info",
                title=f"2° llamado Compra Ágil: {opp.external_code}",
                message=f"'{opp.title[:140]}' se encuentra en segundo llamado (menor competencia esperada).",
                opportunity_id=opp.id,
                action_path=f"/oportunidades/{opp.id}",
                commit=False,
            )
            if created is not None:
                counts["created"] += 1
                counts["opportunities"] += 1

    db.commit()
    return counts
