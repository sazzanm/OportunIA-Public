"""Procesamiento documental, análisis IA local, y borradores de propuestas (Hito 4).

Revision ID: 0004_hito4_documents_ai_proposals
Revises: 0003_hito3_tracking_and_market
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0004_hito4_documents_ai_proposals"
down_revision = "0003_hito3_tracking_and_market"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("opportunity_documents") as batch_op:
        batch_op.alter_column(
            "opportunity_id",
            existing_type=sa.Integer(),
            nullable=True,
        )
        batch_op.add_column(sa.Column("mime_type", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("file_size_bytes", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("sha256_hash", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column(
                "extraction_status",
                sa.String(length=30),
                nullable=False,
                server_default="pending",
            )
        )
        batch_op.add_column(sa.Column("page_count", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "has_prompt_injection_flag",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(sa.Column("extraction_error", sa.String(length=400), nullable=True))
        batch_op.add_column(sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index("ix_opportunity_documents_sha256_hash", ["sha256_hash"], unique=False)

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["opportunity_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"], unique=False)
    op.create_index("ix_document_chunks_opportunity_id", "document_chunks", ["opportunity_id"], unique=False)
    op.create_index("ix_doc_chunks_doc_page", "document_chunks", ["document_id", "page_number"], unique=False)

    op.create_table(
        "document_findings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("finding_type", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="info"),
        sa.Column("page_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("snippet", sa.String(length=600), nullable=False),
        sa.Column("matched_rule", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["opportunity_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_document_findings_document_id", "document_findings", ["document_id"], unique=False)
    op.create_index("ix_document_findings_opportunity_id", "document_findings", ["opportunity_id"], unique=False)
    op.create_index("ix_document_findings_finding_type", "document_findings", ["finding_type"], unique=False)
    op.create_index("ix_doc_findings_doc_sev", "document_findings", ["document_id", "severity"], unique=False)

    op.create_table(
        "ai_analyses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.Column("analysis_mode", sa.String(length=30), nullable=False, server_default="deterministic"),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("prompt_version", sa.String(length=40), nullable=False, server_default="v1.0"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.7"),
        sa.Column("injection_detected", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("injection_flags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("structured_result_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("evidences_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["opportunity_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_analyses_opportunity_id", "ai_analyses", ["opportunity_id"], unique=False)
    op.create_index("ix_ai_analyses_document_id", "ai_analyses", ["document_id"], unique=False)

    op.create_table(
        "proposal_drafts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("submission_id", sa.Integer(), nullable=True),
        sa.Column("draft_type", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("incomplete_fields_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("generation_mode", sa.String(length=30), nullable=False, server_default="deterministic"),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["submission_id"], ["submissions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_proposal_drafts_opportunity_id", "proposal_drafts", ["opportunity_id"], unique=False)
    op.create_index("ix_proposal_drafts_submission_id", "proposal_drafts", ["submission_id"], unique=False)
    op.create_index("ix_proposal_drafts_draft_type", "proposal_drafts", ["draft_type"], unique=False)


def downgrade() -> None:
    op.drop_table("proposal_drafts")
    op.drop_table("ai_analyses")
    op.drop_table("document_findings")
    op.drop_table("document_chunks")
    with op.batch_alter_table("opportunity_documents") as batch_op:
        batch_op.drop_index("ix_opportunity_documents_sha256_hash")
        batch_op.drop_column("processed_at")
        batch_op.drop_column("extraction_error")
        batch_op.drop_column("has_prompt_injection_flag")
        batch_op.drop_column("page_count")
        batch_op.drop_column("extraction_status")
        batch_op.drop_column("sha256_hash")
        batch_op.drop_column("file_size_bytes")
        batch_op.drop_column("mime_type")
        batch_op.alter_column(
            "opportunity_id",
            existing_type=sa.Integer(),
            nullable=False,
        )
