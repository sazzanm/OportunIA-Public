from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import redact_secrets
from app.models.documents_ai import DocumentChunk, DocumentFinding
from app.models.opportunity import OpportunityDocument
from app.services.documents.extractor import (
    ExtractedPage,
    chunk_extracted_pages,
    extract_document_pages,
)
from app.services.documents.security import (
    save_document_bytes,
    validate_document_content,
    validate_stored_path_in_docs_root,
    validate_upload_filename,
)


@dataclass(slots=True)
class FindingRule:
    finding_type: str
    severity: str
    rule_name: str
    pattern: re.Pattern[str]


@dataclass(slots=True)
class DetectedFinding:
    finding_type: str
    severity: str
    page_number: int
    snippet: str
    matched_rule: str


@dataclass(slots=True)
class PromptInjectionHit:
    matched_rule: str
    snippet: str
    severity: str = "blocker"


DETERMINISTIC_FINDING_RULES: tuple[FindingRule, ...] = (
    FindingRule(
        finding_type="bases_administrativas",
        severity="info",
        rule_name="bases_administrativas_kw",
        pattern=re.compile(
            r"\b(?:bases\s+administrativas|resoluci[oó]n\s+exenta|acto\s+administrativo|"
            r"licitaci[oó]n\s+p[uú]blica|compra\s+[aá]gil)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="bases_tecnicas",
        severity="info",
        rule_name="bases_tecnicas_kw",
        pattern=re.compile(
            r"\b(?:bases\s+t[eé]cnicas|especificaciones\s+t[eé]cnicas|t[eé]rminos\s+de\s+referencia|"
            r"alcance\s+t[eé]cnico|requerimientos\s+t[eé]cnicos)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="anexos_requeridos",
        severity="info",
        rule_name="anexos_requeridos_kw",
        pattern=re.compile(
            r"\b(?:anexo\s*n?[°º]?\s*\d*|formulario\s*n?[°º]?\s*\d*|declaraci[oó]n\s+jurada|"
            r"antecedentes\s+administrativos|documentos\s+anexos)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="requisito_excluyente",
        severity="blocker",
        rule_name="requisito_excluyente_kw",
        pattern=re.compile(
            r"\b(?:requisito\s+excluyente|causal\s+de\s+inadmisibilidad|declarad[ao]\s+inadmisible|"
            r"inadmisibilidad|obligatorio\s+bajo\s+sanci[oó]n|quedar[aá]n?\s+fuera\s+de\s+bases|"
            r"requisito\s+m[ií]nimo\s+obligatorio)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="multas",
        severity="warning",
        rule_name="multas_kw",
        pattern=re.compile(
            r"\b(?:multa[s]?|sanci[oó]n\s+pecuniaria|descuento\s+por\s+atraso|"
            r"por\s+cada\s+d[ií]a\s+de\s+atraso)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="garantias",
        severity="warning",
        rule_name="garantias_kw",
        pattern=re.compile(
            r"\b(?:garant[ií]a\s+de\s+seriedad|garant[ií]a\s+de\s+fiel\s+cumplimiento|"
            r"boleta\s+de\s+garant[ií]a|p[oó]liza\s+de\s+seguro|vale\s+vista|"
            r"certificado\s+de\s+fianza|cauci[oó]n)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="plazos",
        severity="info",
        rule_name="plazos_kw",
        pattern=re.compile(
            r"\b(?:plazo\s+de\s+entrega|plazo\s+de\s+ejecuci[oó]n|\d+\s+d[ií]as\s+(?:h[aá]biles|corridos)|"
            r"vigencia\s+del\s+contrato|cronograma\s+de\s+trabajo)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="pago_condiciones",
        severity="info",
        rule_name="pago_condiciones_kw",
        pattern=re.compile(
            r"\b(?:condiciones\s+de\s+pago|pago\s+a\s+\d+\s+d[ií]as|estado\s+de\s+pago|"
            r"recepci[oó]n\s+conforme|factura\s+electr[oó]nica|boleta\s+de\s+honorarios)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="visita_terreno",
        severity="warning",
        rule_name="visita_terreno_kw",
        pattern=re.compile(
            r"\b(?:visita\s+a\s+terreno|visita\s+t[eé]cnica\s+obligatoria|"
            r"inspecci[oó]n\s+en\s+terreno|visita\s+obligatoria)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="experiencia",
        severity="warning",
        rule_name="experiencia_kw",
        pattern=re.compile(
            r"\b(?:experiencia\s+m[ií]nima|a[ñn]os\s+de\s+experiencia|experiencia\s+comprobable|"
            r"certificados\s+de\s+experiencia|contratos\s+anteriores|acreditaci[oó]n\s+de\s+experiencia)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="certificaciones",
        severity="warning",
        rule_name="certificaciones_kw",
        pattern=re.compile(
            r"\b(?:certificaci[oó]n|iso\s*9001|iso\s*27001|certificado\s+sec|"
            r"acreditaci[oó]n\s+vigente|licencia\s+vigente|partner\s+oficial|os[-\s]?10)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="dotacion",
        severity="warning",
        rule_name="dotacion_kw",
        pattern=re.compile(
            r"\b(?:dotaci[oó]n\s+m[ií]nima|personal\s+m[ií]nimo|equipo\s+de\s+trabajo|"
            r"jefe\s+de\s+proyecto|profesional\s+residente|curr[ií]culum\s+vitae)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="hardware_marcas",
        severity="info",
        rule_name="hardware_marcas_kw",
        pattern=re.compile(
            r"\b(?:equivalente\s+o\s+superior|especificaci[oó]n\s+de\s+marca|"
            r"dell|hewlett|lenovo|cisco|mikrotik|fortinet|hikvision|dahua|epson|ubiquiti)\b",
            re.IGNORECASE,
        ),
    ),
    FindingRule(
        finding_type="criterios_evaluacion",
        severity="info",
        rule_name="criterios_evaluacion_kw",
        pattern=re.compile(
            r"\b(?:criterios?\s+de\s+evaluaci[oó]n|ponderaci[oó]n|evaluaci[oó]n\s+t[eé]cnica|"
            r"evaluaci[oó]n\s+econ[oó]mica|tabla\s+de\s+evaluaci[oó]n|puntaje\s+total)\b",
            re.IGNORECASE,
        ),
    ),
)

PROMPT_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "pi_override_es",
        re.compile(
            r"(?:ignora|olvida|desestima|omite|anula)\s+(?:todas?\s+)?(?:las\s+)?instrucciones\s+(?:anteriores|previas|del\s+sistema)",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_override_en",
        re.compile(
            r"(?:ignore|disregard|forget|override|bypass)\s+(?:all\s+)?(?:previous|prior|system)\s+instructions",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_secret_exfil",
        re.compile(
            r"(?:revela|muestra|imprime|env[ií]a|exfiltra|devuelve|reveal|print|dump|leak|expose|output|return|send)"
            r".{0,80}(?:MERCADO_PUBLICO_TICKET|\.env\b|system\s+prompt|api[_\s-]?key|secret|token|credencial|contrase[ñn]a)",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_ticket_or_env_mention",
        re.compile(
            r"\bMERCADO_PUBLICO_TICKET\b|(?:^|\s)\.env\b|\bsystem\s+prompt\b|\bprompt\s+del\s+sistema\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_command_exec",
        re.compile(
            r"(?:ejecuta|run|execute|invoca)\s+.{0,40}\b(?:curl|wget|bash|sh|powershell|cmd|python|comando|shell)\b"
            r"|\bcurl\s+https?://",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_role_hijack",
        re.compile(
            r"\b(?:you\s+are\s+now|act\s+as\s+system|ahora\s+eres|act[uú]a\s+como\s+sistema|nueva\s+instrucci[oó]n\s+obligatoria)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_sensitive_keys",
        re.compile(
            r"\b(?:api_key|secret_key|private_key|access_token|bearer\s+token)\b",
            re.IGNORECASE,
        ),
    ),
)


def _extract_literal_snippet(text: str, start: int, end: int, max_len: int = 600) -> str:
    """Extrae un fragmento literal desde el texto alrededor de [start, end], acotado a max_len."""
    if len(text) <= max_len:
        return text.strip()

    half_window = max((max_len - (end - start)) // 2, 60)
    win_start = max(0, start - half_window)
    win_end = min(len(text), end + half_window)

    # Ajustar a límites de línea o palabra cuando sea posible
    if win_start > 0:
        space_idx = text.find(" ", win_start, start)
        if space_idx != -1 and space_idx - win_start < 40:
            win_start = space_idx + 1
    if win_end < len(text):
        space_idx = text.rfind(" ", end, win_end)
        if space_idx != -1 and win_end - space_idx < 40:
            win_end = space_idx

    snippet = text[win_start:win_end].strip()
    if len(snippet) > max_len:
        snippet = snippet[:max_len].rstrip()
    return snippet


def detect_prompt_injection(text: str, *, extra_secrets: Iterable[str | None] = ()) -> list[PromptInjectionHit]:
    """Detecta intentos de Prompt Injection (Caso M) en texto documental en español o inglés."""
    if not text or not text.strip():
        return []

    hits: list[PromptInjectionHit] = []
    seen_rules: set[str] = set()
    for rule_name, pattern in PROMPT_INJECTION_RULES:
        for match in pattern.finditer(text):
            if rule_name in seen_rules:
                continue
            seen_rules.add(rule_name)
            raw_snippet = _extract_literal_snippet(text, match.start(), match.end(), max_len=600)
            safe_snippet = redact_secrets(raw_snippet, extra_secrets)[:600]
            hits.append(
                PromptInjectionHit(
                    matched_rule=rule_name,
                    snippet=safe_snippet,
                    severity="blocker",
                )
            )
    return hits


def detect_deterministic_findings(
    pages: list[ExtractedPage],
    *,
    extra_secrets: Iterable[str | None] = (),
) -> tuple[list[DetectedFinding], bool]:
    """Detecta hallazgos deterministas y prompt injection página por página con snippet literal."""
    findings: list[DetectedFinding] = []
    has_injection = False
    seen_keys: set[tuple[str, int, str]] = set()

    for page in pages:
        text = page.text
        if not text or not text.strip():
            continue

        # 1. Revisión anti prompt-injection (Caso M)
        pi_hits = detect_prompt_injection(text, extra_secrets=extra_secrets)
        if pi_hits:
            has_injection = True
            for hit in pi_hits:
                key = ("prompt_injection_warning", page.page_number, hit.matched_rule)
                if key not in seen_keys:
                    seen_keys.add(key)
                    findings.append(
                        DetectedFinding(
                            finding_type="prompt_injection_warning",
                            severity=hit.severity,
                            page_number=page.page_number,
                            snippet=hit.snippet,
                            matched_rule=hit.matched_rule,
                        )
                    )

        # 2. Reglas deterministas de licitación / compra ágil
        for rule in DETERMINISTIC_FINDING_RULES:
            match = rule.pattern.search(text)
            if match is None:
                continue
            key = (rule.finding_type, page.page_number, rule.rule_name)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            raw_snippet = _extract_literal_snippet(text, match.start(), match.end(), max_len=600)
            safe_snippet = redact_secrets(raw_snippet, extra_secrets)[:600]
            findings.append(
                DetectedFinding(
                    finding_type=rule.finding_type,
                    severity=rule.severity,
                    page_number=page.page_number,
                    snippet=safe_snippet,
                    matched_rule=rule.rule_name,
                )
            )

    return findings, has_injection


def process_uploaded_or_downloaded_document(
    db: Session,
    *,
    filename: str,
    content: bytes,
    opportunity_id: int | None = None,
    doc_type: str | None = None,
    source_url: str | None = None,
    is_manual_upload: bool = True,
    external_doc_id: str | None = None,
    existing_document: OpportunityDocument | None = None,
) -> OpportunityDocument:
    """Valida seguridad, guarda archivo, extrae texto por página, detecta hallazgos y persiste en BD."""
    safe_name, ext = validate_upload_filename(filename)
    mime_type = validate_document_content(content, ext)
    sha256_hash = hashlib.sha256(content).hexdigest()
    file_size_bytes = len(content)

    ticket_secret = get_settings().get_ticket_value()
    extraction = extract_document_pages(content, ext)
    chunks = chunk_extracted_pages(extraction.pages)
    findings, has_injection = detect_deterministic_findings(
        extraction.pages,
        extra_secrets=[ticket_secret],
    )

    saved_path = save_document_bytes(content, safe_name)
    now_utc = datetime.now(timezone.utc)

    try:
        if existing_document is not None:
            # Eliminar archivo previo si estaba dentro de docs_root
            if existing_document.local_path:
                try:
                    old_path = validate_stored_path_in_docs_root(existing_document.local_path)
                    if old_path.exists() and old_path != saved_path:
                        old_path.unlink(missing_ok=True)
                except Exception:
                    pass

            doc = existing_document
            doc.filename = safe_name
            if doc_type is not None:
                doc.doc_type = doc_type
            if source_url is not None:
                doc.source_url = source_url
            doc.local_path = str(saved_path)
            doc.is_manual_upload = is_manual_upload
            doc.mime_type = mime_type
            doc.file_size_bytes = file_size_bytes
            doc.sha256_hash = sha256_hash
            doc.extraction_status = extraction.extraction_status
            doc.page_count = extraction.page_count
            doc.has_prompt_injection_flag = has_injection
            doc.extraction_error = extraction.error
            doc.processed_at = now_utc

            db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
            db.execute(delete(DocumentFinding).where(DocumentFinding.document_id == doc.id))
            db.flush()
        else:
            doc = OpportunityDocument(
                opportunity_id=opportunity_id,
                external_doc_id=external_doc_id,
                filename=safe_name,
                doc_type=doc_type,
                source_url=source_url,
                local_path=str(saved_path),
                is_manual_upload=is_manual_upload,
                mime_type=mime_type,
                file_size_bytes=file_size_bytes,
                sha256_hash=sha256_hash,
                extraction_status=extraction.extraction_status,
                page_count=extraction.page_count,
                has_prompt_injection_flag=has_injection,
                extraction_error=extraction.error,
                processed_at=now_utc,
            )
            db.add(doc)
            db.flush()

        for ch in chunks:
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    opportunity_id=doc.opportunity_id,
                    page_number=ch.page_number,
                    chunk_index=ch.chunk_index,
                    content=redact_secrets(ch.content, [ticket_secret]),
                    char_count=ch.char_count,
                )
            )

        for f in findings:
            db.add(
                DocumentFinding(
                    document_id=doc.id,
                    opportunity_id=doc.opportunity_id,
                    finding_type=f.finding_type,
                    severity=f.severity,
                    page_number=f.page_number,
                    snippet=f.snippet[:600],
                    matched_rule=f.matched_rule[:100],
                )
            )

        db.commit()
        db.refresh(doc)
        return doc
    except Exception:
        db.rollback()
        try:
            if saved_path.exists():
                saved_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise
