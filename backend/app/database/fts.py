from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.opportunity import Opportunity

FTS_SAFE_TOKEN_RE = re.compile(r"[^\w\sáéíóúÁÉÍÓÚñÑüÜ-]+", re.UNICODE)


def build_fts_query(raw_query: str) -> str | None:
    """Convierte texto libre del usuario en una consulta segura para SQLite FTS5."""
    cleaned = FTS_SAFE_TOKEN_RE.sub(" ", raw_query).strip()
    tokens = [tok for tok in cleaned.split() if tok]
    if not tokens:
        return None
    # Prefijo con * para soportar búsqueda parcial sobre palabras en español
    return " AND ".join(f'"{tok}"*' for tok in tokens)


def upsert_opportunity_fts(db: Session, opportunity: Opportunity) -> None:
    """Sincroniza el registro de una oportunidad en la tabla virtual opportunities_fts."""
    items_text = " ".join(
        filter(
            None,
            [
                f"{item.name} {item.description or ''} {item.category_name or ''}".strip()
                for item in (opportunity.items or [])
            ],
        )
    )
    db.execute(
        text("DELETE FROM opportunities_fts WHERE opportunity_id = :opp_id"),
        {"opp_id": opportunity.id},
    )
    db.execute(
        text(
            """
            INSERT INTO opportunities_fts (
                opportunity_id,
                external_code,
                title,
                description,
                buyer_name,
                items_text
            ) VALUES (
                :opportunity_id,
                :external_code,
                :title,
                :description,
                :buyer_name,
                :items_text
            )
            """
        ),
        {
            "opportunity_id": opportunity.id,
            "external_code": opportunity.external_code,
            "title": opportunity.title,
            "description": opportunity.description or "",
            "buyer_name": opportunity.buyer_name or "",
            "items_text": items_text,
        },
    )
