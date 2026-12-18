from __future__ import annotations

import json

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.intelligence import Favorite, OpportunityScore, PersonalNote, SavedSearch
from app.models.opportunity import Opportunity
from app.schemas.api import OpportunitySummaryOut
from app.schemas.hito2 import (
    FavoriteOut,
    SavedSearchCreate,
    SavedSearchOut,
    build_analysis_summary,
    safe_json_dict,
)

router = APIRouter(tags=["favorites"])


class FavoriteToggleIn(BaseModel):
    tag: str | None = Field(default=None, max_length=60)


@router.get("/favorites", response_model=list[FavoriteOut])
def list_favorites(db: Session = Depends(get_db)) -> list[FavoriteOut]:
    rows = db.execute(
        select(Favorite, Opportunity, OpportunityScore)
        .join(Opportunity, Favorite.opportunity_id == Opportunity.id)
        .outerjoin(OpportunityScore, OpportunityScore.opportunity_id == Opportunity.id)
        .order_by(desc(Favorite.created_at), desc(Favorite.id))
    ).all()

    opp_ids = [opp.id for _, opp, _ in rows]
    note_counts: dict[int, int] = {}
    if opp_ids:
        note_rows = db.execute(
            select(PersonalNote.opportunity_id, func.count(PersonalNote.id))
            .where(PersonalNote.opportunity_id.in_(opp_ids))
            .group_by(PersonalNote.opportunity_id)
        ).all()
        note_counts = {opp_id: int(cnt) for opp_id, cnt in note_rows}

    result: list[FavoriteOut] = []
    for fav, opp, score in rows:
        base = OpportunitySummaryOut.model_validate(opp).model_dump()
        result.append(
            FavoriteOut(
                **base,
                analysis=build_analysis_summary(score),
                is_favorite=True,
                opportunity_id=opp.id,
                tag=fav.tag,
                favorited_at=fav.created_at,
                note_count=note_counts.get(opp.id, 0),
            )
        )
    return result


@router.post("/favorites/{opportunity_id}/toggle")
def toggle_favorite(
    opportunity_id: int,
    payload: FavoriteToggleIn | None = Body(default=None),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    opp = db.get(Opportunity, opportunity_id)
    if opp is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")

    existing = db.scalar(
        select(Favorite).where(Favorite.opportunity_id == opportunity_id)
    )
    if existing is not None:
        db.delete(existing)
        db.commit()
        return {"opportunity_id": opportunity_id, "is_favorite": False}

    fav = Favorite(
        opportunity_id=opportunity_id,
        tag=payload.tag.strip() if payload and payload.tag else None,
    )
    db.add(fav)
    db.commit()
    return {"opportunity_id": opportunity_id, "is_favorite": True}


@router.get("/saved-searches", response_model=list[SavedSearchOut])
def list_saved_searches(db: Session = Depends(get_db)) -> list[SavedSearchOut]:
    rows = db.scalars(select(SavedSearch).order_by(desc(SavedSearch.created_at), desc(SavedSearch.id))).all()
    return [
        SavedSearchOut(
            id=row.id,
            name=row.name,
            filters=safe_json_dict(row.filters_json),
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/saved-searches", response_model=SavedSearchOut)
def create_saved_search(
    payload: SavedSearchCreate,
    db: Session = Depends(get_db),
) -> SavedSearchOut:
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="El nombre de la búsqueda guardada no puede estar vacío.")

    existing = db.scalar(select(SavedSearch).where(SavedSearch.name == clean_name))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Ya existe una búsqueda guardada con ese nombre.")

    saved = SavedSearch(
        name=clean_name,
        filters_json=json.dumps(payload.filters, ensure_ascii=False),
    )
    db.add(saved)
    db.commit()
    db.refresh(saved)
    return SavedSearchOut(
        id=saved.id,
        name=saved.name,
        filters=safe_json_dict(saved.filters_json),
        created_at=saved.created_at,
    )


@router.delete("/saved-searches/{search_id}")
def delete_saved_search(search_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    saved = db.get(SavedSearch, search_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="Búsqueda guardada no encontrada.")
    db.delete(saved)
    db.commit()
    return {"deleted": True, "id": search_id}
