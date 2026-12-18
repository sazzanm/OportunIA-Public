from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.profile import AppSetting
from app.schemas.api import SettingsUpdate
from app.services.mercado_publico.quota import QuotaManager

router = APIRouter(prefix="/settings", tags=["settings"])


def _read_settings_map(db: Session) -> dict[str, object]:
    rows = db.scalars(select(AppSetting)).all()
    parsed: dict[str, object] = {}
    for row in rows:
        try:
            parsed[row.key] = json.loads(row.value_json)
        except ValueError:
            parsed[row.key] = row.value_json
    return parsed


@router.get("")
def get_app_settings(db: Session = Depends(get_db)) -> dict[str, object]:
    env_settings = get_settings()
    stored = _read_settings_map(db)
    quota = QuotaManager(db)
    return {
        "ticket": env_settings.get_ticket_status(),
        "timezone": env_settings.app_timezone,
        "ai_enabled": env_settings.ai_enabled,
        "ollama_base_url": env_settings.ollama_base_url,
        "sync_enabled": env_settings.sync_enabled,
        "daily_request_budget": stored.get("daily_request_budget", env_settings.daily_request_budget),
        "manual_request_reserve": stored.get("manual_request_reserve", env_settings.manual_request_reserve),
        "sync_compra_agil_minutes": stored.get("sync_compra_agil_minutes", 15),
        "sync_licitaciones_minutes": stored.get("sync_licitaciones_minutes", 30),
        "honorarios_retention_rates": stored.get(
            "honorarios_retention_rates",
            {"2026": "15.25", "2027": "16.00", "2028": "17.00"},
        ),
        "score_weights": stored.get("score_weights", {}),
        "quota_summary": quota.get_summary(),
    }


@router.put("")
def update_app_settings(payload: SettingsUpdate, db: Session = Depends(get_db)) -> dict[str, object]:
    updates: dict[str, object] = {
        "daily_request_budget": payload.daily_request_budget,
        "manual_request_reserve": payload.manual_request_reserve,
        "sync_compra_agil_minutes": payload.sync_compra_agil_minutes,
        "sync_licitaciones_minutes": payload.sync_licitaciones_minutes,
        "honorarios_retention_rates": payload.honorarios_retention_rates,
    }
    if payload.score_weights is not None:
        updates["score_weights"] = payload.score_weights

    for key, val in updates.items():
        row = db.get(AppSetting, key)
        serialized = json.dumps(val, ensure_ascii=False)
        if row is None:
            db.add(AppSetting(key=key, value_json=serialized))
        else:
            row.value_json = serialized

    db.commit()
    return get_app_settings(db)
