from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.documents_ai import PROPOSAL_DRAFT_TYPES


def parse_incomplete_fields_json(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
    except ValueError:
        pass
    return []


class ProposalGenerateRequest(BaseModel):
    opportunity_id: int | None = None
    submission_id: int | None = None
    draft_type: str = Field(min_length=1, max_length=50)
    title: str | None = Field(default=None, max_length=300)
    use_ai: bool = False

    @field_validator("draft_type")
    @classmethod
    def validate_draft_type(cls, value: str) -> str:
        clean = value.strip()
        if clean not in PROPOSAL_DRAFT_TYPES:
            raise ValueError(
                f"Tipo de borrador inválido '{clean}'. Valores permitidos: {', '.join(PROPOSAL_DRAFT_TYPES)}"
            )
        return clean


class ProposalDraftUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content_markdown: str | None = Field(default=None, min_length=1)


class ProposalDraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int | None = None
    submission_id: int | None = None
    draft_type: str
    title: str
    content_markdown: str
    incomplete_fields: list[str] = Field(default_factory=list)
    generation_mode: str
    model_name: str | None = None
    created_at: datetime
    updated_at: datetime


class ProposalDeleteOut(BaseModel):
    status: Literal["deleted"] = "deleted"
    id: int


class BackupOut(BaseModel):
    filename: str
    size_bytes: int
    sha256_short: str
    created_at: datetime


class BackupRestoreOut(BaseModel):
    status: Literal["restored"] = "restored"
    restored_filename: str
    pre_restore_backup: str | None = None
    integrity_check: str
    size_bytes: int
    sha256_short: str
    restored_at: datetime


class BackupDeleteOut(BaseModel):
    status: Literal["deleted"] = "deleted"
    filename: str
