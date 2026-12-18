from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.tracking import SUBMISSION_STAGES


def _validate_stage_value(value: str) -> str:
    if value not in SUBMISSION_STAGES:
        raise ValueError(f"Etapa inválida '{value}'. Etapas válidas: {', '.join(SUBMISSION_STAGES)}")
    return value


def parse_checklist_json(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
    except ValueError:
        pass
    return []


class SubmissionHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    submission_id: int
    from_stage: str | None = None
    to_stage: str
    comment: str | None = None
    changed_at: datetime


class SubmissionOpportunityMeta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_code: str
    mechanism: str
    title: str
    buyer_name: str | None = None
    status_code: str
    closing_at: datetime | None = None
    budget_amount_clp: Decimal | None = None
    official_url: str


class SubmissionCreate(BaseModel):
    opportunity_id: int | None = None
    title: str | None = Field(default=None, max_length=500)
    stage: str = Field(default="detectada", max_length=40)
    deadline_at: datetime | None = None
    published_budget_clp: Decimal | None = Field(default=None, ge=0)
    offered_amount_clp: Decimal | None = Field(default=None, ge=0)
    estimated_cost_clp: Decimal | None = Field(default=None, ge=0)
    actual_cost_clp: Decimal | None = Field(default=None, ge=0)
    estimated_hours: Decimal | None = Field(default=None, ge=0)
    actual_hours: Decimal | None = Field(default=None, ge=0)
    income_received_clp: Decimal | None = Field(default=None, ge=0)
    payment_status: str = Field(
        default="pendiente",
        pattern="^(pendiente|parcial|pagada|no_aplica)$",
    )
    expected_payment_at: datetime | None = None
    loss_reason: str | None = Field(default=None, max_length=400)
    notes: str | None = None
    checklist: list[dict[str, Any]] = Field(default_factory=list)
    comment: str | None = Field(default=None, max_length=400)

    @field_validator("stage")
    @classmethod
    def check_stage(cls, v: str) -> str:
        return _validate_stage_value(v)


class SubmissionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    stage: str | None = Field(default=None, max_length=40)
    deadline_at: datetime | None = None
    published_budget_clp: Decimal | None = Field(default=None, ge=0)
    offered_amount_clp: Decimal | None = Field(default=None, ge=0)
    estimated_cost_clp: Decimal | None = Field(default=None, ge=0)
    actual_cost_clp: Decimal | None = Field(default=None, ge=0)
    estimated_hours: Decimal | None = Field(default=None, ge=0)
    actual_hours: Decimal | None = Field(default=None, ge=0)
    income_received_clp: Decimal | None = Field(default=None, ge=0)
    payment_status: str | None = Field(
        default=None,
        pattern="^(pendiente|parcial|pagada|no_aplica)$",
    )
    expected_payment_at: datetime | None = None
    loss_reason: str | None = Field(default=None, max_length=400)
    notes: str | None = None
    checklist: list[dict[str, Any]] | None = None
    comment: str | None = Field(default=None, max_length=400)

    @field_validator("stage")
    @classmethod
    def check_stage(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_stage_value(v)


class SubmissionStageChange(BaseModel):
    stage: str = Field(min_length=1, max_length=40)
    comment: str | None = Field(default=None, max_length=400)
    loss_reason: str | None = Field(default=None, max_length=400)

    @field_validator("stage")
    @classmethod
    def check_stage(cls, v: str) -> str:
        return _validate_stage_value(v)


class SubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int | None = None
    title: str
    stage: str
    deadline_at: datetime | None = None
    published_budget_clp: Decimal | None = None
    offered_amount_clp: Decimal | None = None
    estimated_cost_clp: Decimal | None = None
    actual_cost_clp: Decimal | None = None
    estimated_hours: Decimal | None = None
    actual_hours: Decimal | None = None
    income_received_clp: Decimal | None = None
    payment_status: str
    expected_payment_at: datetime | None = None
    loss_reason: str | None = None
    notes: str | None = None
    checklist: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    history: list[SubmissionHistoryOut] = Field(default_factory=list)
    opportunity: SubmissionOpportunityMeta | None = None


class TaskCreate(BaseModel):
    opportunity_id: int | None = None
    submission_id: int | None = None
    title: str = Field(min_length=1, max_length=255)
    due_at: datetime | None = None
    is_completed: bool = False
    priority: str = Field(default="media", pattern="^(baja|media|alta)$")
    notes: str | None = None


class TaskUpdate(BaseModel):
    opportunity_id: int | None = None
    submission_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    due_at: datetime | None = None
    is_completed: bool | None = None
    priority: str | None = Field(default=None, pattern="^(baja|media|alta)$")
    notes: str | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int | None = None
    submission_id: int | None = None
    title: str
    due_at: datetime | None = None
    is_completed: bool
    priority: str
    notes: str | None = None
    created_at: datetime


class CalendarEventOut(BaseModel):
    id: str
    event_type: str
    title: str
    start_at: datetime
    end_at: datetime | None = None
    all_day: bool = False
    opportunity_id: int | None = None
    submission_id: int | None = None
    task_id: int | None = None
    severity: str = "info"
    description: str | None = None
    action_path: str | None = None


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    dedup_key: str
    severity: str
    title: str
    message: str
    opportunity_id: int | None = None
    action_path: str | None = None
    is_read: bool
    created_at: datetime
    read_at: datetime | None = None


class NotificationPreferencesOut(BaseModel):
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "07:00"
    enabled_events: list[str] = Field(default_factory=list)


class NotificationPreferencesUpdate(BaseModel):
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = Field(
        default="22:00",
        pattern="^([01]\\d|2[0-3]):[0-5]\\d$",
    )
    quiet_hours_end: str = Field(
        default="07:00",
        pattern="^([01]\\d|2[0-3]):[0-5]\\d$",
    )
    enabled_events: list[str] | None = None


class SchedulerJobOut(BaseModel):
    id: str
    name: str
    next_run_time: str | None = None
    interval_minutes: int


class SchedulerStatusOut(BaseModel):
    running: bool
    paused: bool
    timezone: str
    jobs: list[SchedulerJobOut] = Field(default_factory=list)
