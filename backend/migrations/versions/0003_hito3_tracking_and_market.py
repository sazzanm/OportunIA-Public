"""Seguimiento Kanban, notificaciones, órdenes de compra e inteligencia de mercado (Hito 3).

Revision ID: 0003_hito3_tracking_and_market
Revises: 0002_hito2_intelligence
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003_hito3_tracking_and_market"
down_revision = "0002_hito2_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "submissions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_budget_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("offered_amount_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("actual_cost_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("estimated_hours", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("actual_hours", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("income_received_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("payment_status", sa.String(length=30), nullable=False),
        sa.Column("expected_payment_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("loss_reason", sa.String(length=400), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("checklist_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("opportunity_id"),
    )
    op.create_index("ix_submissions_deadline_at", "submissions", ["deadline_at"])
    op.create_index("ix_submissions_opportunity_id", "submissions", ["opportunity_id"])
    op.create_index("ix_submissions_stage", "submissions", ["stage"])

    op.create_table(
        "submission_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("submission_id", sa.Integer(), nullable=False),
        sa.Column("from_stage", sa.String(length=40), nullable=True),
        sa.Column("to_stage", sa.String(length=40), nullable=False),
        sa.Column("comment", sa.String(length=400), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["submission_id"], ["submissions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_submission_history_submission_id", "submission_history", ["submission_id"])

    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("submission_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_completed", sa.Boolean(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["submission_id"], ["submissions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tasks_due_at", "tasks", ["due_at"])
    op.create_index("ix_tasks_is_completed", "tasks", ["is_completed"])
    op.create_index("ix_tasks_opportunity_id", "tasks", ["opportunity_id"])
    op.create_index("ix_tasks_submission_id", "tasks", ["submission_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("dedup_key", sa.String(length=180), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("action_path", sa.String(length=255), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedup_key"),
    )
    op.create_index("ix_notifications_dedup_key", "notifications", ["dedup_key"])
    op.create_index("ix_notifications_event_type", "notifications", ["event_type"])
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"])
    op.create_index("ix_notifications_opportunity_id", "notifications", ["opportunity_id"])
    op.create_index("ix_notifications_read_created", "notifications", ["is_read", "created_at"])

    op.create_table(
        "suppliers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=80), nullable=True),
        sa.Column("rut", sa.String(length=30), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("activity", sa.String(length=255), nullable=True),
        sa.Column("region_name", sa.String(length=120), nullable=True),
        sa.Column("commune", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rut"),
    )
    op.create_index("ix_suppliers_code", "suppliers", ["code"])
    op.create_index("ix_suppliers_name", "suppliers", ["name"])
    op.create_index("ix_suppliers_rut", "suppliers", ["rut"])

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("oc_code", sa.String(length=100), nullable=False),
        sa.Column("tender_code", sa.String(length=100), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("oc_type", sa.String(length=20), nullable=True),
        sa.Column("status_code", sa.String(length=30), nullable=False),
        sa.Column("status_label", sa.String(length=120), nullable=True),
        sa.Column("buyer_id", sa.Integer(), nullable=True),
        sa.Column("buyer_code", sa.String(length=80), nullable=True),
        sa.Column("buyer_name", sa.String(length=255), nullable=True),
        sa.Column("buyer_rut", sa.String(length=30), nullable=True),
        sa.Column("region_code", sa.Integer(), nullable=True),
        sa.Column("region_name", sa.String(length=120), nullable=True),
        sa.Column("commune", sa.String(length=120), nullable=True),
        sa.Column("supplier_id", sa.Integer(), nullable=True),
        sa.Column("supplier_rut", sa.String(length=30), nullable=True),
        sa.Column("supplier_name", sa.String(length=255), nullable=True),
        sa.Column("currency", sa.String(length=20), nullable=True),
        sa.Column("net_amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("tax_amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("discounts_amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("charges_amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("total_amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("total_amount_clp", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("payment_terms", sa.String(length=120), nullable=True),
        sa.Column("dispatch_type", sa.String(length=120), nullable=True),
        sa.Column("created_at_source", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detail_fetched", sa.Boolean(), nullable=False),
        sa.Column("raw_json", sa.Text(), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("oc_code"),
    )
    op.create_index("ix_po_buyer_supplier", "purchase_orders", ["buyer_id", "supplier_id"])
    op.create_index("ix_po_status_created", "purchase_orders", ["status_code", "created_at_source"])
    op.create_index("ix_purchase_orders_buyer_id", "purchase_orders", ["buyer_id"])
    op.create_index("ix_purchase_orders_buyer_name", "purchase_orders", ["buyer_name"])
    op.create_index("ix_purchase_orders_created_at_source", "purchase_orders", ["created_at_source"])
    op.create_index("ix_purchase_orders_oc_code", "purchase_orders", ["oc_code"])
    op.create_index("ix_purchase_orders_region_code", "purchase_orders", ["region_code"])
    op.create_index("ix_purchase_orders_status_code", "purchase_orders", ["status_code"])
    op.create_index("ix_purchase_orders_supplier_id", "purchase_orders", ["supplier_id"])
    op.create_index("ix_purchase_orders_supplier_name", "purchase_orders", ["supplier_name"])
    op.create_index("ix_purchase_orders_supplier_rut", "purchase_orders", ["supplier_rut"])
    op.create_index("ix_purchase_orders_tender_code", "purchase_orders", ["tender_code"])

    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), nullable=False),
        sa.Column("correlative", sa.Integer(), nullable=True),
        sa.Column("category_code", sa.String(length=80), nullable=True),
        sa.Column("category_name", sa.String(length=400), nullable=True),
        sa.Column("product_code", sa.String(length=80), nullable=True),
        sa.Column("buyer_spec", sa.Text(), nullable=True),
        sa.Column("supplier_spec", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=16, scale=4), nullable=True),
        sa.Column("currency", sa.String(length=20), nullable=True),
        sa.Column("unit_price_net", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("total_amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_purchase_order_items_purchase_order_id", "purchase_order_items", ["purchase_order_id"])

    op.create_table(
        "resale_quotes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=True),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("sku", sa.String(length=120), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("distributor", sa.String(length=150), nullable=True),
        sa.Column("reference_url", sa.String(length=500), nullable=True),
        sa.Column("unit_cost_clp", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("includes_vat", sa.Boolean(), nullable=False),
        sa.Column("has_stock", sa.Boolean(), nullable=False),
        sa.Column("shipping_cost_clp", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("installation_cost_clp", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("warranty_cost_clp", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("target_margin_pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("supplier_payment_days", sa.Integer(), nullable=False),
        sa.Column("buyer_payment_days", sa.Integer(), nullable=False),
        sa.Column("confirmed_credit", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resale_quotes_opportunity_id", "resale_quotes", ["opportunity_id"])


def downgrade() -> None:
    op.drop_table("resale_quotes")
    op.drop_table("purchase_order_items")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")
    op.drop_table("notifications")
    op.drop_table("tasks")
    op.drop_table("submission_history")
    op.drop_table("submissions")
