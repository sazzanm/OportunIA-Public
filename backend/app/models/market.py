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
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    rut: Mapped[str | None] = mapped_column(String(30), nullable=True, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    activity: Mapped[str | None] = mapped_column(String(255), nullable=True)
    region_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commune: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(back_populates="supplier")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        Index("ix_po_status_created", "status_code", "created_at_source"),
        Index("ix_po_buyer_supplier", "buyer_id", "supplier_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    oc_code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    tender_code: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    oc_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # SE | CM | etc.
    status_code: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # 4,5,6,9,12,13,14,15
    status_label: Mapped[str | None] = mapped_column(String(120), nullable=True)

    buyer_id: Mapped[int | None] = mapped_column(ForeignKey("buyers.id", ondelete="SET NULL"), nullable=True, index=True)
    buyer_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    buyer_name: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    buyer_rut: Mapped[str | None] = mapped_column(String(30), nullable=True)
    region_code: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    region_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commune: Mapped[str | None] = mapped_column(String(120), nullable=True)

    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True)
    supplier_rut: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    supplier_name: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)

    currency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    net_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    tax_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    discounts_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    charges_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    total_amount_clp: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    payment_terms: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dispatch_type: Mapped[str | None] = mapped_column(String(120), nullable=True)

    created_at_source: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    detail_fetched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    supplier: Mapped[Supplier | None] = relationship(back_populates="purchase_orders", lazy="selectin")
    items: Mapped[list[PurchaseOrderItem]] = relationship(
        back_populates="purchase_order", cascade="all, delete-orphan", lazy="selectin"
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    purchase_order_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    correlative: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    category_name: Mapped[str | None] = mapped_column(String(400), nullable=True)
    product_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    buyer_spec: Mapped[str | None] = mapped_column(Text, nullable=True)
    supplier_spec: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unit_price_net: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="items")


class ResaleQuote(Base):
    __tablename__ = "resale_quotes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int | None] = mapped_column(
        ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(120), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    distributor: Mapped[str | None] = mapped_column(String(150), nullable=True)
    reference_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    unit_cost_clp: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    includes_vat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    has_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    shipping_cost_clp: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    installation_cost_clp: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    warranty_cost_clp: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    target_margin_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("20.00"))
    supplier_payment_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    buyer_payment_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    confirmed_credit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
