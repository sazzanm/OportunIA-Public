from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.sync import SyncCheckpoint, SyncRun
from app.schemas.api import SyncRunRequest
from app.schemas.hito2 import SyncRunHito2Out
from app.services.mercado_publico.quota import QuotaManager
from app.services.synchronization.sync_service import SyncAlreadyRunningError, start_sync_background

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post("/run", response_model=SyncRunHito2Out)
def run_sync(payload: SyncRunRequest, db: Session = Depends(get_db)) -> SyncRunHito2Out:
    try:
        run = start_sync_background(
            source=payload.source,
            trigger="manual",
            max_pages=payload.max_pages,
            enrich_limit=payload.enrich_limit,
            region=payload.region,
            db=db,
        )
    except SyncAlreadyRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return SyncRunHito2Out.model_validate(run)


@router.get("/status")
def sync_status(db: Session = Depends(get_db)) -> dict[str, object]:
    quota = QuotaManager(db)
    runs = db.scalars(select(SyncRun).order_by(desc(SyncRun.started_at), desc(SyncRun.id)).limit(10)).all()
    checkpoints = db.scalars(select(SyncCheckpoint)).all()

    active_run_row = db.scalar(
        select(SyncRun).where(SyncRun.status == "running").order_by(desc(SyncRun.started_at)).limit(1)
    )

    last_effective = next(
        (r.finished_at or r.started_at for r in runs if r.status in ("success", "partial")),
        None,
    )

    return {
        "active_run": SyncRunHito2Out.model_validate(active_run_row).model_dump() if active_run_row else None,
        "last_effective_sync_at": last_effective.isoformat() if last_effective else None,
        "quota": quota.get_summary(),
        "checkpoints": [
            {
                "source": cp.source,
                "last_successful_at": cp.last_successful_at.isoformat() if cp.last_successful_at else None,
                "cursor_iso": cp.cursor_iso,
                "last_page_processed": cp.last_page_processed,
            }
            for cp in checkpoints
        ],
        "recent_runs": [SyncRunHito2Out.model_validate(r).model_dump() for r in runs],
    }


@router.post("/quota/clear-suspension")
def clear_quota_suspension(db: Session = Depends(get_db)) -> dict[str, object]:
    from app.models.sync import ApiUsage

    rows = db.query(ApiUsage).filter(ApiUsage.is_suspended.is_(True)).all()
    for row in rows:
        row.is_suspended = False
        row.rate_limited_until = None
    db.commit()
    return {"cleared": len(rows), "quota": QuotaManager(db).get_summary()}
