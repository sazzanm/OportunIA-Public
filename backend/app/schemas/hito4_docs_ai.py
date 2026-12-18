from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentFindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    opportunity_id: int | None = None
    finding_type: str
    severity: str
    page_number: int
    snippet: str
    matched_rule: str
    created_at: datetime


class DocumentChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    opportunity_id: int | None = None
    page_number: int
    chunk_index: int
    content: str
    char_count: int
    created_at: datetime


class DocumentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int | None = None
    external_doc_id: str | None = None
    filename: str
    doc_type: str | None = None
    source_url: str | None = None
    is_manual_upload: bool
    mime_type: str | None = None
    file_size_bytes: int | None = None
    sha256_hash: str | None = None
    extraction_status: str
    page_count: int | None = None
    has_prompt_injection_flag: bool
    extraction_error: str | None = None
    processed_at: datetime | None = None
    created_at: datetime
    findings_count: int = 0
    blocker_findings_count: int = 0


class DocumentDetailOut(DocumentSummaryOut):
    local_path: str | None = None
    findings: list[DocumentFindingOut] = Field(default_factory=list)
    chunks: list[DocumentChunkOut] = Field(default_factory=list)


class OfficialDownloadRequest(BaseModel):
    url: str | None = Field(default=None, max_length=1000)


class DocumentDeleteOut(BaseModel):
    status: str = "deleted"
    id: int


class GpuInfoOut(BaseModel):
    available: bool = False
    name: str | None = None
    memory_total_mb: int | None = None
    memory_free_mb: int | None = None
    error: str | None = None


class RecommendedModelOut(BaseModel):
    name: str
    vram_gb: float
    description: str
    pull_command: str
    installed: bool = False


class AiStatusOut(BaseModel):
    ai_enabled: bool
    ollama_base_url: str
    ollama_model: str
    ollama_reachable: bool
    ollama_error: str | None = None
    installed_models: list[str] = Field(default_factory=list)
    recommended_models: list[RecommendedModelOut] = Field(default_factory=list)
    gpu: GpuInfoOut
    tesseract_available: bool
    tesseract_path: str | None = None


class AiConfigUpdate(BaseModel):
    ai_enabled: bool
    ollama_base_url: str = Field(min_length=1, max_length=300)
    ollama_model: str = Field(default="", max_length=120)


class StructuredOpportunityAnalysis(BaseModel):
    que_solicitan: str = ""
    que_entregar: list[str] = Field(default_factory=list)
    requisitos_obligatorios: list[str] = Field(default_factory=list)
    cuanto_invertir: str = ""
    cuanto_ganar: str = ""
    tiempo_estimado: str = ""
    informacion_faltante: list[str] = Field(default_factory=list)
    por_que_interesa: str = ""
    que_impide_participar: list[str] = Field(default_factory=list)
    riesgos_detectados: list[str] = Field(default_factory=list)
    resumen_ejecutivo: str = ""


class AiAnalyzeRequest(BaseModel):
    document_id: int | None = None
    use_ollama: bool = False


class AiAnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    opportunity_id: int
    document_id: int | None = None
    analysis_mode: str
    model_name: str | None = None
    prompt_version: str
    confidence: float
    injection_detected: bool
    injection_flags: list[dict[str, Any]] = Field(default_factory=list)
    structured_result: StructuredOpportunityAnalysis
    evidences: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
