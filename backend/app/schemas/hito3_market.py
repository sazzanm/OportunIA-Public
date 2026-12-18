from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SyncOCRequest(BaseModel):
    fecha_ddmmaaaa: str | None = Field(default=None, pattern=r"^\d{8}$")
    enrich_limit: int = Field(default=5, ge=0, le=50)


class SyncOCOut(BaseModel):
    fecha: str
    fetched: int
    created: int
    updated: int
    enriched: int


class PurchaseOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    oc_code: str
    tender_code: str | None = None
    title: str
    status_code: str
    status_label: str | None = None
    lifecycle: str
    buyer_id: int | None = None
    buyer_name: str | None = None
    supplier_id: int | None = None
    supplier_name: str | None = None
    region_code: int | None = None
    region_name: str | None = None
    currency: str | None = None
    total_amount: Decimal | None = None
    total_amount_clp: Decimal | None = None
    payment_terms: str | None = None
    created_at_source: datetime | None = None
    items_count: int = 0


class MonthlyTrendOut(BaseModel):
    month: str
    order_count: int
    total_clp: Decimal
    average_clp: Decimal | None = None
    median_clp: Decimal | None = None


class TopBuyerStatOut(BaseModel):
    buyer_id: int | None = None
    buyer_name: str
    buyer_rut: str | None = None
    order_count: int
    total_clp: Decimal
    average_clp: Decimal | None = None


class TopSupplierStatOut(BaseModel):
    supplier_id: int | None = None
    supplier_name: str
    supplier_rut: str | None = None
    order_count: int
    total_clp: Decimal
    average_clp: Decimal | None = None


class MarketIntelligenceOut(BaseModel):
    query: str | None = None
    include_cancelled: bool = False
    total_matched: int
    accepted_count: int
    pending_count: int
    cancelled_count: int
    unknown_count: int
    sample_size: int
    average_clp: Decimal | None = None
    median_clp: Decimal | None = None
    min_clp: Decimal | None = None
    max_clp: Decimal | None = None
    p25_clp: Decimal | None = None
    p75_clp: Decimal | None = None
    insufficient_sample: bool
    sample_warning: str | None = None
    monthly_trend: list[MonthlyTrendOut] = Field(default_factory=list)
    top_buyers: list[TopBuyerStatOut] = Field(default_factory=list)
    top_suppliers: list[TopSupplierStatOut] = Field(default_factory=list)
    orders: list[PurchaseOrderSummaryOut] = Field(default_factory=list)


class BuyerSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organism_code: str | None = None
    rut: str | None = None
    name: str
    unit_code: str | None = None
    unit_name: str | None = None
    region_code: int | None = None
    region_name: str | None = None
    commune: str | None = None
    address: str | None = None
    is_watched: bool
    opportunities_count: int = 0
    purchase_orders_count: int = 0
    accepted_orders_count: int = 0
    cancelled_orders_count: int = 0
    total_amount_clp: Decimal = Decimal("0.00")
    average_amount_clp: Decimal | None = None


class BuyerRecentOpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_code: str
    mechanism: str
    title: str
    status_code: str
    status_label: str | None = None
    budget_amount_clp: Decimal | None = None
    published_at: datetime | None = None
    closing_at: datetime | None = None


class BuyerDetailOut(BuyerSummaryOut):
    recent_opportunities: list[BuyerRecentOpportunityOut] = Field(default_factory=list)
    recent_orders: list[PurchaseOrderSummaryOut] = Field(default_factory=list)
    top_suppliers: list[TopSupplierStatOut] = Field(default_factory=list)


class BuyerWatchRequest(BaseModel):
    is_watched: bool | None = None


class BuyerWatchOut(BaseModel):
    id: int
    name: str
    is_watched: bool


class SupplierSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str | None = None
    rut: str | None = None
    name: str
    activity: str | None = None
    region_name: str | None = None
    commune: str | None = None
    purchase_orders_count: int = 0
    accepted_orders_count: int = 0
    cancelled_orders_count: int = 0
    total_amount_clp: Decimal = Decimal("0.00")
    average_amount_clp: Decimal | None = None
    distinct_buyers_count: int = 0


class SupplierDetailOut(SupplierSummaryOut):
    recent_orders: list[PurchaseOrderSummaryOut] = Field(default_factory=list)
    top_buyers: list[TopBuyerStatOut] = Field(default_factory=list)


class ResaleQuoteCreate(BaseModel):
    opportunity_id: int | None = None
    product_name: str = Field(min_length=1, max_length=255)
    brand: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    sku: str | None = Field(default=None, max_length=120)
    quantity: int = Field(default=1, ge=1, le=1000000)
    distributor: str | None = Field(default=None, max_length=150)
    reference_url: str | None = Field(default=None, max_length=500)
    unit_cost_clp: Decimal = Field(ge=0)
    includes_vat: bool = True
    has_stock: bool = True
    shipping_cost_clp: Decimal = Field(default=Decimal("0.00"), ge=0)
    installation_cost_clp: Decimal = Field(default=Decimal("0.00"), ge=0)
    warranty_cost_clp: Decimal = Field(default=Decimal("0.00"), ge=0)
    target_margin_pct: Decimal = Field(default=Decimal("20.00"), ge=0, le=500)
    supplier_payment_days: int = Field(default=0, ge=0, le=365)
    buyer_payment_days: int = Field(default=30, ge=0, le=365)
    confirmed_credit: bool = False
    notes: str | None = Field(default=None, max_length=5000)


class ResaleMetricsOut(BaseModel):
    merchandise_net_clp: Decimal
    vat_amount_clp: Decimal
    merchandise_cost_clp: Decimal
    extra_costs_clp: Decimal
    total_cost_clp: Decimal
    minimum_sale_price_clp: Decimal
    suggested_offer_clp: Decimal
    estimated_profit_clp: Decimal
    max_working_capital_clp: Decimal
    financing_days: int
    risk_label: str


class ResaleQuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int | None = None
    product_name: str
    brand: str | None = None
    model: str | None = None
    sku: str | None = None
    quantity: int
    distributor: str | None = None
    reference_url: str | None = None
    unit_cost_clp: Decimal
    includes_vat: bool
    has_stock: bool
    shipping_cost_clp: Decimal
    installation_cost_clp: Decimal
    warranty_cost_clp: Decimal
    target_margin_pct: Decimal
    supplier_payment_days: int
    buyer_payment_days: int
    confirmed_credit: bool
    notes: str | None = None
    created_at: datetime
    metrics: ResaleMetricsOut
