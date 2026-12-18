from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, select

from app.api import (
    ai,
    analysis,
    backups,
    calendar,
    dashboard,
    documents,
    favorites,
    health,
    integrations,
    keywords,
    market,
    notifications,
    opportunities,
    profile,
    proposals,
    scheduler as scheduler_api,
    settings as settings_api,
    submissions,
    sync,
)
from app.core.config import get_settings
from app.core.security import ALLOWED_CORS_ORIGINS, LocalHostGuardMiddleware, configure_logging
from app.database.seed import seed_initial_data
from app.database.session import get_engine, get_session_factory
from app.models.sync import SyncRun
from app.tasks.scheduler import get_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_settings()
    configure_logging(cfg.get_ticket_value)
    engine = get_engine()
    inspector = inspect(engine)
    has_profile_table = inspector.has_table("user_profile")
    has_sync_runs_table = inspector.has_table("sync_runs")
    if has_profile_table or has_sync_runs_table:
        with get_session_factory()() as db:
            if has_profile_table:
                seed_initial_data(db)
            if has_sync_runs_table:
                stale_runs = db.scalars(
                    select(SyncRun).where(SyncRun.status == "running")
                ).all()
                if stale_runs:
                    now_utc = datetime.now(timezone.utc)
                    for run in stale_runs:
                        run.status = "interrupted"
                        run.stage = "interrupted"
                        run.progress_message = "Interrumpida por reinicio del servidor."
                        run.finished_at = now_utc
                    db.commit()

    scheduler_started = False
    if cfg.sync_enabled and "pytest" not in sys.modules:
        get_scheduler().start()
        scheduler_started = True
    try:
        yield
    finally:
        if scheduler_started:
            get_scheduler().shutdown()


def create_app() -> FastAPI:
    app = FastAPI(
        title="OportunIA API",
        version="0.1.0",
        description="API local de inteligencia comercial para Mercado Público Chile.",
        lifespan=lifespan,
    )

    app.add_middleware(LocalHostGuardMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(integrations.router, prefix="/api")
    app.include_router(sync.router, prefix="/api")
    app.include_router(dashboard.router, prefix="/api")
    app.include_router(opportunities.router, prefix="/api")
    app.include_router(opportunities.feedback_router, prefix="/api")
    app.include_router(profile.router, prefix="/api")
    app.include_router(settings_api.router, prefix="/api")
    app.include_router(keywords.router, prefix="/api")
    app.include_router(favorites.router, prefix="/api")
    app.include_router(analysis.router, prefix="/api")
    app.include_router(submissions.router, prefix="/api")
    app.include_router(calendar.router, prefix="/api")
    app.include_router(notifications.router, prefix="/api")
    app.include_router(scheduler_api.router, prefix="/api")
    app.include_router(market.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    app.include_router(ai.router, prefix="/api")
    app.include_router(proposals.router, prefix="/api")
    app.include_router(backups.router, prefix="/api")

    return app


app = create_app()
