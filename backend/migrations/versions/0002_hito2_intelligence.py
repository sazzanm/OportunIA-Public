"""Tablas de inteligencia comercial, palabras clave, Capital $0, favoritos y progreso sync (Hito 2).

Revision ID: 0002_hito2_intelligence
Revises: 0001_initial_schema
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_hito2_intelligence"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("sync_runs") as batch_op:
        batch_op.add_column(sa.Column("stage", sa.String(length=60), nullable=True))
        batch_op.add_column(sa.Column("progress_message", sa.String(length=255), nullable=True))

    op.create_table(
        "keyword_categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("default_weight", sa.Float(), nullable=False),
        sa.Column("is_service_category", sa.Boolean(), nullable=False),
        sa.Column("requires_merchandise", sa.Boolean(), nullable=False),
        sa.Column("requires_special_tools", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_keyword_categories_slug", "keyword_categories", ["slug"])

    op.create_table(
        "keywords",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("term", sa.String(length=150), nullable=False),
        sa.Column("normalized_term", sa.String(length=150), nullable=False),
        sa.Column("concept_group", sa.String(length=80), nullable=False),
        sa.Column("match_mode", sa.String(length=20), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["category_id"], ["keyword_categories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("category_id", "normalized_term", name="uq_keyword_cat_norm"),
    )
    op.create_index("ix_keywords_category_id", "keywords", ["category_id"])
    op.create_index("ix_keywords_normalized_term", "keywords", ["normalized_term"])

    op.create_table(
        "keyword_exclusions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("term", sa.String(length=150), nullable=False),
        sa.Column("normalized_term", sa.String(length=150), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("is_contextual", sa.Boolean(), nullable=False),
        sa.Column("override_categories_json", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_term"),
    )
    op.create_index("ix_keyword_exclusions_normalized_term", "keyword_exclusions", ["normalized_term"])

    op.create_table(
        "opportunity_scores",
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("relevance_score", sa.Float(), nullable=False),
        sa.Column("technical_score", sa.Float(), nullable=False),
        sa.Column("financial_score", sa.Float(), nullable=False),
        sa.Column("admin_tax_score", sa.Float(), nullable=False),
        sa.Column("individual_score", sa.Float(), nullable=False),
        sa.Column("profitability_score", sa.Float(), nullable=False),
        sa.Column("location_score", sa.Float(), nullable=False),
        sa.Column("time_score", sa.Float(), nullable=False),
        sa.Column("total_score", sa.Float(), nullable=False),
        sa.Column("priority_tier", sa.String(length=40), nullable=False),
        sa.Column("acquisition_type", sa.String(length=30), nullable=False),
        sa.Column("modality", sa.String(length=30), nullable=False),
        sa.Column("categories_json", sa.Text(), nullable=False),
        sa.Column("primary_category", sa.String(length=80), nullable=True),
        sa.Column("eligibility_status", sa.String(length=60), nullable=False),
        sa.Column("eligibility_flags_json", sa.Text(), nullable=False),
        sa.Column("has_hard_blocker", sa.Boolean(), nullable=False),
        sa.Column("capital_status", sa.String(length=20), nullable=False),
        sa.Column("capital_zero_eligible", sa.Boolean(), nullable=False),
        sa.Column("estimated_capital_required_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_profit_min_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_profit_likely_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_profit_max_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_hours_likely", sa.Float(), nullable=True),
        sa.Column("information_quality_score", sa.Float(), nullable=False),
        sa.Column("analysis_confidence", sa.Float(), nullable=False),
        sa.Column("explanation_summary", sa.Text(), nullable=False),
        sa.Column("matched_signals_json", sa.Text(), nullable=False),
        sa.Column("blockers_json", sa.Text(), nullable=False),
        sa.Column("warnings_json", sa.Text(), nullable=False),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("opportunity_id"),
    )
    op.create_index("ix_opp_scores_capital", "opportunity_scores", ["capital_zero_eligible", "capital_status"])
    op.create_index("ix_opp_scores_elig", "opportunity_scores", ["eligibility_status", "has_hard_blocker"])
    op.create_index("ix_opp_scores_total_tier", "opportunity_scores", ["total_score", "priority_tier"])
    op.create_index("ix_opportunity_scores_capital_zero_eligible", "opportunity_scores", ["capital_zero_eligible"])
    op.create_index("ix_opportunity_scores_primary_category", "opportunity_scores", ["primary_category"])
    op.create_index("ix_opportunity_scores_total_score", "opportunity_scores", ["total_score"])

    op.create_table(
        "opportunity_evidence",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("evidence_type", sa.String(length=40), nullable=False),
        sa.Column("source_field", sa.String(length=60), nullable=False),
        sa.Column("snippet", sa.String(length=400), nullable=False),
        sa.Column("rule_code", sa.String(length=80), nullable=False),
        sa.Column("impact", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_opportunity_evidence_opportunity_id", "opportunity_evidence", ["opportunity_id"])

    op.create_table(
        "financial_estimates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("is_manual_override", sa.Boolean(), nullable=False),
        sa.Column("budget_includes_tax", sa.Boolean(), nullable=True),
        sa.Column("proposed_offer_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("materials_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("merchandise_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("licenses_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("tools_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("transport_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("parking_tolls_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("shipping_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("subcontract_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("guarantee_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("contingency_reserve_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_hours", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("hourly_rate_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("payment_days_estimated", sa.Integer(), nullable=True),
        sa.Column("retention_rate_pct", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("tax_doc_type", sa.String(length=40), nullable=False),
        sa.Column("max_working_capital_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("gross_income_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("retention_amount_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("vat_amount_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("net_cash_received_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("direct_costs_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_profit_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("effective_hourly_income_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("scenarios_json", sa.Text(), nullable=False),
        sa.Column("uncertainty_level", sa.String(length=20), nullable=False),
        sa.Column("is_incomplete", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("opportunity_id"),
    )
    op.create_index("ix_financial_estimates_opportunity_id", "financial_estimates", ["opportunity_id"])

    op.create_table(
        "favorites",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("tag", sa.String(length=60), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("opportunity_id"),
    )
    op.create_index("ix_favorites_opportunity_id", "favorites", ["opportunity_id"])

    op.create_table(
        "personal_notes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_personal_notes_opportunity_id", "personal_notes", ["opportunity_id"])

    op.create_table(
        "user_feedback",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("feedback_type", sa.String(length=40), nullable=False),
        sa.Column("comment", sa.String(length=400), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_feedback_feedback_type", "user_feedback", ["feedback_type"])
    op.create_index("ix_user_feedback_opportunity_id", "user_feedback", ["opportunity_id"])

    op.create_table(
        "saved_searches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )


def downgrade() -> None:
    op.drop_table("saved_searches")
    op.drop_table("user_feedback")
    op.drop_table("personal_notes")
    op.drop_table("favorites")
    op.drop_table("financial_estimates")
    op.drop_table("opportunity_evidence")
    op.drop_table("opportunity_scores")
    op.drop_table("keyword_exclusions")
    op.drop_table("keywords")
    op.drop_table("keyword_categories")
    with op.batch_alter_table("sync_runs") as batch_op:
        batch_op.drop_column("progress_message")
        batch_op.drop_column("stage")
