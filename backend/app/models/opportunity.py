from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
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


class Buyer(Base):
    __tablename__ = "buyers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organism_code: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    rut: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    unit_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    unit_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    region_code: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    region_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commune: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_watched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    opportunities: Mapped[list[Opportunity]] = relationship(back_populates="buyer")


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("source", "mechanism", "external_code", name="uq_opportunity_source_mech_code"),
        Index("ix_opportunities_closing_status", "closing_at", "status_code"),
        Index("ix_opportunities_mechanism_region", "mechanism", "region_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="mercado_publico")
    mechanism: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # compra_agil | licitacion
    external_code: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    process_type: Mapped[str | None] = mapped_column(String(40), nullable=True)  # L1, LE, LP, etc.

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    status_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    status_label: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Compra Ágil: 1=primer llamado, 2=segundo llamado, None=desconocido/no aplica (jamás inferido)
    call_number: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    call_label: Mapped[str | None] = mapped_column(String(120), nullable=True)

    buyer_id: Mapped[int | None] = mapped_column(ForeignKey("buyers.id", ondelete="SET NULL"), nullable=True, index=True)
    buyer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    buyer_rut: Mapped[str | None] = mapped_column(String(30), nullable=True)
    region_code: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    region_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commune: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    delivery_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    closing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    questions_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    questions_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    answers_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    currency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    budget_type: Mapped[str | None] = mapped_column(String(60), nullable=True)  # Disponible | Estimado | Referencial
    budget_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    budget_amount_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    budget_visible: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    payment_terms_raw: Mapped[str | None] = mapped_column(String(120), nullable=True)
    offers_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Relación con Orden de Compra (sin asumir equivalencia entre id_orden_compra, id_oc y codigo)
    related_oc_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    related_oc_internal_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    related_oc_code: Mapped[str | None] = mapped_column(String(100), nullable=True)

    official_url: Mapped[str] = mapped_column(String(500), nullable=False)
    detail_fetched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_fixture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    buyer: Mapped[Buyer | None] = relationship(back_populates="opportunities", lazy="selectin")
    items: Mapped[list[OpportunityItem]] = relationship(
        back_populates="opportunity", cascade="all, delete-orphan", lazy="selectin"
    )
    documents: Mapped[list[OpportunityDocument]] = relationship(
        back_populates="opportunity", cascade="all, delete-orphan", lazy="selectin"
    )
    versions: Mapped[list[OpportunityVersion]] = relationship(
        back_populates="opportunity", cascade="all, delete-orphan", order_by="OpportunityVersion.detected_at.desc()"
    )


class OpportunityItem(Base):
    __tablename__ = "opportunity_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    correlative: Mapped[int | None] = mapped_column(Integer, nullable=True)
    product_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    category_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    category_name: Mapped[str | None] = mapped_column(String(400), nullable=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit_of_measure: Mapped[str | None] = mapped_column(String(80), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    opportunity: Mapped[Opportunity] = relationship(back_populates="items")


class OpportunityDocument(Base):
    __tablename__ = "opportunity_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int | None] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=True, index=True
    )
    external_doc_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    doc_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_manual_upload: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    extraction_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_prompt_injection_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extraction_error: Mapped[str | None] = mapped_column(String(400), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    opportunity: Mapped[Opportunity | None] = relationship(back_populates="documents")


class OpportunityVersion(Base):
    __tablename__ = "opportunity_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    change_summary: Mapped[str] = mapped_column(String(500), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(60), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(60), nullable=True)
    previous_closing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    new_closing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    opportunity: Mapped[Opportunity] = relationship(back_populates="versions")
