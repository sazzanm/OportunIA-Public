from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.intelligence import OpportunityScore
from app.schemas.hito2 import ReanalyzeOut

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.post("/reanalyze", response_model=ReanalyzeOut)
def reanalyze_all(db: Session = Depends(get_db)) -> ReanalyzeOut:
    try:
        from app.services.intelligence.orchestrator import analyze_opportunities
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Motor de análisis comercial aún no disponible.",
        ) from exc

    stats = analyze_opportunities(db)
    analyzed = int(stats.get("analyzed", 0))
    if "relevant" in stats:
        relevant = int(stats["relevant"])
    else:
        relevant = int(
            db.scalar(
                select(func.count(OpportunityScore.opportunity_id)).where(
                    OpportunityScore.priority_tier != "poco_relevante",
                    OpportunityScore.has_hard_blocker.is_(False),
                )
            )
            or 0
        )

    if "capital_zero" in stats:
        capital_zero = int(stats["capital_zero"])
    else:
        capital_zero = int(
            db.scalar(
                select(func.count(OpportunityScore.opportunity_id)).where(
                    OpportunityScore.capital_zero_eligible.is_(True),
                    OpportunityScore.priority_tier != "poco_relevante",
                )
            )
            or 0
        )

    extra = {k: v for k, v in stats.items() if k not in ("analyzed", "relevant", "capital_zero")}
    return ReanalyzeOut(analyzed=analyzed, relevant=relevant, capital_zero=capital_zero, **extra)
