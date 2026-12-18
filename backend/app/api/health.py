from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, object]:
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    ticket_status = settings.get_ticket_status()
    return {
        "status": "ok" if db_ok else "degraded",
        "app": "OportunIA",
        "version": "0.1.0",
        "database_ok": db_ok,
        "timezone": settings.app_timezone,
        "ai_enabled": settings.ai_enabled,
        "sync_enabled": settings.sync_enabled,
        "ticket_configured": ticket_status["configured"],
        "server_time_utc": datetime.now(timezone.utc).isoformat(),
    }
