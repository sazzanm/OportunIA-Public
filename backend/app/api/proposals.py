from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.documents_ai import ProposalDraft
from app.models.opportunity import Opportunity
from app.schemas.hito4_proposals_backups import (
    ProposalDeleteOut,
    ProposalDraftOut,
    ProposalDraftUpdate,
    ProposalGenerateRequest,
    parse_incomplete_fields_json,
)
from app.services.proposals.exporter import export_proposal
from app.services.proposals.generator import extract_incomplete_fields, generate_proposal_draft

router = APIRouter(prefix="/proposals", tags=["proposals"])


def _serialize_draft(draft: ProposalDraft) -> ProposalDraftOut:
    return ProposalDraftOut(
        id=draft.id,
        opportunity_id=draft.opportunity_id,
        submission_id=draft.submission_id,
        draft_type=draft.draft_type,
        title=draft.title,
        content_markdown=draft.content_markdown,
        incomplete_fields=parse_incomplete_fields_json(draft.incomplete_fields_json),
        generation_mode=draft.generation_mode,
        model_name=draft.model_name,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


@router.get("", response_model=list[ProposalDraftOut])
def list_proposals(
    opportunity_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ProposalDraftOut]:
    stmt = select(ProposalDraft).order_by(desc(ProposalDraft.updated_at), desc(ProposalDraft.id))
    if opportunity_id is not None:
        stmt = stmt.where(ProposalDraft.opportunity_id == opportunity_id)
    rows = db.scalars(stmt).all()
    return [_serialize_draft(r) for r in rows]


@router.post("/generate", response_model=ProposalDraftOut)
def generate_proposal(
    payload: ProposalGenerateRequest,
    db: Session = Depends(get_db),
) -> ProposalDraftOut:
    try:
        generated = generate_proposal_draft(
            db,
            opportunity_id=payload.opportunity_id,
            submission_id=payload.submission_id,
            draft_type=payload.draft_type,
            title=payload.title,
            use_ai=payload.use_ai,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    resolved_opp_id = payload.opportunity_id
    if resolved_opp_id is None and payload.submission_id is not None:
        from app.models.tracking import Submission

        sub = db.get(Submission, payload.submission_id)
        if sub is not None:
            resolved_opp_id = sub.opportunity_id

    draft = ProposalDraft(
        opportunity_id=resolved_opp_id,
        submission_id=payload.submission_id,
        draft_type=generated.draft_type,
        title=generated.title,
        content_markdown=generated.content_markdown,
        incomplete_fields_json=json.dumps(generated.incomplete_fields, ensure_ascii=False),
        generation_mode=generated.generation_mode,
        model_name=generated.model_name,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return _serialize_draft(draft)


@router.get("/{draft_id}", response_model=ProposalDraftOut)
def get_proposal(draft_id: int, db: Session = Depends(get_db)) -> ProposalDraftOut:
    draft = db.get(ProposalDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Borrador de propuesta no encontrado.")
    return _serialize_draft(draft)


@router.put("/{draft_id}", response_model=ProposalDraftOut)
def update_proposal(
    draft_id: int,
    payload: ProposalDraftUpdate,
    db: Session = Depends(get_db),
) -> ProposalDraftOut:
    draft = db.get(ProposalDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Borrador de propuesta no encontrado.")

    fields = payload.model_fields_set
    if "title" in fields and payload.title is not None:
        draft.title = payload.title.strip()[:300]
    if "content_markdown" in fields and payload.content_markdown is not None:
        draft.content_markdown = payload.content_markdown
        recalculated = extract_incomplete_fields(payload.content_markdown)
        draft.incomplete_fields_json = json.dumps(recalculated, ensure_ascii=False)

    db.commit()
    db.refresh(draft)
    return _serialize_draft(draft)


@router.delete("/{draft_id}", response_model=ProposalDeleteOut)
def delete_proposal(draft_id: int, db: Session = Depends(get_db)) -> ProposalDeleteOut:
    draft = db.get(ProposalDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Borrador de propuesta no encontrado.")
    db.delete(draft)
    db.commit()
    return ProposalDeleteOut(status="deleted", id=draft_id)


@router.get("/{draft_id}/export")
def export_proposal_endpoint(
    draft_id: int,
    format: str = Query(..., pattern="^(md|docx|pdf|xlsx)$"),
    db: Session = Depends(get_db),
) -> Response:
    draft = db.get(ProposalDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Borrador de propuesta no encontrado.")

    opp = db.get(Opportunity, draft.opportunity_id) if draft.opportunity_id else None
    try:
        content_bytes, media_type, filename = export_proposal(draft, format, opportunity=opp)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return Response(
        content=content_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
