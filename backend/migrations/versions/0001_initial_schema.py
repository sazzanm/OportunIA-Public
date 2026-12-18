"""Esquema inicial de OportunIA (Hito 1) con SQLite FTS5.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_profile",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("profession", sa.String(length=150), nullable=False),
        sa.Column("years_experience", sa.Integer(), nullable=False),
        sa.Column("region_code", sa.Integer(), nullable=False),
        sa.Column("region_name", sa.String(length=120), nullable=False),
        sa.Column("commune", sa.String(length=120), nullable=False),
        sa.Column("employment_status", sa.String(length=80), nullable=False),
        sa.Column("available_capital_clp", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("merchandise_capital_clp", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("hourly_rate_target_clp", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("weekly_available_hours", sa.Integer(), nullable=False),
        sa.Column("prefers_individual_execution", sa.Boolean(), nullable=False),
        sa.Column("has_vehicle", sa.Boolean(), nullable=False),
        sa.Column("person_type", sa.String(length=50), nullable=False),
        sa.Column("tax_regime", sa.String(length=50), nullable=False),
        sa.Column("can_issue_boleta_honorarios", sa.Boolean(), nullable=False),
        sa.Column("can_issue_factura", sa.Boolean(), nullable=False),
        sa.Column("has_first_category", sa.Boolean(), nullable=False),
        sa.Column("has_emt_classification", sa.Boolean(), nullable=False),
        sa.Column("is_mp_registered", sa.Boolean(), nullable=False),
        sa.Column("is_mp_habil", sa.Boolean(), nullable=False),
        sa.Column("mp_accreditation_valid_until", sa.Date(), nullable=True),
        sa.Column("mp_rubros_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "user_skills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("proficiency_level", sa.String(length=40), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["profile_id"], ["user_profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_skills_profile_id", "user_skills", ["profile_id"])

    op.create_table(
        "user_resources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("resource_type", sa.String(length=60), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["profile_id"], ["user_profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_resources_profile_id", "user_resources", ["profile_id"])

    op.create_table(
        "tax_activities",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("sii_code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("tax_category", sa.String(length=40), nullable=False),
        sa.Column("vat_exempt", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["user_profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tax_activities_profile_id", "tax_activities", ["profile_id"])

    op.create_table(
        "geographic_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("zone_priority", sa.Integer(), nullable=False),
        sa.Column("region_code", sa.Integer(), nullable=True),
        sa.Column("region_name", sa.String(length=120), nullable=False),
        sa.Column("commune", sa.String(length=120), nullable=True),
        sa.Column("modality", sa.String(length=40), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["user_profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_geographic_preferences_profile_id", "geographic_preferences", ["profile_id"])

    op.create_table(
        "settings",
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "buyers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organism_code", sa.String(length=80), nullable=True),
        sa.Column("rut", sa.String(length=30), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("unit_code", sa.String(length=80), nullable=True),
        sa.Column("unit_name", sa.String(length=255), nullable=True),
        sa.Column("region_code", sa.Integer(), nullable=True),
        sa.Column("region_name", sa.String(length=120), nullable=True),
        sa.Column("commune", sa.String(length=120), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("is_watched", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_buyers_name", "buyers", ["name"])
    op.create_index("ix_buyers_organism_code", "buyers", ["organism_code"])
    op.create_index("ix_buyers_region_code", "buyers", ["region_code"])
    op.create_index("ix_buyers_rut", "buyers", ["rut"])

    op.create_table(
        "opportunities",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("mechanism", sa.String(length=40), nullable=False),
        sa.Column("external_code", sa.String(length=100), nullable=False),
        sa.Column("process_type", sa.String(length=40), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status_code", sa.String(length=60), nullable=False),
        sa.Column("status_label", sa.String(length=120), nullable=True),
        sa.Column("call_number", sa.Integer(), nullable=True),
        sa.Column("call_label", sa.String(length=120), nullable=True),
        sa.Column("buyer_id", sa.Integer(), nullable=True),
        sa.Column("buyer_name", sa.String(length=255), nullable=True),
        sa.Column("buyer_rut", sa.String(length=30), nullable=True),
        sa.Column("region_code", sa.Integer(), nullable=True),
        sa.Column("region_name", sa.String(length=120), nullable=True),
        sa.Column("commune", sa.String(length=120), nullable=True),
        sa.Column("delivery_address", sa.String(length=500), nullable=True),
        sa.Column("delivery_days", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closing_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("questions_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("questions_end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("answers_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("currency", sa.String(length=20), nullable=True),
        sa.Column("budget_type", sa.String(length=60), nullable=True),
        sa.Column("budget_amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("budget_amount_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("budget_visible", sa.Boolean(), nullable=True),
        sa.Column("payment_terms_raw", sa.String(length=120), nullable=True),
        sa.Column("offers_count", sa.Integer(), nullable=True),
        sa.Column("related_oc_id", sa.Integer(), nullable=True),
        sa.Column("related_oc_internal_id", sa.Integer(), nullable=True),
        sa.Column("related_oc_code", sa.String(length=100), nullable=True),
        sa.Column("official_url", sa.String(length=500), nullable=False),
        sa.Column("detail_fetched", sa.Boolean(), nullable=False),
        sa.Column("is_fixture", sa.Boolean(), nullable=False),
        sa.Column("raw_summary_json", sa.Text(), nullable=True),
        sa.Column("raw_detail_json", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source", "mechanism", "external_code", name="uq_opportunity_source_mech_code"),
    )
    op.create_index("ix_opportunities_buyer_id", "opportunities", ["buyer_id"])
    op.create_index("ix_opportunities_call_number", "opportunities", ["call_number"])
    op.create_index("ix_opportunities_closing_at", "opportunities", ["closing_at"])
    op.create_index("ix_opportunities_closing_status", "opportunities", ["closing_at", "status_code"])
    op.create_index("ix_opportunities_detail_fetched", "opportunities", ["detail_fetched"])
    op.create_index("ix_opportunities_external_code", "opportunities", ["external_code"])
    op.create_index("ix_opportunities_mechanism", "opportunities", ["mechanism"])
    op.create_index("ix_opportunities_mechanism_region", "opportunities", ["mechanism", "region_code"])
    op.create_index("ix_opportunities_published_at", "opportunities", ["published_at"])
    op.create_index("ix_opportunities_region_code", "opportunities", ["region_code"])
    op.create_index("ix_opportunities_status_code", "opportunities", ["status_code"])

    op.create_table(
        "opportunity_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("correlative", sa.Integer(), nullable=True),
        sa.Column("product_code", sa.String(length=80), nullable=True),
        sa.Column("category_code", sa.String(length=80), nullable=True),
        sa.Column("category_name", sa.String(length=400), nullable=True),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("unit_of_measure", sa.String(length=80), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=16, scale=4), nullable=True),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_opportunity_items_opportunity_id", "opportunity_items", ["opportunity_id"])

    op.create_table(
        "opportunity_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("external_doc_id", sa.String(length=120), nullable=True),
        sa.Column("filename", sa.String(length=300), nullable=False),
        sa.Column("doc_type", sa.String(length=80), nullable=True),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("local_path", sa.String(length=500), nullable=True),
        sa.Column("is_manual_upload", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_opportunity_documents_opportunity_id", "opportunity_documents", ["opportunity_id"])

    op.create_table(
        "opportunity_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("change_summary", sa.String(length=500), nullable=False),
        sa.Column("previous_status", sa.String(length=60), nullable=True),
        sa.Column("new_status", sa.String(length=60), nullable=True),
        sa.Column("previous_closing_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_closing_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snapshot_json", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_opportunity_versions_opportunity_id", "opportunity_versions", ["opportunity_id"])

    op.create_table(
        "sync_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("trigger", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("records_fetched", sa.Integer(), nullable=False),
        sa.Column("records_created", sa.Integer(), nullable=False),
        sa.Column("records_updated", sa.Integer(), nullable=False),
        sa.Column("details_enriched", sa.Integer(), nullable=False),
        sa.Column("api_requests_used", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sync_runs_source", "sync_runs", ["source"])
    op.create_index("ix_sync_runs_status", "sync_runs", ["status"])

    op.create_table(
        "sync_checkpoints",
        sa.Column("source", sa.String(length=60), nullable=False),
        sa.Column("last_successful_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cursor_iso", sa.String(length=80), nullable=True),
        sa.Column("last_page_processed", sa.Integer(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("source"),
    )

    op.create_table(
        "api_usage",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("api_name", sa.String(length=40), nullable=False),
        sa.Column("requests_count", sa.Integer(), nullable=False),
        sa.Column("retries_count", sa.Integer(), nullable=False),
        sa.Column("errors_count", sa.Integer(), nullable=False),
        sa.Column("rate_limited_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_suspended", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usage_date", "api_name", name="uq_api_usage_date_api"),
    )
    op.create_index("ix_api_usage_usage_date", "api_usage", ["usage_date"])

    op.execute(
        """
        CREATE VIRTUAL TABLE opportunities_fts USING fts5(
            opportunity_id UNINDEXED,
            external_code,
            title,
            description,
            buyer_name,
            items_text,
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS opportunities_fts;")
    op.drop_table("api_usage")
    op.drop_table("sync_checkpoints")
    op.drop_table("sync_runs")
    op.drop_table("opportunity_versions")
    op.drop_table("opportunity_documents")
    op.drop_table("opportunity_items")
    op.drop_table("opportunities")
    op.drop_table("buyers")
    op.drop_table("settings")
    op.drop_table("geographic_preferences")
    op.drop_table("tax_activities")
    op.drop_table("user_resources")
    op.drop_table("user_skills")
    op.drop_table("user_profile")
