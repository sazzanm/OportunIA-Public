from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.api import OpportunityDetailOut, OpportunitySummaryOut, SyncRunOut


def safe_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except ValueError:
        return []


def safe_json_dict(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


class SyncRunHito2Out(SyncRunOut):
    stage: str | None = None
    progress_message: str | None = None


class KeywordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    term: str
    normalized_term: str
    concept_group: str
    match_mode: str
    weight: float
    is_active: bool
    is_system: bool


class KeywordCreate(BaseModel):
    category_id: int
    term: str = Field(min_length=1, max_length=150)
    concept_group: str = Field(default="general", min_length=1, max_length=80)
    match_mode: str = Field(default="word", pattern="^(word|exact|partial)$")
    weight: float = Field(default=1.0, ge=0.1, le=5.0)
    is_active: bool = True


class KeywordUpdate(BaseModel):
    category_id: int | None = None
    term: str | None = Field(default=None, min_length=1, max_length=150)
    concept_group: str | None = Field(default=None, min_length=1, max_length=80)
    match_mode: str | None = Field(default=None, pattern="^(word|exact|partial)$")
    weight: float | None = Field(default=None, ge=0.1, le=5.0)
    is_active: bool | None = None


class KeywordCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    description: str | None
    default_weight: float
    is_service_category: bool
    requires_merchandise: bool
    requires_special_tools: bool
    is_active: bool
    display_order: int
    keywords: list[KeywordOut] = Field(default_factory=list)


class KeywordExclusionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    term: str
    normalized_term: str
    reason: str | None
    is_contextual: bool
    override_categories: list[str] = Field(default_factory=list)
    is_active: bool
    is_system: bool


class KeywordExclusionCreate(BaseModel):
    term: str = Field(min_length=1, max_length=150)
    reason: str | None = Field(default=None, max_length=255)
    is_contextual: bool = True
    override_categories: list[str] = Field(
        default_factory=lambda: [
            "desarrollo_software",
            "desarrollo_web",
            "automatizacion_ia",
            "analisis_datos",
        ]
    )
    is_active: bool = True


class KeywordExclusionUpdate(BaseModel):
    term: str | None = Field(default=None, min_length=1, max_length=150)
    reason: str | None = Field(default=None, max_length=255)
    is_contextual: bool | None = None
    override_categories: list[str] | None = None
    is_active: bool | None = None


class KeywordExportItem(BaseModel):
    term: str
    concept_group: str = "general"
    match_mode: str = "word"
    weight: float = 1.0
    is_active: bool = True


class KeywordCategoryExportItem(BaseModel):
    slug: str
    name: str | None = None
    description: str | None = None
    default_weight: float = 1.0
    is_service_category: bool = True
    requires_merchandise: bool = False
    requires_special_tools: bool = False
    is_active: bool = True
    display_order: int = 10
    keywords: list[KeywordExportItem] = Field(default_factory=list)


class KeywordExclusionExportItem(BaseModel):
    term: str
    reason: str | None = None
    is_contextual: bool = True
    override_categories: list[str] = Field(default_factory=list)
    is_active: bool = True


class KeywordExportPayload(BaseModel):
    version: str = "1.0"
    exported_at: datetime | None = None
    categories: list[KeywordCategoryExportItem] = Field(default_factory=list)
    exclusions: list[KeywordExclusionExportItem] = Field(default_factory=list)


class OpportunityScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    opportunity_id: int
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
    acquisition_type: str
    modality: str
    categories: list[Any] = Field(default_factory=list)
    primary_category: str | None = None
    eligibility_status: str
    eligibility_flags: list[Any] = Field(default_factory=list)
    has_hard_blocker: bool
    capital_status: str
    capital_zero_eligible: bool
    estimated_capital_required_clp: Decimal | None = None
    estimated_profit_min_clp: Decimal | None = None
    estimated_profit_likely_clp: Decimal | None = None
    estimated_profit_max_clp: Decimal | None = None
    estimated_hours_likely: float | None = None
    information_quality_score: float
    analysis_confidence: float
    explanation_summary: str
    matched_signals: list[Any] = Field(default_factory=list)
    blockers: list[Any] = Field(default_factory=list)
    warnings: list[Any] = Field(default_factory=list)
    analyzed_at: datetime


class OpportunityAnalysisSummaryOut(BaseModel):
    score: float
    total_score: float
    relevance_score: float = 0.0
    technical_score: float = 0.0
    financial_score: float = 0.0
    admin_tax_score: float = 0.0
    individual_score: float = 0.0
    profitability_score: float = 0.0
    location_score: float = 0.0
    time_score: float = 0.0
    acquisition_type: str = "desconocido"
    categories: list[Any] = Field(default_factory=list)
    capital_status: str
    capital_zero_eligible: bool
    eligibility_status: str
    priority_tier: str
    primary_category: str | None = None
    modality: str
    has_hard_blocker: bool
    explanation_summary: str
    estimated_profit_likely_clp: Decimal | None = None
    blockers: list[Any] = Field(default_factory=list)
    warnings: list[Any] = Field(default_factory=list)


class OpportunityEvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int
    evidence_type: str
    source_field: str
    snippet: str
    rule_code: str
    impact: str
    created_at: datetime


class FinancialEstimateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int
    is_manual_override: bool
    budget_includes_tax: bool | None = None
    proposed_offer_clp: Decimal | None = None
    materials_cost_clp: Decimal | None = None
    merchandise_cost_clp: Decimal | None = None
    licenses_cost_clp: Decimal | None = None
    tools_cost_clp: Decimal | None = None
    transport_cost_clp: Decimal | None = None
    parking_tolls_clp: Decimal | None = None
    shipping_cost_clp: Decimal | None = None
    subcontract_cost_clp: Decimal | None = None
    guarantee_cost_clp: Decimal | None = None
    contingency_reserve_clp: Decimal | None = None
    estimated_hours: Decimal | None = None
    hourly_rate_clp: Decimal | None = None
    payment_days_estimated: int | None = None
    retention_rate_pct: Decimal | None = None
    tax_doc_type: str
    max_working_capital_clp: Decimal | None = None
    gross_income_clp: Decimal | None = None
    retention_amount_clp: Decimal | None = None
    vat_amount_clp: Decimal | None = None
    net_cash_received_clp: Decimal | None = None
    direct_costs_clp: Decimal | None = None
    estimated_profit_clp: Decimal | None = None
    effective_hourly_income_clp: Decimal | None = None
    scenarios: dict[str, Any] = Field(default_factory=dict)
    uncertainty_level: str
    is_incomplete: bool
    updated_at: datetime


class FinancialEstimateUpdate(BaseModel):
    budget_includes_tax: bool | None = None
    proposed_offer_clp: Decimal | None = Field(default=None, ge=0)
    materials_cost_clp: Decimal | None = Field(default=None, ge=0)
    merchandise_cost_clp: Decimal | None = Field(default=None, ge=0)
    licenses_cost_clp: Decimal | None = Field(default=None, ge=0)
    tools_cost_clp: Decimal | None = Field(default=None, ge=0)
    transport_cost_clp: Decimal | None = Field(default=None, ge=0)
    parking_tolls_clp: Decimal | None = Field(default=None, ge=0)
    shipping_cost_clp: Decimal | None = Field(default=None, ge=0)
    subcontract_cost_clp: Decimal | None = Field(default=None, ge=0)
    guarantee_cost_clp: Decimal | None = Field(default=None, ge=0)
    contingency_reserve_clp: Decimal | None = Field(default=None, ge=0)
    estimated_hours: Decimal | None = Field(default=None, ge=0)
    hourly_rate_clp: Decimal | None = Field(default=None, ge=0)
    payment_days_estimated: int | None = Field(default=None, ge=0, le=365)
    retention_rate_pct: Decimal | None = Field(default=None, ge=0, le=100)
    tax_doc_type: str | None = Field(
        default=None,
        pattern="^(boleta_honorarios|factura_afecta|por_confirmar)$",
    )


class PersonalNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int
    content: str
    created_at: datetime
    updated_at: datetime


class PersonalNoteCreate(BaseModel):
    content: str = Field(min_length=1, max_length=5000)


class UserFeedbackCreate(BaseModel):
    feedback_type: str = Field(
        pattern="^(acertada|poco_relevante|demasiado_costosa|incompatible|falso_positivo|futuro)$"
    )
    comment: str | None = Field(default=None, max_length=400)


class UserFeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int
    feedback_type: str
    comment: str | None = None
    created_at: datetime


class SavedSearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    filters: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    filters: dict[str, Any] = Field(default_factory=dict)


class OpportunitySummaryHito2Out(OpportunitySummaryOut):
    analysis: OpportunityAnalysisSummaryOut | None = None
    is_favorite: bool = False


class PaginatedOpportunitiesHito2Out(BaseModel):
    items: list[OpportunitySummaryHito2Out]
    total: int
    page: int
    page_size: int
    total_pages: int


class FavoriteOut(OpportunitySummaryHito2Out):
    opportunity_id: int
    tag: str | None = None
    favorited_at: datetime
    note_count: int = 0


class OpportunityDetailHito2Out(OpportunityDetailOut):
    analysis: OpportunityScoreOut | None = None
    evidences: list[OpportunityEvidenceOut] = Field(default_factory=list)
    financial_estimate: FinancialEstimateOut | None = None
    notes: list[PersonalNoteOut] = Field(default_factory=list)
    is_favorite: bool = False
    feedbacks: list[UserFeedbackOut] = Field(default_factory=list)


class ScenarioSimulationOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    scenario_key: str | None = None
    name: str | None = None
    label: str | None = None
    description: str | None = None
    compatible_count: int = 0
    capital_zero_count: int = 0
    delta_compatible: int = 0
    delta_capital_zero: int = 0


class ReanalyzeOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    analyzed: int = 0
    relevant: int = 0
    capital_zero: int = 0


def build_analysis_summary(score: Any | None) -> OpportunityAnalysisSummaryOut | None:
    if score is None:
        return None
    return OpportunityAnalysisSummaryOut(
        score=score.total_score,
        total_score=score.total_score,
        relevance_score=score.relevance_score,
        technical_score=score.technical_score,
        financial_score=score.financial_score,
        admin_tax_score=score.admin_tax_score,
        individual_score=score.individual_score,
        profitability_score=score.profitability_score,
        location_score=score.location_score,
        time_score=score.time_score,
        acquisition_type=score.acquisition_type,
        categories=safe_json_list(score.categories_json),
        capital_status=score.capital_status,
        capital_zero_eligible=score.capital_zero_eligible,
        eligibility_status=score.eligibility_status,
        priority_tier=score.priority_tier,
        primary_category=score.primary_category,
        modality=score.modality,
        has_hard_blocker=score.has_hard_blocker,
        explanation_summary=score.explanation_summary,
        estimated_profit_likely_clp=score.estimated_profit_likely_clp,
        blockers=safe_json_list(score.blockers_json),
        warnings=safe_json_list(score.warnings_json),
    )


def build_score_out(score: Any | None) -> OpportunityScoreOut | None:
    if score is None:
        return None
    return OpportunityScoreOut(
        opportunity_id=score.opportunity_id,
        relevance_score=score.relevance_score,
        technical_score=score.technical_score,
        financial_score=score.financial_score,
        admin_tax_score=score.admin_tax_score,
        individual_score=score.individual_score,
        profitability_score=score.profitability_score,
        location_score=score.location_score,
        time_score=score.time_score,
        total_score=score.total_score,
        priority_tier=score.priority_tier,
        acquisition_type=score.acquisition_type,
        modality=score.modality,
        categories=safe_json_list(score.categories_json),
        primary_category=score.primary_category,
        eligibility_status=score.eligibility_status,
        eligibility_flags=safe_json_list(score.eligibility_flags_json),
        has_hard_blocker=score.has_hard_blocker,
        capital_status=score.capital_status,
        capital_zero_eligible=score.capital_zero_eligible,
        estimated_capital_required_clp=score.estimated_capital_required_clp,
        estimated_profit_min_clp=score.estimated_profit_min_clp,
        estimated_profit_likely_clp=score.estimated_profit_likely_clp,
        estimated_profit_max_clp=score.estimated_profit_max_clp,
        estimated_hours_likely=score.estimated_hours_likely,
        information_quality_score=score.information_quality_score,
        analysis_confidence=score.analysis_confidence,
        explanation_summary=score.explanation_summary,
        matched_signals=safe_json_list(score.matched_signals_json),
        blockers=safe_json_list(score.blockers_json),
        warnings=safe_json_list(score.warnings_json),
        analyzed_at=score.analyzed_at,
    )


def build_financial_estimate_out(estimate: Any | None) -> FinancialEstimateOut | None:
    if estimate is None:
        return None
    return FinancialEstimateOut(
        id=estimate.id,
        opportunity_id=estimate.opportunity_id,
        is_manual_override=estimate.is_manual_override,
        budget_includes_tax=estimate.budget_includes_tax,
        proposed_offer_clp=estimate.proposed_offer_clp,
        materials_cost_clp=estimate.materials_cost_clp,
        merchandise_cost_clp=estimate.merchandise_cost_clp,
        licenses_cost_clp=estimate.licenses_cost_clp,
        tools_cost_clp=estimate.tools_cost_clp,
        transport_cost_clp=estimate.transport_cost_clp,
        parking_tolls_clp=estimate.parking_tolls_clp,
        shipping_cost_clp=estimate.shipping_cost_clp,
        subcontract_cost_clp=estimate.subcontract_cost_clp,
        guarantee_cost_clp=estimate.guarantee_cost_clp,
        contingency_reserve_clp=estimate.contingency_reserve_clp,
        estimated_hours=estimate.estimated_hours,
        hourly_rate_clp=estimate.hourly_rate_clp,
        payment_days_estimated=estimate.payment_days_estimated,
        retention_rate_pct=estimate.retention_rate_pct,
        tax_doc_type=estimate.tax_doc_type,
        max_working_capital_clp=estimate.max_working_capital_clp,
        gross_income_clp=estimate.gross_income_clp,
        retention_amount_clp=estimate.retention_amount_clp,
        vat_amount_clp=estimate.vat_amount_clp,
        net_cash_received_clp=estimate.net_cash_received_clp,
        direct_costs_clp=estimate.direct_costs_clp,
        estimated_profit_clp=estimate.estimated_profit_clp,
        effective_hourly_income_clp=estimate.effective_hourly_income_clp,
        scenarios=safe_json_dict(estimate.scenarios_json),
        uncertainty_level=estimate.uncertainty_level,
        is_incomplete=estimate.is_incomplete,
        updated_at=estimate.updated_at,
    )
