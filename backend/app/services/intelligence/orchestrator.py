from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.database.seed import seed_initial_data
from app.models.intelligence import FinancialEstimate, OpportunityEvidence, OpportunityScore
from app.models.opportunity import Opportunity
from app.models.profile import (
    GeographicPreference,
    TaxActivity,
    UserProfile,
    UserResource,
    UserSkill,
)
from app.services.classification.classifier import (
    ClassificationResult,
    EvidenceRecord,
    KeywordMatcher,
    classify_opportunity,
)
from app.services.eligibility.engine import EligibilityResult, evaluate_eligibility
from app.services.finance.engine import FinanceResult, evaluate_finance, load_retention_rates
from app.services.intelligence.scoring import (
    FeedbackStats,
    ScoreResult,
    compute_opportunity_score,
    load_feedback_stats,
    load_score_weights,
)


@dataclass
class _AnalysisContext:
    profile: UserProfile
    matcher: KeywordMatcher
    retention_rates: dict[str, str]
    base_weights: dict[str, float]
    feedback_stats: FeedbackStats


def _load_profile(db: Session) -> UserProfile:
    stmt = (
        select(UserProfile)
        .options(
            selectinload(UserProfile.skills),
            selectinload(UserProfile.resources),
            selectinload(UserProfile.tax_activities),
            selectinload(UserProfile.geographic_preferences),
        )
        .limit(1)
    )
    profile = db.scalar(stmt)
    if profile is None:
        seed_initial_data(db)
        profile = db.scalar(stmt)
    assert profile is not None
    return profile


def _build_context(db: Session) -> _AnalysisContext:
    return _AnalysisContext(
        profile=_load_profile(db),
        matcher=KeywordMatcher.from_db(db),
        retention_rates=load_retention_rates(db),
        base_weights=load_score_weights(db),
        feedback_stats=load_feedback_stats(db),
    )


def _evaluate_pipeline(
    opp: Opportunity,
    ctx: _AnalysisContext,
    *,
    manual_estimate: FinancialEstimate | None = None,
    now_utc: datetime | None = None,
) -> tuple[ClassificationResult, EligibilityResult, FinanceResult, ScoreResult, list[EvidenceRecord]]:
    classification = classify_opportunity(opp, ctx.matcher)
    eligibility = evaluate_eligibility(opp, ctx.profile, classification)
    finance = evaluate_finance(
        opp,
        ctx.profile,
        classification,
        eligibility,
        ctx.retention_rates,
        manual_estimate=manual_estimate,
    )
    score = compute_opportunity_score(
        opp,
        ctx.profile,
        classification,
        eligibility,
        finance,
        ctx.base_weights,
        ctx.feedback_stats,
        now_utc=now_utc,
    )
    combined_evidence = [
        *classification.evidence,
        *eligibility.evidence,
        *finance.evidence,
    ]
    return classification, eligibility, finance, score, combined_evidence


def _apply_score_to_model(
    target: OpportunityScore,
    opp_id: int,
    classification: ClassificationResult,
    eligibility: EligibilityResult,
    finance: FinanceResult,
    score: ScoreResult,
    now_utc: datetime,
) -> OpportunityScore:
    target.opportunity_id = opp_id
    target.relevance_score = score.relevance_score
    target.technical_score = score.technical_score
    target.financial_score = score.financial_score
    target.admin_tax_score = score.admin_tax_score
    target.individual_score = score.individual_score
    target.profitability_score = score.profitability_score
    target.location_score = score.location_score
    target.time_score = score.time_score
    target.total_score = score.total_score

    target.priority_tier = score.priority_tier
    target.acquisition_type = classification.acquisition_type
    target.modality = classification.modality
    target.categories_json = json.dumps(
        [{"slug": c.slug, "name": c.name, "score": c.score} for c in classification.categories],
        ensure_ascii=False,
    )
    target.primary_category = classification.primary_category

    target.eligibility_status = eligibility.eligibility_status
    target.eligibility_flags_json = json.dumps(eligibility.flags, ensure_ascii=False)
    target.has_hard_blocker = eligibility.has_hard_blocker

    target.capital_status = finance.capital_status
    target.capital_zero_eligible = finance.capital_zero_eligible
    target.estimated_capital_required_clp = finance.max_working_capital_clp
    target.estimated_profit_min_clp = finance.estimated_profit_min_clp
    target.estimated_profit_likely_clp = finance.estimated_profit_likely_clp
    target.estimated_profit_max_clp = finance.estimated_profit_max_clp
    target.estimated_hours_likely = finance.estimated_hours_likely

    target.information_quality_score = score.information_quality_score
    target.analysis_confidence = score.analysis_confidence
    target.explanation_summary = score.explanation_summary
    target.matched_signals_json = json.dumps(classification.matched_signals, ensure_ascii=False)
    target.blockers_json = json.dumps(
        [*classification.exclusion_reasons, *eligibility.blockers],
        ensure_ascii=False,
    )
    target.warnings_json = json.dumps(eligibility.warnings, ensure_ascii=False)
    target.analyzed_at = now_utc
    return target


def _apply_finance_to_model(
    target: FinancialEstimate,
    opp_id: int,
    finance: FinanceResult,
    now_utc: datetime,
) -> FinancialEstimate:
    target.opportunity_id = opp_id
    target.is_manual_override = finance.is_manual_override
    target.budget_includes_tax = finance.budget_includes_tax
    target.proposed_offer_clp = finance.proposed_offer_clp
    target.materials_cost_clp = finance.materials_cost_clp
    target.merchandise_cost_clp = finance.merchandise_cost_clp
    target.licenses_cost_clp = finance.licenses_cost_clp
    target.tools_cost_clp = finance.tools_cost_clp
    target.transport_cost_clp = finance.transport_cost_clp
    target.parking_tolls_clp = finance.parking_tolls_clp
    target.shipping_cost_clp = finance.shipping_cost_clp
    target.subcontract_cost_clp = finance.subcontract_cost_clp
    target.guarantee_cost_clp = finance.guarantee_cost_clp
    target.contingency_reserve_clp = finance.contingency_reserve_clp

    target.estimated_hours = finance.estimated_hours
    target.hourly_rate_clp = finance.hourly_rate_clp
    target.payment_days_estimated = finance.payment_days_estimated
    target.retention_rate_pct = finance.retention_rate_pct
    target.tax_doc_type = finance.tax_doc_type

    target.max_working_capital_clp = finance.max_working_capital_clp
    target.gross_income_clp = finance.gross_income_clp
    target.retention_amount_clp = finance.retention_amount_clp
    target.vat_amount_clp = finance.vat_amount_clp
    target.net_cash_received_clp = finance.net_cash_received_clp
    target.direct_costs_clp = finance.direct_costs_clp
    target.estimated_profit_clp = finance.estimated_profit_clp
    target.effective_hourly_income_clp = finance.effective_hourly_income_clp

    target.scenarios_json = finance.scenarios_json
    target.uncertainty_level = finance.uncertainty_level
    target.is_incomplete = finance.is_incomplete
    target.updated_at = now_utc
    return target


def analyze_opportunities(
    db: Session,
    opportunity_ids: list[int] | None = None,
    batch_size: int = 500,
) -> dict[str, int]:
    """Ejecuta clasificación, elegibilidad, finanzas y scoring en lotes eficientes."""
    if opportunity_ids is not None and len(opportunity_ids) == 0:
        return {"analyzed": 0, "relevant": 0, "capital_zero": 0}

    ctx = _build_context(db)
    now_utc = datetime.now(timezone.utc)

    id_stmt = select(Opportunity.id).order_by(Opportunity.id)
    if opportunity_ids is not None:
        id_stmt = id_stmt.where(Opportunity.id.in_(opportunity_ids))
    all_ids = list(db.scalars(id_stmt).all())

    analyzed_count = 0
    relevant_count = 0
    capital_zero_count = 0

    chunk_size = max(1, batch_size)
    for start in range(0, len(all_ids), chunk_size):
        batch_ids = all_ids[start : start + chunk_size]
        opps = db.scalars(
            select(Opportunity)
            .where(Opportunity.id.in_(batch_ids))
            .options(selectinload(Opportunity.items))
            .order_by(Opportunity.id)
        ).all()

        existing_scores = {
            s.opportunity_id: s
            for s in db.scalars(
                select(OpportunityScore).where(OpportunityScore.opportunity_id.in_(batch_ids))
            ).all()
        }
        existing_fin = {
            f.opportunity_id: f
            for f in db.scalars(
                select(FinancialEstimate).where(FinancialEstimate.opportunity_id.in_(batch_ids))
            ).all()
        }

        db.execute(
            delete(OpportunityEvidence).where(OpportunityEvidence.opportunity_id.in_(batch_ids))
        )

        new_evidence_rows: list[OpportunityEvidence] = []
        for opp in opps:
            prev_fin = existing_fin.get(opp.id)
            manual_fin = prev_fin if (prev_fin is not None and prev_fin.is_manual_override) else None

            classification, eligibility, finance, score, evidence = _evaluate_pipeline(
                opp, ctx, manual_estimate=manual_fin, now_utc=now_utc
            )

            score_model = existing_scores.get(opp.id) or OpportunityScore(opportunity_id=opp.id)
            _apply_score_to_model(score_model, opp.id, classification, eligibility, finance, score, now_utc)
            if opp.id not in existing_scores:
                db.add(score_model)

            fin_model = prev_fin or FinancialEstimate(opportunity_id=opp.id)
            _apply_finance_to_model(fin_model, opp.id, finance, now_utc)
            if prev_fin is None:
                db.add(fin_model)

            for ev in evidence:
                new_evidence_rows.append(
                    OpportunityEvidence(
                        opportunity_id=opp.id,
                        evidence_type=ev.evidence_type[:40],
                        source_field=ev.source_field[:60],
                        snippet=ev.snippet[:400],
                        rule_code=ev.rule_code[:80],
                        impact=ev.impact[:30],
                    )
                )

            analyzed_count += 1
            if not classification.is_excluded and classification.relevance_score > 0:
                relevant_count += 1
            if finance.capital_zero_eligible:
                capital_zero_count += 1

        if new_evidence_rows:
            db.add_all(new_evidence_rows)
        db.flush()

    db.commit()
    return {
        "analyzed": analyzed_count,
        "relevant": relevant_count,
        "capital_zero": capital_zero_count,
    }


def analyze_single_opportunity(
    db: Session,
    opp: Opportunity,
    *,
    commit: bool = True,
) -> OpportunityScore:
    """Analiza y persiste la evaluación completa de una única oportunidad."""
    ctx = _build_context(db)
    now_utc = datetime.now(timezone.utc)

    prev_fin = db.scalar(
        select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id)
    )
    manual_fin = prev_fin if (prev_fin is not None and prev_fin.is_manual_override) else None

    classification, eligibility, finance, score, evidence = _evaluate_pipeline(
        opp, ctx, manual_estimate=manual_fin, now_utc=now_utc
    )

    existing_score = db.get(OpportunityScore, opp.id)
    score_model = existing_score or OpportunityScore(opportunity_id=opp.id)
    _apply_score_to_model(score_model, opp.id, classification, eligibility, finance, score, now_utc)
    if existing_score is None:
        db.add(score_model)

    fin_model = prev_fin or FinancialEstimate(opportunity_id=opp.id)
    _apply_finance_to_model(fin_model, opp.id, finance, now_utc)
    if prev_fin is None:
        db.add(fin_model)

    db.execute(delete(OpportunityEvidence).where(OpportunityEvidence.opportunity_id == opp.id))
    db.add_all(
        [
            OpportunityEvidence(
                opportunity_id=opp.id,
                evidence_type=ev.evidence_type[:40],
                source_field=ev.source_field[:60],
                snippet=ev.snippet[:400],
                rule_code=ev.rule_code[:80],
                impact=ev.impact[:30],
            )
            for ev in evidence
        ]
    )

    if commit:
        db.commit()
    else:
        db.flush()
    return score_model


def recalculate_with_manual_finance(
    db: Session,
    opp: Opportunity,
    estimate: FinancialEstimate,
) -> OpportunityScore:
    """Recalcula finanzas, escenarios y puntaje usando la estimación manual del usuario."""
    estimate.opportunity_id = opp.id
    estimate.is_manual_override = True
    if estimate.id is None:
        existing = db.scalar(
            select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id)
        )
        if existing is not None and existing is not estimate:
            for field_name in (
                "budget_includes_tax",
                "proposed_offer_clp",
                "materials_cost_clp",
                "merchandise_cost_clp",
                "licenses_cost_clp",
                "tools_cost_clp",
                "transport_cost_clp",
                "parking_tolls_clp",
                "shipping_cost_clp",
                "subcontract_cost_clp",
                "guarantee_cost_clp",
                "contingency_reserve_clp",
                "estimated_hours",
                "hourly_rate_clp",
                "payment_days_estimated",
                "tax_doc_type",
            ):
                setattr(existing, field_name, getattr(estimate, field_name))
            existing.is_manual_override = True
            estimate = existing
        else:
            db.add(estimate)

    ctx = _build_context(db)
    now_utc = datetime.now(timezone.utc)
    classification, eligibility, finance, score, evidence = _evaluate_pipeline(
        opp, ctx, manual_estimate=estimate, now_utc=now_utc
    )

    _apply_finance_to_model(estimate, opp.id, finance, now_utc)

    existing_score = db.get(OpportunityScore, opp.id)
    score_model = existing_score or OpportunityScore(opportunity_id=opp.id)
    _apply_score_to_model(score_model, opp.id, classification, eligibility, finance, score, now_utc)
    if existing_score is None:
        db.add(score_model)

    db.execute(delete(OpportunityEvidence).where(OpportunityEvidence.opportunity_id == opp.id))
    db.add_all(
        [
            OpportunityEvidence(
                opportunity_id=opp.id,
                evidence_type=ev.evidence_type[:40],
                source_field=ev.source_field[:60],
                snippet=ev.snippet[:400],
                rule_code=ev.rule_code[:80],
                impact=ev.impact[:30],
            )
            for ev in evidence
        ]
    )

    db.commit()
    return score_model


def _clone_transient_profile(base: UserProfile, **overrides: Any) -> UserProfile:
    """Crea un clon transitorio en memoria (no adjunto a Session) para simular sin mutar la BD."""
    clone = UserProfile(
        display_name=overrides.get("display_name", base.display_name),
        profession=base.profession,
        years_experience=base.years_experience,
        region_code=base.region_code,
        region_name=base.region_name,
        commune=base.commune,
        employment_status=base.employment_status,
        available_capital_clp=overrides.get("available_capital_clp", base.available_capital_clp),
        merchandise_capital_clp=overrides.get("merchandise_capital_clp", base.merchandise_capital_clp),
        hourly_rate_target_clp=base.hourly_rate_target_clp,
        weekly_available_hours=base.weekly_available_hours,
        prefers_individual_execution=base.prefers_individual_execution,
        has_vehicle=base.has_vehicle,
        person_type=overrides.get("person_type", base.person_type),
        tax_regime=overrides.get("tax_regime", base.tax_regime),
        can_issue_boleta_honorarios=overrides.get(
            "can_issue_boleta_honorarios", base.can_issue_boleta_honorarios
        ),
        can_issue_factura=overrides.get("can_issue_factura", base.can_issue_factura),
        has_first_category=overrides.get("has_first_category", base.has_first_category),
        has_emt_classification=overrides.get("has_emt_classification", base.has_emt_classification),
        is_mp_registered=base.is_mp_registered,
        is_mp_habil=base.is_mp_habil,
        mp_accreditation_valid_until=base.mp_accreditation_valid_until,
        mp_rubros_json=base.mp_rubros_json,
    )
    clone.skills = [
        UserSkill(
            name=s.name,
            category=s.category,
            proficiency_level=s.proficiency_level,
            is_verified=s.is_verified,
            is_active=s.is_active,
            notes=s.notes,
        )
        for s in (base.skills or [])
    ]
    clone.resources = [
        UserResource(
            name=r.name,
            resource_type=r.resource_type,
            is_available=r.is_available,
            notes=r.notes,
        )
        for r in (base.resources or [])
    ]
    clone.tax_activities = [
        TaxActivity(
            sii_code=a.sii_code,
            name=a.name,
            tax_category=a.tax_category,
            vat_exempt=a.vat_exempt,
            is_active=a.is_active,
        )
        for a in (base.tax_activities or [])
    ]
    clone.geographic_preferences = [
        GeographicPreference(
            zone_priority=g.zone_priority,
            region_code=g.region_code,
            region_name=g.region_name,
            commune=g.commune,
            modality=g.modality,
            is_active=g.is_active,
        )
        for g in (base.geographic_preferences or [])
    ]
    return clone


def simulate_scenarios(db: Session) -> list[dict[str, Any]]:
    """Simula las oportunidades actuales bajo Escenarios A, B y C en memoria sin modificar la BD."""
    base_profile = _load_profile(db)
    matcher = KeywordMatcher.from_db(db)
    retention_rates = load_retention_rates(db)
    base_weights = load_score_weights(db)
    feedback_stats = load_feedback_stats(db)

    opps = db.scalars(
        select(Opportunity)
        .options(selectinload(Opportunity.items))
        .order_by(Opportunity.id)
    ).all()

    # Clasificar cada oportunidad una sola vez (independiente del perfil tributario/capital)
    classifications = [(opp, classify_opportunity(opp, matcher)) for opp in opps]
    now_utc = datetime.now(timezone.utc)

    scenario_defs: list[tuple[str, str, str, dict[str, Any]]] = [
        (
            "scenario_a",
            "Escenario A: Persona Natural 2ª Cat. + Capital $0",
            "Situación base: boleta de honorarios, sin Primera Categoría, sin EMT, $0 capital.",
            {
                "person_type": "persona_natural",
                "tax_regime": "segunda_categoria",
                "can_issue_boleta_honorarios": True,
                "can_issue_factura": False,
                "has_first_category": False,
                "has_emt_classification": False,
                "available_capital_clp": Decimal("0.00"),
                "merchandise_capital_clp": Decimal("0.00"),
            },
        ),
        (
            "scenario_b",
            "Escenario B: Persona Natural 1ª Cat. + EMT + $500.000",
            "Ampliación a 1ª categoría con sello EMT y $500.000 CLP de capital disponible.",
            {
                "person_type": "persona_natural",
                "tax_regime": "mixto_primera_y_segunda",
                "can_issue_boleta_honorarios": True,
                "can_issue_factura": True,
                "has_first_category": True,
                "has_emt_classification": True,
                "available_capital_clp": Decimal("500000.00"),
                "merchandise_capital_clp": Decimal("500000.00"),
            },
        ),
        (
            "scenario_c",
            "Escenario C: SpA + EMT + $3.000.000",
            "Sociedad por Acciones (persona jurídica), factura electrónica, EMT y $3.000.000 CLP de capital.",
            {
                "person_type": "persona_juridica",
                "tax_regime": "primera_categoria",
                "can_issue_boleta_honorarios": False,
                "can_issue_factura": True,
                "has_first_category": True,
                "has_emt_classification": True,
                "available_capital_clp": Decimal("3000000.00"),
                "merchandise_capital_clp": Decimal("3000000.00"),
            },
        ),
    ]

    results: list[dict[str, Any]] = []
    for scenario_id, name, desc, overrides in scenario_defs:
        sim_profile = _clone_transient_profile(base_profile, **overrides)

        relevant_count = 0
        eligible_count = 0
        capital_viable_count = 0
        capital_zero_count = 0
        muy_alta_count = 0
        alta_count = 0
        revisar_count = 0
        blocked_count = 0
        total_profit = Decimal("0.00")

        for opp, classification in classifications:
            eligibility = evaluate_eligibility(opp, sim_profile, classification)
            finance = evaluate_finance(
                opp, sim_profile, classification, eligibility, retention_rates
            )
            score = compute_opportunity_score(
                opp,
                sim_profile,
                classification,
                eligibility,
                finance,
                base_weights,
                feedback_stats,
                now_utc=now_utc,
            )

            is_relevant = not classification.is_excluded and classification.relevance_score > 0
            if is_relevant:
                relevant_count += 1
            if eligibility.eligibility_status == "compatible":
                eligible_count += 1
            if eligibility.has_hard_blocker:
                blocked_count += 1
            if finance.capital_status == "verde":
                capital_viable_count += 1
            if finance.capital_zero_eligible:
                capital_zero_count += 1
            if score.priority_tier == "muy_alta":
                muy_alta_count += 1
            elif score.priority_tier == "alta":
                alta_count += 1
            elif score.priority_tier == "revisar":
                revisar_count += 1

            if (
                is_relevant
                and not eligibility.has_hard_blocker
                and finance.capital_status == "verde"
                and finance.estimated_profit_likely_clp is not None
            ):
                total_profit += finance.estimated_profit_likely_clp

        results.append(
            {
                "scenario_id": scenario_id,
                "name": name,
                "description": desc,
                "person_type": overrides["person_type"],
                "tax_regime": overrides["tax_regime"],
                "has_emt_classification": overrides["has_emt_classification"],
                "has_first_category": overrides["has_first_category"],
                "can_issue_factura": overrides["can_issue_factura"],
                "available_capital_clp": str(overrides["available_capital_clp"]),
                "total_opportunities": len(opps),
                "relevant_count": relevant_count,
                "eligible_count": eligible_count,
                "capital_viable_count": capital_viable_count,
                "capital_zero_count": capital_zero_count,
                "muy_alta_count": muy_alta_count,
                "alta_count": alta_count,
                "revisar_count": revisar_count,
                "blocked_count": blocked_count,
                "estimated_total_profit_clp": str(total_profit.quantize(Decimal("0.01"))),
            }
        )

    return results
