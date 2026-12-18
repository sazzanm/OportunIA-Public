from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import OpportunityScore, UserFeedback
from app.models.opportunity import Opportunity
from app.models.profile import AppSetting, UserProfile
from app.services.classification.classifier import ClassificationResult, normalize_spanish
from app.services.eligibility.engine import EligibilityResult
from app.services.finance.engine import FinanceResult

DEFAULT_SCORE_WEIGHTS: dict[str, float] = {
    "technical_compatibility": 25.0,
    "financial_viability": 25.0,
    "admin_tax_compatibility": 20.0,
    "individual_execution": 10.0,
    "estimated_profitability": 10.0,
    "location_modality": 5.0,
    "remaining_time": 5.0,
}

_SKILL_TO_CAT_SLUGS: dict[str, set[str]] = {
    "software": {"desarrollo_software", "problemas_software"},
    "web": {"desarrollo_web"},
    "automatizacion": {"automatizacion_ia"},
    "ia": {"automatizacion_ia"},
    "datos": {"analisis_datos"},
    "soporte": {"soporte_reparacion"},
    "reparacion": {"soporte_reparacion"},
    "redes": {"redes"},
    "camaras": {"camaras"},
    "capacitacion": {"capacitacion"},
}


@dataclass
class FeedbackStats:
    global_counts: dict[str, int] = field(default_factory=dict)
    by_opportunity: dict[int, set[str]] = field(default_factory=dict)
    positive_categories: dict[str, int] = field(default_factory=dict)
    negative_categories: dict[str, int] = field(default_factory=dict)


@dataclass
class ScoreResult:
    relevance_score: float
    technical_score: float
    financial_score: float
    admin_tax_score: float
    individual_score: float
    profitability_score: float
    location_score: float
    time_score: float
    total_score: float
    priority_tier: str
    information_quality_score: float
    analysis_confidence: float
    explanation_summary: str
    effective_weights: dict[str, float] = field(default_factory=dict)


def load_score_weights(db: Session) -> dict[str, float]:
    weights = dict(DEFAULT_SCORE_WEIGHTS)
    row = db.get(AppSetting, "score_weights")
    if row is not None:
        try:
            parsed = json.loads(row.value_json)
            if isinstance(parsed, dict):
                for key in weights:
                    if key in parsed:
                        val = float(parsed[key])
                        if val >= 0:
                            weights[key] = val
        except (ValueError, TypeError):
            pass
    return _normalize_weights(weights)


def _normalize_weights(weights: dict[str, float]) -> dict[str, float]:
    total = sum(max(0.0, v) for v in weights.values())
    if total <= 0:
        return dict(DEFAULT_SCORE_WEIGHTS)
    return {k: round((max(0.0, v) / total) * 100.0, 4) for k, v in weights.items()}


def load_feedback_stats(db: Session) -> FeedbackStats:
    stats = FeedbackStats()
    feedbacks = db.scalars(select(UserFeedback)).all()
    if not feedbacks:
        return stats

    opp_ids = list({fb.opportunity_id for fb in feedbacks})
    cat_map: dict[int, str | None] = {}
    if opp_ids:
        rows = db.execute(
            select(OpportunityScore.opportunity_id, OpportunityScore.primary_category).where(
                OpportunityScore.opportunity_id.in_(opp_ids)
            )
        ).all()
        cat_map = {opp_id: prim for opp_id, prim in rows}

    for fb in feedbacks:
        ftype = fb.feedback_type
        stats.global_counts[ftype] = stats.global_counts.get(ftype, 0) + 1
        stats.by_opportunity.setdefault(fb.opportunity_id, set()).add(ftype)

        prim_cat = cat_map.get(fb.opportunity_id)
        if prim_cat:
            if ftype == "acertada":
                stats.positive_categories[prim_cat] = stats.positive_categories.get(prim_cat, 0) + 1
            elif ftype in ("falso_positivo", "poco_relevante"):
                stats.negative_categories[prim_cat] = stats.negative_categories.get(prim_cat, 0) + 1

    return stats


def recalibrate_weights(base_weights: dict[str, float], stats: FeedbackStats) -> dict[str, float]:
    """Recalibración local acotada (±5 puntos máx por dimensión) basada en feedback del usuario."""
    adjusted = dict(base_weights)
    if not stats.global_counts:
        return adjusted

    cost_fb = stats.global_counts.get("demasiado_costosa", 0)
    incompat_fb = stats.global_counts.get("incompatible", 0)
    noise_fb = stats.global_counts.get("falso_positivo", 0) + stats.global_counts.get("poco_relevante", 0)

    if cost_fb >= 2:
        delta = min(4.0, float(cost_fb))
        adjusted["financial_viability"] += delta
        adjusted["remaining_time"] = max(1.0, adjusted["remaining_time"] - delta * 0.5)
        adjusted["location_modality"] = max(1.0, adjusted["location_modality"] - delta * 0.5)

    if incompat_fb >= 2:
        delta = min(4.0, float(incompat_fb))
        adjusted["admin_tax_compatibility"] += delta
        adjusted["individual_execution"] = max(2.0, adjusted["individual_execution"] - delta * 0.5)

    if noise_fb >= 2:
        delta = min(4.0, float(noise_fb) * 0.8)
        adjusted["technical_compatibility"] += delta

    return _normalize_weights(adjusted)


def _compute_location_ratio(
    opp: Opportunity,
    profile: UserProfile,
    classification: ClassificationResult,
) -> float:
    modality = classification.modality
    if modality == "remoto":
        return 1.0

    prefs = [p for p in (profile.geographic_preferences or []) if p.is_active]
    opp_commune = normalize_spanish(opp.commune or "")
    opp_region = opp.region_code

    best_zone_ratio = 0.20 if modality == "presencial" else 0.45
    for pref in prefs:
        pref_commune = normalize_spanish(pref.commune or "")
        if pref.zone_priority == 0 and modality == "mixto":
            best_zone_ratio = max(best_zone_ratio, 0.75)
        elif opp_commune and pref_commune and opp_commune == pref_commune:
            if pref.zone_priority == 1:
                best_zone_ratio = max(best_zone_ratio, 1.0)
            elif pref.zone_priority == 2:
                best_zone_ratio = max(best_zone_ratio, 0.85)
        elif opp_region is not None and pref.region_code == opp_region and not pref_commune:
            if pref.zone_priority <= 3:
                best_zone_ratio = max(best_zone_ratio, 0.70)
            else:
                best_zone_ratio = max(best_zone_ratio, 0.45)

    if opp_region is not None and opp_region == profile.region_code:
        best_zone_ratio = max(best_zone_ratio, 0.70)
    if modality == "mixto":
        best_zone_ratio = max(best_zone_ratio, 0.65)
    return min(1.0, best_zone_ratio)


def _compute_time_ratio(opp: Opportunity, now_utc: datetime) -> float:
    if opp.closing_at is None:
        return 0.40
    closing = opp.closing_at
    if closing.tzinfo is None:
        closing = closing.replace(tzinfo=timezone.utc)
    hours_left = (closing - now_utc).total_seconds() / 3600.0
    if hours_left <= 0:
        return 0.0
    if hours_left < 12:
        return 0.30
    if hours_left <= 48:
        return 0.75
    if hours_left <= 168:  # 2 a 7 días
        return 1.0
    if hours_left <= 720:  # hasta 30 días
        return 0.80
    return 0.60


def _compute_info_quality(opp: Opportunity) -> float:
    score = 0.0
    if opp.detail_fetched:
        score += 20.0
    if (opp.description or "").strip():
        score += 20.0
    if opp.items:
        score += 20.0
    if opp.budget_amount_clp is not None:
        score += 20.0
    if (opp.payment_terms_raw or "").strip():
        score += 10.0
    if opp.mechanism == "compra_agil":
        if opp.call_number is not None:
            score += 10.0
    elif opp.process_type:
        score += 10.0
    return round(min(100.0, score), 2)


def compute_opportunity_score(
    opp: Opportunity,
    profile: UserProfile,
    classification: ClassificationResult,
    eligibility: EligibilityResult,
    finance: FinanceResult,
    base_weights: dict[str, float],
    feedback_stats: FeedbackStats | None = None,
    *,
    now_utc: datetime | None = None,
) -> ScoreResult:
    now = now_utc or datetime.now(timezone.utc)
    stats = feedback_stats or FeedbackStats()
    weights = recalibrate_weights(base_weights, stats)

    info_quality = _compute_info_quality(opp)

    if classification.is_excluded:
        reasons = "; ".join(classification.exclusion_reasons[:2]) or "Exclusión contextual"
        return ScoreResult(
            relevance_score=0.0,
            technical_score=0.0,
            financial_score=0.0,
            admin_tax_score=0.0,
            individual_score=0.0,
            profitability_score=0.0,
            location_score=0.0,
            time_score=0.0,
            total_score=0.0,
            priority_tier="irrelevante",
            information_quality_score=info_quality,
            analysis_confidence=round(min(100.0, info_quality * 0.6 + 35.0), 2),
            explanation_summary=f"Irrelevante por exclusión contextual ({reasons}).",
            effective_weights=weights,
        )

    # 1. Compatibilidad técnica
    covered_slugs: set[str] = set()
    for sk in profile.skills or []:
        if sk.is_active:
            covered_slugs.update(_SKILL_TO_CAT_SLUGS.get((sk.category or "").lower(), set()))

    if classification.relevance_score <= 0:
        tech_ratio = 0.0
    else:
        if classification.primary_category in covered_slugs:
            skill_ratio = 1.0
        elif any(s in covered_slugs for s in classification.category_slugs):
            skill_ratio = 0.65
        else:
            skill_ratio = 0.25

        tech_ratio = 0.72 * (classification.relevance_score / 100.0) + 0.28 * skill_ratio

        # Ajuste acotado por feedback
        prim = classification.primary_category
        if prim:
            pos_c = stats.positive_categories.get(prim, 0)
            neg_c = stats.negative_categories.get(prim, 0)
            if pos_c > neg_c and pos_c >= 1:
                tech_ratio += min(0.06, 0.02 * (pos_c - neg_c))
            elif neg_c > pos_c and neg_c >= 2:
                tech_ratio -= min(0.08, 0.02 * (neg_c - pos_c))

        opp_fbs = stats.by_opportunity.get(opp.id, set())
        if "acertada" in opp_fbs:
            tech_ratio += 0.08
        if "falso_positivo" in opp_fbs or "poco_relevante" in opp_fbs:
            tech_ratio -= 0.25

        tech_ratio = max(0.0, min(1.0, tech_ratio))

    # 2. Viabilidad financiera y Capital $0
    if finance.capital_status == "verde" and finance.capital_zero_eligible:
        fin_ratio = 1.0
    elif finance.capital_status == "verde":
        fin_ratio = 0.85
    elif finance.capital_status == "amarillo":
        fin_ratio = 0.42
    else:
        fin_ratio = 0.05

    # 3. Compatibilidad administrativa / tributaria
    admin_ratio = max(0.0, min(1.0, eligibility.admin_tax_score / 20.0))

    # 4. Ejecución individual
    indiv_ratio = max(0.0, min(1.0, eligibility.individual_score / 10.0))

    # 5. Rentabilidad estimada
    if finance.estimated_profit_likely_clp is None:
        prof_ratio = 0.30
    elif finance.estimated_profit_likely_clp <= Decimal("0.00"):
        prof_ratio = 0.0
    else:
        target_rate = profile.hourly_rate_target_clp or Decimal("25000.00")
        if target_rate <= Decimal("0.00"):
            target_rate = Decimal("25000.00")
        eff_hourly = finance.effective_hourly_income_clp or Decimal("0.00")
        hourly_factor = min(1.2, float(eff_hourly / target_rate)) / 1.2
        prof_ratio = min(1.0, 0.35 + 0.65 * max(0.0, hourly_factor))

    # 6. Ubicación / modalidad
    loc_ratio = _compute_location_ratio(opp, profile, classification)

    # 7. Tiempo disponible
    time_ratio = _compute_time_ratio(opp, now)

    technical_score = round(tech_ratio * weights["technical_compatibility"], 2)
    financial_score = round(fin_ratio * weights["financial_viability"], 2)
    admin_tax_score = round(admin_ratio * weights["admin_tax_compatibility"], 2)
    individual_score = round(indiv_ratio * weights["individual_execution"], 2)
    profitability_score = round(prof_ratio * weights["estimated_profitability"], 2)
    location_score = round(loc_ratio * weights["location_modality"], 2)
    time_score = round(time_ratio * weights["remaining_time"], 2)

    total_score = round(
        min(
            100.0,
            max(
                0.0,
                technical_score
                + financial_score
                + admin_tax_score
                + individual_score
                + profitability_score
                + location_score
                + time_score,
            ),
        ),
        2,
    )

    if classification.relevance_score <= 0:
        total_score = min(total_score, 25.0)
        priority_tier = "poco_relevante"
    else:
        if total_score >= 85.0:
            priority_tier = "muy_alta"
        elif total_score >= 70.0:
            priority_tier = "alta"
        elif total_score >= 50.0:
            priority_tier = "revisar"
        elif total_score >= 30.0:
            priority_tier = "baja"
        else:
            priority_tier = "poco_relevante"

    capped_reason: str | None = None
    if eligibility.has_hard_blocker:
        if eligibility.eligibility_status == "incompatible" or total_score < 50.0:
            if priority_tier in ("muy_alta", "alta", "revisar"):
                priority_tier = "baja" if total_score >= 30.0 else "poco_relevante"
                capped_reason = f"Bloqueo duro ({eligibility.eligibility_status})"
        elif priority_tier in ("muy_alta", "alta"):
            priority_tier = "revisar"
            capped_reason = f"Limitada a 'revisar' por bloqueo duro ({eligibility.eligibility_status})"
    elif priority_tier in ("muy_alta", "alta") and (
        eligibility.eligibility_status in ("requiere_herramientas", "requiere_revision", "informacion_insuficiente")
        or finance.capital_status == "rojo"
    ):
        priority_tier = "revisar"
        capped_reason = f"Limitada a 'revisar' ({eligibility.eligibility_status}, capital {finance.capital_status})"

    uncertainty_penalty = 0.0 if finance.uncertainty_level == "baja" else (10.0 if finance.uncertainty_level == "media" else 22.0)
    analysis_confidence = round(max(15.0, min(100.0, info_quality * 0.75 + 25.0 - uncertainty_penalty)), 2)

    cat_label = classification.category_names[0] if classification.category_names else "Sin categoría TI"
    summary_parts = [
        f"Categoría: {cat_label} ({classification.acquisition_type}, {classification.modality}).",
        f"Elegibilidad: {eligibility.eligibility_status}.",
        f"Capital: {finance.capital_status.upper()}"
        + (" (apta Capital $0)" if finance.capital_zero_eligible else " (no confirmada para $0)"),
    ]
    if finance.estimated_profit_likely_clp is not None:
        summary_parts.append(f"Utilidad probable: ${int(finance.estimated_profit_likely_clp):,} CLP.".replace(",", "."))
    else:
        summary_parts.append("Utilidad probable pendiente (presupuesto o costos desconocidos).")
    if capped_reason:
        summary_parts.append(capped_reason + ".")
    elif eligibility.blockers:
        summary_parts.append(f"Bloqueos: {eligibility.blockers[0]}")
    elif eligibility.warnings:
        summary_parts.append(f"Revisar: {eligibility.warnings[0]}")

    return ScoreResult(
        relevance_score=classification.relevance_score,
        technical_score=technical_score,
        financial_score=financial_score,
        admin_tax_score=admin_tax_score,
        individual_score=individual_score,
        profitability_score=profitability_score,
        location_score=location_score,
        time_score=time_score,
        total_score=total_score,
        priority_tier=priority_tier,
        information_quality_score=info_quality,
        analysis_confidence=analysis_confidence,
        explanation_summary=" ".join(summary_parts),
        effective_weights=weights,
    )
