from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SkillSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=80)
    proficiency_level: str = Field(default="avanzado", max_length=40)
    is_verified: bool = True
    is_active: bool = True
    notes: str | None = None


class ResourceSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    name: str = Field(min_length=1, max_length=150)
    resource_type: str = Field(min_length=1, max_length=60)
    is_available: bool = True
    notes: str | None = None


class TaxActivitySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    sii_code: str = Field(min_length=4, max_length=20)
    name: str = Field(min_length=2, max_length=200)
    tax_category: str = Field(default="segunda_categoria", max_length=40)
    vat_exempt: bool = True
    is_active: bool = True


class GeographicPreferenceSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    zone_priority: int = Field(ge=0, le=10)
    region_code: int | None = Field(default=None, ge=1, le=16)
    region_name: str = Field(min_length=1, max_length=120)
    commune: str | None = Field(default=None, max_length=120)
    modality: str = Field(default="presencial", max_length=40)
    is_active: bool = True


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    display_name: str
    profession: str
    years_experience: int
    region_code: int
    region_name: str
    commune: str
    employment_status: str
    available_capital_clp: Decimal
    merchandise_capital_clp: Decimal
    hourly_rate_target_clp: Decimal
    weekly_available_hours: int
    prefers_individual_execution: bool
    has_vehicle: bool
    person_type: str
    tax_regime: str
    can_issue_boleta_honorarios: bool
    can_issue_factura: bool
    has_first_category: bool
    has_emt_classification: bool
    is_mp_registered: bool
    is_mp_habil: bool
    mp_accreditation_valid_until: date | None
    mp_rubros: list[str]
    skills: list[SkillSchema]
    resources: list[ResourceSchema]
    tax_activities: list[TaxActivitySchema]
    geographic_preferences: list[GeographicPreferenceSchema]


class UserProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    profession: str = Field(min_length=1, max_length=150)
    years_experience: int = Field(ge=0, le=60)
    region_code: int = Field(ge=1, le=16)
    region_name: str = Field(min_length=1, max_length=120)
    commune: str = Field(min_length=1, max_length=120)
    employment_status: str = Field(min_length=1, max_length=80)
    available_capital_clp: Decimal = Field(ge=0)
    merchandise_capital_clp: Decimal = Field(ge=0)
    hourly_rate_target_clp: Decimal = Field(ge=0)
    weekly_available_hours: int = Field(ge=1, le=100)
    prefers_individual_execution: bool
    has_vehicle: bool
    person_type: str = Field(min_length=1, max_length=50)
    tax_regime: str = Field(min_length=1, max_length=50)
    can_issue_boleta_honorarios: bool
    can_issue_factura: bool
    has_first_category: bool
    has_emt_classification: bool
    is_mp_registered: bool
    is_mp_habil: bool
    mp_accreditation_valid_until: date | None = None
    mp_rubros: list[str] = Field(default_factory=list)
    skills: list[SkillSchema] = Field(default_factory=list)
    resources: list[ResourceSchema] = Field(default_factory=list)
    tax_activities: list[TaxActivitySchema] = Field(default_factory=list)
    geographic_preferences: list[GeographicPreferenceSchema] = Field(default_factory=list)


class OpportunityItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    correlative: int | None
    product_code: str | None
    category_code: str | None
    category_name: str | None
    name: str
    description: str | None
    unit_of_measure: str | None
    quantity: Decimal | None


class OpportunityDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_doc_id: str | None
    filename: str
    doc_type: str | None
    source_url: str | None
    is_manual_upload: bool


class OpportunityVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    change_summary: str
    previous_status: str | None
    new_status: str | None
    previous_closing_at: datetime | None
    new_closing_at: datetime | None
    detected_at: datetime


class OpportunitySummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    mechanism: str
    external_code: str
    process_type: str | None
    title: str
    description: str | None
    status_code: str
    status_label: str | None
    call_number: int | None
    call_label: str | None
    buyer_name: str | None
    buyer_rut: str | None
    region_code: int | None
    region_name: str | None
    commune: str | None
    published_at: datetime | None
    closing_at: datetime | None
    currency: str | None
    budget_type: str | None
    budget_amount: Decimal | None
    budget_amount_clp: Decimal | None
    budget_visible: bool | None
    offers_count: int | None
    related_oc_id: int | None
    related_oc_code: str | None
    official_url: str
    detail_fetched: bool
    last_synced_at: datetime


class OpportunityDetailOut(OpportunitySummaryOut):
    delivery_address: str | None
    delivery_days: int | None
    questions_start_at: datetime | None
    questions_end_at: datetime | None
    answers_at: datetime | None
    source_updated_at: datetime | None
    payment_terms_raw: str | None
    related_oc_internal_id: int | None
    items: list[OpportunityItemOut]
    documents: list[OpportunityDocumentOut]
    versions: list[OpportunityVersionOut]
    missing_fields: list[str] = Field(default_factory=list)


class PaginatedOpportunitiesOut(BaseModel):
    items: list[OpportunitySummaryOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class SyncRunRequest(BaseModel):
    source: str = Field(default="all", pattern="^(all|compra_agil|licitaciones)$")
    max_pages: int = Field(default=3, ge=1, le=20)
    enrich_limit: int = Field(default=10, ge=0, le=50)
    region: int | None = Field(default=None, ge=1, le=16)


class SyncRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    trigger: str
    status: str
    records_fetched: int
    records_created: int
    records_updated: int
    details_enriched: int
    api_requests_used: int
    error_message: str | None
    started_at: datetime
    finished_at: datetime | None


class SettingsUpdate(BaseModel):
    daily_request_budget: int = Field(ge=100, le=50000)
    manual_request_reserve: int = Field(ge=0, le=10000)
    sync_compra_agil_minutes: int = Field(ge=5, le=1440)
    sync_licitaciones_minutes: int = Field(ge=5, le=1440)
    honorarios_retention_rates: dict[str, str]
    score_weights: dict[str, int] | None = None


class ConnectionDiagnosticOut(BaseModel):
    api_key_name: str
    label: str
    status: str
    http_status: int | None
    latency_ms: int | None
    sample_count: int | None
    message: str


class TestConnectionOut(BaseModel):
    ticket_configured: bool
    results: list[ConnectionDiagnosticOut]
    quota_summary: dict[str, Any]
