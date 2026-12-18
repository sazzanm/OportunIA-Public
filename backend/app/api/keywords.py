from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.seed_keywords import normalize_spanish
from app.database.session import get_db
from app.models.intelligence import Keyword, KeywordCategory, KeywordExclusion
from app.schemas.hito2 import (
    KeywordCategoryExportItem,
    KeywordCategoryOut,
    KeywordCreate,
    KeywordExclusionCreate,
    KeywordExclusionExportItem,
    KeywordExclusionOut,
    KeywordExclusionUpdate,
    KeywordExportItem,
    KeywordExportPayload,
    KeywordOut,
    KeywordUpdate,
    safe_json_list,
)

router = APIRouter(prefix="/keywords", tags=["keywords"])


def _to_exclusion_out(excl: KeywordExclusion) -> KeywordExclusionOut:
    return KeywordExclusionOut(
        id=excl.id,
        term=excl.term,
        normalized_term=excl.normalized_term,
        reason=excl.reason,
        is_contextual=excl.is_contextual,
        override_categories=[str(c) for c in safe_json_list(excl.override_categories_json)],
        is_active=excl.is_active,
        is_system=excl.is_system,
    )


@router.get("/categories", response_model=list[KeywordCategoryOut])
def list_keyword_categories(db: Session = Depends(get_db)) -> list[KeywordCategoryOut]:
    categories = db.scalars(
        select(KeywordCategory).order_by(KeywordCategory.display_order.asc(), KeywordCategory.id.asc())
    ).all()
    result: list[KeywordCategoryOut] = []
    for cat in categories:
        cat_out = KeywordCategoryOut.model_validate(cat)
        cat_out.keywords.sort(key=lambda kw: (-kw.weight, kw.term.lower()))
        result.append(cat_out)
    return result


@router.get("/exclusions", response_model=list[KeywordExclusionOut])
def list_keyword_exclusions(db: Session = Depends(get_db)) -> list[KeywordExclusionOut]:
    rows = db.scalars(select(KeywordExclusion).order_by(KeywordExclusion.id.asc())).all()
    return [_to_exclusion_out(row) for row in rows]


@router.post("/exclusions", response_model=KeywordExclusionOut)
def create_keyword_exclusion(
    payload: KeywordExclusionCreate,
    db: Session = Depends(get_db),
) -> KeywordExclusionOut:
    norm = normalize_spanish(payload.term)
    if not norm:
        raise HTTPException(status_code=400, detail="El término de exclusión no puede estar vacío.")

    existing = db.scalar(
        select(KeywordExclusion).where(KeywordExclusion.normalized_term == norm)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Ya existe una exclusión con ese término.")

    excl = KeywordExclusion(
        term=payload.term.strip(),
        normalized_term=norm,
        reason=payload.reason,
        is_contextual=payload.is_contextual,
        override_categories_json=json.dumps(payload.override_categories, ensure_ascii=False),
        is_active=payload.is_active,
        is_system=False,
    )
    db.add(excl)
    db.commit()
    db.refresh(excl)
    return _to_exclusion_out(excl)


@router.put("/exclusions/{exclusion_id}", response_model=KeywordExclusionOut)
def update_keyword_exclusion(
    exclusion_id: int,
    payload: KeywordExclusionUpdate,
    db: Session = Depends(get_db),
) -> KeywordExclusionOut:
    excl = db.get(KeywordExclusion, exclusion_id)
    if excl is None:
        raise HTTPException(status_code=404, detail="Exclusión no encontrada.")

    if payload.term is not None:
        norm = normalize_spanish(payload.term)
        if not norm:
            raise HTTPException(status_code=400, detail="El término de exclusión no puede estar vacío.")
        conflict = db.scalar(
            select(KeywordExclusion).where(
                KeywordExclusion.normalized_term == norm,
                KeywordExclusion.id != exclusion_id,
            )
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Ya existe otra exclusión con ese término.")
        excl.term = payload.term.strip()
        excl.normalized_term = norm

    if payload.reason is not None:
        excl.reason = payload.reason
    if payload.is_contextual is not None:
        excl.is_contextual = payload.is_contextual
    if payload.override_categories is not None:
        excl.override_categories_json = json.dumps(payload.override_categories, ensure_ascii=False)
    if payload.is_active is not None:
        excl.is_active = payload.is_active

    db.commit()
    db.refresh(excl)
    return _to_exclusion_out(excl)


@router.delete("/exclusions/{exclusion_id}")
def delete_keyword_exclusion(exclusion_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    excl = db.get(KeywordExclusion, exclusion_id)
    if excl is None:
        raise HTTPException(status_code=404, detail="Exclusión no encontrada.")
    db.delete(excl)
    db.commit()
    return {"deleted": True, "id": exclusion_id}


@router.get("/export", response_model=KeywordExportPayload)
def export_keywords(db: Session = Depends(get_db)) -> KeywordExportPayload:
    categories = db.scalars(
        select(KeywordCategory).order_by(KeywordCategory.display_order.asc(), KeywordCategory.id.asc())
    ).all()
    exclusions = db.scalars(select(KeywordExclusion).order_by(KeywordExclusion.id.asc())).all()

    return KeywordExportPayload(
        version="1.0",
        exported_at=datetime.now(timezone.utc),
        categories=[
            KeywordCategoryExportItem(
                slug=cat.slug,
                name=cat.name,
                description=cat.description,
                default_weight=cat.default_weight,
                is_service_category=cat.is_service_category,
                requires_merchandise=cat.requires_merchandise,
                requires_special_tools=cat.requires_special_tools,
                is_active=cat.is_active,
                display_order=cat.display_order,
                keywords=[
                    KeywordExportItem(
                        term=kw.term,
                        concept_group=kw.concept_group,
                        match_mode=kw.match_mode,
                        weight=kw.weight,
                        is_active=kw.is_active,
                    )
                    for kw in sorted(cat.keywords, key=lambda item: (-item.weight, item.term.lower()))
                ],
            )
            for cat in categories
        ],
        exclusions=[
            KeywordExclusionExportItem(
                term=ex.term,
                reason=ex.reason,
                is_contextual=ex.is_contextual,
                override_categories=[str(c) for c in safe_json_list(ex.override_categories_json)],
                is_active=ex.is_active,
            )
            for ex in exclusions
        ],
    )


@router.post("/import")
def import_keywords(payload: KeywordExportPayload, db: Session = Depends(get_db)) -> dict[str, int]:
    categories_processed = 0
    keywords_created = 0
    keywords_updated = 0
    exclusions_created = 0
    exclusions_updated = 0

    existing_cats = {
        cat.slug: cat for cat in db.scalars(select(KeywordCategory)).all()
    }

    for cat_item in payload.categories:
        cat = existing_cats.get(cat_item.slug)
        if cat is None:
            cat = KeywordCategory(
                slug=cat_item.slug,
                name=cat_item.name or cat_item.slug,
                description=cat_item.description,
                default_weight=cat_item.default_weight,
                is_service_category=cat_item.is_service_category,
                requires_merchandise=cat_item.requires_merchandise,
                requires_special_tools=cat_item.requires_special_tools,
                is_active=cat_item.is_active,
                display_order=cat_item.display_order,
            )
            db.add(cat)
            db.flush()
            existing_cats[cat.slug] = cat
        else:
            if cat_item.name is not None:
                cat.name = cat_item.name
            if cat_item.description is not None:
                cat.description = cat_item.description
            cat.default_weight = cat_item.default_weight
            cat.is_active = cat_item.is_active

        categories_processed += 1
        existing_kws = {
            kw.normalized_term: kw
            for kw in db.scalars(select(Keyword).where(Keyword.category_id == cat.id)).all()
        }

        for kw_item in cat_item.keywords:
            norm = normalize_spanish(kw_item.term)
            if not norm:
                continue
            existing_kw = existing_kws.get(norm)
            if existing_kw is None:
                new_kw = Keyword(
                    category_id=cat.id,
                    term=kw_item.term.strip(),
                    normalized_term=norm,
                    concept_group=kw_item.concept_group,
                    match_mode=kw_item.match_mode if kw_item.match_mode in ("word", "exact", "partial") else "word",
                    weight=kw_item.weight,
                    is_active=kw_item.is_active,
                    is_system=False,
                )
                db.add(new_kw)
                existing_kws[norm] = new_kw
                keywords_created += 1
            else:
                existing_kw.term = kw_item.term.strip()
                existing_kw.concept_group = kw_item.concept_group
                if kw_item.match_mode in ("word", "exact", "partial"):
                    existing_kw.match_mode = kw_item.match_mode
                existing_kw.weight = kw_item.weight
                existing_kw.is_active = kw_item.is_active
                keywords_updated += 1

    existing_exclusions = {
        ex.normalized_term: ex for ex in db.scalars(select(KeywordExclusion)).all()
    }
    for ex_item in payload.exclusions:
        norm = normalize_spanish(ex_item.term)
        if not norm:
            continue
        existing_ex = existing_exclusions.get(norm)
        if existing_ex is None:
            new_ex = KeywordExclusion(
                term=ex_item.term.strip(),
                normalized_term=norm,
                reason=ex_item.reason,
                is_contextual=ex_item.is_contextual,
                override_categories_json=json.dumps(ex_item.override_categories, ensure_ascii=False),
                is_active=ex_item.is_active,
                is_system=False,
            )
            db.add(new_ex)
            existing_exclusions[norm] = new_ex
            exclusions_created += 1
        else:
            existing_ex.term = ex_item.term.strip()
            existing_ex.reason = ex_item.reason
            existing_ex.is_contextual = ex_item.is_contextual
            existing_ex.override_categories_json = json.dumps(ex_item.override_categories, ensure_ascii=False)
            existing_ex.is_active = ex_item.is_active
            exclusions_updated += 1

    db.commit()
    return {
        "categories_processed": categories_processed,
        "keywords_created": keywords_created,
        "keywords_updated": keywords_updated,
        "exclusions_created": exclusions_created,
        "exclusions_updated": exclusions_updated,
    }


@router.post("", response_model=KeywordOut)
def create_keyword(payload: KeywordCreate, db: Session = Depends(get_db)) -> KeywordOut:
    category = db.get(KeywordCategory, payload.category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Categoría de palabras clave no encontrada.")

    norm = normalize_spanish(payload.term)
    if not norm:
        raise HTTPException(status_code=400, detail="La palabra clave no puede estar vacía.")

    duplicate = db.scalar(
        select(Keyword).where(
            Keyword.category_id == payload.category_id,
            Keyword.normalized_term == norm,
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="Ya existe esa palabra clave en la categoría seleccionada.")

    kw = Keyword(
        category_id=payload.category_id,
        term=payload.term.strip(),
        normalized_term=norm,
        concept_group=payload.concept_group.strip(),
        match_mode=payload.match_mode,
        weight=payload.weight,
        is_active=payload.is_active,
        is_system=False,
    )
    db.add(kw)
    db.commit()
    db.refresh(kw)
    return KeywordOut.model_validate(kw)


@router.put("/{keyword_id}", response_model=KeywordOut)
def update_keyword(
    keyword_id: int,
    payload: KeywordUpdate,
    db: Session = Depends(get_db),
) -> KeywordOut:
    kw = db.get(Keyword, keyword_id)
    if kw is None:
        raise HTTPException(status_code=404, detail="Palabra clave no encontrada.")

    target_cat_id = payload.category_id if payload.category_id is not None else kw.category_id
    if payload.category_id is not None and payload.category_id != kw.category_id:
        category = db.get(KeywordCategory, payload.category_id)
        if category is None:
            raise HTTPException(status_code=404, detail="Categoría de palabras clave no encontrada.")

    target_norm = kw.normalized_term
    if payload.term is not None:
        target_norm = normalize_spanish(payload.term)
        if not target_norm:
            raise HTTPException(status_code=400, detail="La palabra clave no puede estar vacía.")

    if target_cat_id != kw.category_id or target_norm != kw.normalized_term:
        duplicate = db.scalar(
            select(Keyword).where(
                Keyword.category_id == target_cat_id,
                Keyword.normalized_term == target_norm,
                Keyword.id != keyword_id,
            )
        )
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="Ya existe esa palabra clave en la categoría destino.")

    kw.category_id = target_cat_id
    if payload.term is not None:
        kw.term = payload.term.strip()
        kw.normalized_term = target_norm
    if payload.concept_group is not None:
        kw.concept_group = payload.concept_group.strip()
    if payload.match_mode is not None:
        kw.match_mode = payload.match_mode
    if payload.weight is not None:
        kw.weight = payload.weight
    if payload.is_active is not None:
        kw.is_active = payload.is_active

    db.commit()
    db.refresh(kw)
    return KeywordOut.model_validate(kw)


@router.delete("/{keyword_id}")
def delete_keyword(keyword_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    kw = db.get(Keyword, keyword_id)
    if kw is None:
        raise HTTPException(status_code=404, detail="Palabra clave no encontrada.")
    db.delete(kw)
    db.commit()
    return {"deleted": True, "id": keyword_id}
