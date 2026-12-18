from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import redact_secrets
from app.database.session import get_db
from app.models.documents_ai import AiAnalysis
from app.schemas.hito4_docs_ai import (
    AiAnalysisOut,
    AiAnalyzeRequest,
    AiConfigUpdate,
    AiStatusOut,
    StructuredOpportunityAnalysis,
)
from app.services.ai.ollama_client import (
    AiConfigError,
    analyze_opportunity_structured,
    detect_local_ai_environment,
    list_opportunity_analyses,
    update_ai_config,
)

router = APIRouter(prefix="/ai", tags=["ai"])


def _safe_json_list(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
    except ValueError:
        pass
    return []


def _serialize_analysis(record: AiAnalysis) -> AiAnalysisOut:
    ticket = get_settings().get_ticket_value()
    raw_structured = redact_secrets(record.structured_result_json or "{}", [ticket])
    try:
        structured = StructuredOpportunityAnalysis.model_validate_json(raw_structured)
    except Exception:
        structured = StructuredOpportunityAnalysis()

    flags = _safe_json_list(redact_secrets(record.injection_flags_json, [ticket]))
    evidences = _safe_json_list(redact_secrets(record.evidences_json, [ticket]))

    return AiAnalysisOut(
        id=record.id,
        opportunity_id=record.opportunity_id,
        document_id=record.document_id,
        analysis_mode=record.analysis_mode,
        model_name=record.model_name,
        prompt_version=record.prompt_version,
        confidence=record.confidence,
        injection_detected=record.injection_detected,
        injection_flags=flags,
        structured_result=structured,
        evidences=evidences,
        created_at=record.created_at,
    )


@router.get("/status", response_model=AiStatusOut)
def get_ai_status(db: Session = Depends(get_db)) -> AiStatusOut:
    return detect_local_ai_environment(db)


@router.put("/config", response_model=AiStatusOut)
def put_ai_config(
    payload: AiConfigUpdate,
    db: Session = Depends(get_db),
) -> AiStatusOut:
    try:
        return update_ai_config(
            db,
            ai_enabled=payload.ai_enabled,
            ollama_base_url=payload.ollama_base_url,
            ollama_model=payload.ollama_model,
        )
    except AiConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/opportunities/{opportunity_id}/analyze", response_model=AiAnalysisOut)
def post_analyze_opportunity(
    opportunity_id: int,
    payload: AiAnalyzeRequest,
    db: Session = Depends(get_db),
) -> AiAnalysisOut:
    try:
        record = analyze_opportunity_structured(
            db,
            opportunity_id=opportunity_id,
            document_id=payload.document_id,
            use_ollama=payload.use_ollama,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _serialize_analysis(record)


@router.get("/opportunities/{opportunity_id}/analyses", response_model=list[AiAnalysisOut])
def get_opportunity_analyses(
    opportunity_id: int,
    db: Session = Depends(get_db),
) -> list[AiAnalysisOut]:
    try:
        records = list_opportunity_analyses(db, opportunity_id=opportunity_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [_serialize_analysis(r) for r in records]
