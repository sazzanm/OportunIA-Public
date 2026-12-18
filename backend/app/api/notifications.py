from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.tracking import Notification
from app.schemas.hito3_tracking import (
    NotificationOut,
    NotificationPreferencesOut,
    NotificationPreferencesUpdate,
)
from app.services.notifications.service import (
    get_notification_preferences,
    scan_and_emit_notifications,
    update_notification_preferences,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    stmt = select(Notification)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    stmt = stmt.order_by(desc(Notification.created_at), desc(Notification.id)).limit(limit)
    rows = db.scalars(stmt).all()
    return [NotificationOut.model_validate(r) for r in rows]


@router.get("/unread-count")
def get_unread_count(db: Session = Depends(get_db)) -> dict[str, int]:
    count = (
        db.scalar(select(func.count(Notification.id)).where(Notification.is_read.is_(False)))
        or 0
    )
    return {"unread_count": int(count)}


@router.get("/preferences", response_model=NotificationPreferencesOut)
def read_preferences(db: Session = Depends(get_db)) -> NotificationPreferencesOut:
    prefs = get_notification_preferences(db)
    return NotificationPreferencesOut(**prefs)


@router.put("/preferences", response_model=NotificationPreferencesOut)
def save_preferences(
    payload: NotificationPreferencesUpdate,
    db: Session = Depends(get_db),
) -> NotificationPreferencesOut:
    prefs = update_notification_preferences(
        db,
        quiet_hours_enabled=payload.quiet_hours_enabled,
        quiet_hours_start=payload.quiet_hours_start,
        quiet_hours_end=payload.quiet_hours_end,
        enabled_events=payload.enabled_events,
    )
    return NotificationPreferencesOut(**prefs)


@router.post("/scan")
def trigger_notification_scan(db: Session = Depends(get_db)) -> dict[str, int]:
    return scan_and_emit_notifications(db)


@router.post("/read-all")
def mark_all_notifications_read(db: Session = Depends(get_db)) -> dict[str, int]:
    now_utc = datetime.now(timezone.utc)
    unread_rows = db.scalars(select(Notification).where(Notification.is_read.is_(False))).all()
    for row in unread_rows:
        row.is_read = True
        row.read_at = now_utc
    db.commit()
    return {"updated": len(unread_rows), "unread_count": 0}


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
) -> NotificationOut:
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise HTTPException(status_code=404, detail="Notificación no encontrada.")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notif)
    return NotificationOut.model_validate(notif)
