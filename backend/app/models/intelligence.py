from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class KeywordCategory(Base):
    __tablename__ = "keyword_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    default_weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    is_service_category: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    requires_merchandise: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_special_tools: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=10)

    keywords: Mapped[list[Keyword]] = relationship(
        back_populates="category", cascade="all, delete-orphan", lazy="selectin"
    )


class Keyword(Base):
    __tablename__ = "keywords"
    __table_args__ = (
        UniqueConstraint("category_id", "normalized_term", name="uq_keyword_cat_norm"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("keyword_categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    term: Mapped[str] = mapped_column(String(150), nullable=False)
    normalized_term: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    concept_group: Mapped[str] = mapped_column(String(80), nullable=False, default="general")
    match_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="word")  # word | exact | partial
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    category: Mapped[KeywordCategory] = relationship(back_populates="keywords")


class KeywordExclusion(Base):
    __tablename__ = "keyword_exclusions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    term: Mapped[str] = mapped_column(String(150), nullable=False)
    normalized_term: Mapped[str] = mapped_column(String(150), nullable=False, unique=True, index=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_contextual: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    override_categories_json: Mapped[str] = mapped_column(Text, nullable=False, default='["desarrollo_software","automatizacion_ia","analisis_datos"]')
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class OpportunityScore(Base):
    __tablename__ = "opportunity_scores"
    __table_args__ = (
        Index("ix_opp_scores_total_tier", "total_score", "priority_tier"),
        Index("ix_opp_scores_capital", "capital_zero_eligible", "capital_status"),
        Index("ix_opp_scores_elig", "eligibility_status", "has_hard_blocker"),
    )

    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), primary_key=True
    )
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    technical_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    financial_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    admin_tax_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    individual_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    profitability_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    location_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    time_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, index=True)

    priority_tier: Mapped[str] = mapped_column(String(40), nullable=False, default="poco_relevante")
    acquisition_type: Mapped[str] = mapped_column(String(30), nullable=False, default="desconocido")  # servicio | producto | mixto | desconocido
    modality: Mapped[str] = mapped_column(String(30), nullable=False, default="desconocido")  # remoto | presencial | mixto | desconocido
    categories_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    primary_category: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)

    eligibility_status: Mapped[str] = mapped_column(String(60), nullable=False, default="informacion_insuficiente")
    eligibility_flags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    has_hard_blocker: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    capital_status: Mapped[str] = mapped_column(String(20), nullable=False, default="amarillo")  # verde | amarillo | rojo
    capital_zero_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    estimated_capital_required_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    estimated_profit_min_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    estimated_profit_likely_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    estimated_profit_max_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    estimated_hours_likely: Mapped[float | None] = mapped_column(Float, nullable=True)

    information_quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    analysis_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    matched_signals_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    blockers_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class OpportunityEvidence(Base):
    __tablename__ = "opportunity_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)  # keyword | exclusion | eligibility | finance
    source_field: Mapped[str] = mapped_column(String(60), nullable=False)  # title | description | items | metadata
    snippet: Mapped[str] = mapped_column(String(400), nullable=False)
    rule_code: Mapped[str] = mapped_column(String(80), nullable=False)
    impact: Mapped[str] = mapped_column(String(30), nullable=False)  # positive | warning | blocker | neutral
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class FinancialEstimate(Base):
    __tablename__ = "financial_estimates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    is_manual_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    budget_includes_tax: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    proposed_offer_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    materials_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    merchandise_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    licenses_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    tools_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    transport_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    parking_tolls_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    shipping_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    subcontract_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    guarantee_cost_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    contingency_reserve_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)

    estimated_hours: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    hourly_rate_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    payment_days_estimated: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retention_rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    tax_doc_type: Mapped[str] = mapped_column(String(40), nullable=False, default="boleta_honorarios")  # boleta_honorarios | factura_afecta | por_confirmar

    max_working_capital_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    gross_income_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    retention_amount_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    vat_amount_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    net_cash_received_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    direct_costs_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    estimated_profit_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    effective_hourly_income_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)

    scenarios_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    uncertainty_level: Mapped[str] = mapped_column(String(20), nullable=False, default="alta")  # baja | media | alta
    is_incomplete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Favorite(Base):
    __tablename__ = "favorites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    tag: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PersonalNote(Base):
    __tablename__ = "personal_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class UserFeedback(Base):
    __tablename__ = "user_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    feedback_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # acertada | poco_relevante | demasiado_costosa | incompatible | falso_positivo | futuro
    comment: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SavedSearch(Base):
    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
