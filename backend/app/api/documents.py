from __future__ import annotations

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.documents_ai import DocumentChunk, DocumentFinding
from app.models.opportunity import Opportunity, OpportunityDocument
from app.schemas.hito4_docs_ai import (
    DocumentChunkOut,
    DocumentDeleteOut,
    DocumentDetailOut,
    DocumentFindingOut,
    DocumentSummaryOut,
    OfficialDownloadRequest,
)
from app.services.documents.analyzer import process_uploaded_or_downloaded_document
from app.services.documents.security import (
    MAX_DOCUMENT_BYTES,
    DocumentSecurityError,
    download_official_document_bytes,
    sanitize_filename,
    validate_stored_path_in_docs_root,
)

router = APIRouter(prefix="/documents", tags=["documents"])


def _count_findings_map(db: Session, doc_ids: list[int]) -> dict[int, tuple[int, int]]:
    if not doc_ids:
        return {}
    rows = db.execute(
        select(
            DocumentFinding.document_id,
            DocumentFinding.severity,
            func.count(DocumentFinding.id),
        )
        .where(DocumentFinding.document_id.in_(doc_ids))
        .group_by(DocumentFinding.document_id, DocumentFinding.severity)
    ).all()
    counts: dict[int, tuple[int, int]] = {}
    for doc_id, severity, cnt in rows:
        did = int(doc_id)
        total, blockers = counts.get(did, (0, 0))
        total += int(cnt)
        if severity == "blocker":
            blockers += int(cnt)
        counts[did] = (total, blockers)
    return counts


def _serialize_summary(
    doc: OpportunityDocument,
    findings_count: int,
    blocker_findings_count: int = 0,
) -> DocumentSummaryOut:
    return DocumentSummaryOut(
        id=doc.id,
        opportunity_id=doc.opportunity_id,
        external_doc_id=doc.external_doc_id,
        filename=doc.filename,
        doc_type=doc.doc_type,
        source_url=doc.source_url,
        is_manual_upload=doc.is_manual_upload,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        sha256_hash=doc.sha256_hash,
        extraction_status=doc.extraction_status,
        page_count=doc.page_count,
        has_prompt_injection_flag=doc.has_prompt_injection_flag,
        extraction_error=doc.extraction_error,
        processed_at=doc.processed_at,
        created_at=doc.created_at,
        findings_count=findings_count,
        blocker_findings_count=blocker_findings_count,
    )


def _serialize_detail(db: Session, doc: OpportunityDocument) -> DocumentDetailOut:
    findings = list(
        db.scalars(
            select(DocumentFinding)
            .where(DocumentFinding.document_id == doc.id)
            .order_by(DocumentFinding.page_number.asc(), DocumentFinding.id.asc())
        ).all()
    )
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc.id)
            .order_by(DocumentChunk.page_number.asc(), DocumentChunk.chunk_index.asc())
        ).all()
    )
    return DocumentDetailOut(
        id=doc.id,
        opportunity_id=doc.opportunity_id,
        external_doc_id=doc.external_doc_id,
        filename=doc.filename,
        doc_type=doc.doc_type,
        source_url=doc.source_url,
        is_manual_upload=doc.is_manual_upload,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        sha256_hash=doc.sha256_hash,
        extraction_status=doc.extraction_status,
        page_count=doc.page_count,
        has_prompt_injection_flag=doc.has_prompt_injection_flag,
        extraction_error=doc.extraction_error,
        processed_at=doc.processed_at,
        created_at=doc.created_at,
        findings_count=len(findings),
        blocker_findings_count=sum(1 for f in findings if f.severity == "blocker"),
        local_path=doc.local_path,
        findings=[DocumentFindingOut.model_validate(f) for f in findings],
        chunks=[DocumentChunkOut.model_validate(c) for c in chunks],
    )


@router.get("", response_model=list[DocumentSummaryOut])
def list_documents(
    opportunity_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[DocumentSummaryOut]:
    stmt = select(OpportunityDocument).order_by(desc(OpportunityDocument.created_at), desc(OpportunityDocument.id))

    if opportunity_id is not None:
        stmt = stmt.where(OpportunityDocument.opportunity_id == opportunity_id)

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        chunk_doc_ids = select(DocumentChunk.document_id).where(DocumentChunk.content.ilike(pattern))
        stmt = stmt.where(
            or_(
                OpportunityDocument.filename.ilike(pattern),
                OpportunityDocument.doc_type.ilike(pattern),
                OpportunityDocument.id.in_(chunk_doc_ids),
            )
        )

    docs = list(db.scalars(stmt).all())
    counts = _count_findings_map(db, [d.id for d in docs])
    return [_serialize_summary(d, *counts.get(d.id, (0, 0))) for d in docs]


@router.post("/upload", response_model=DocumentDetailOut)
async def upload_document(
    file: UploadFile = File(...),
    opportunity_id: int | None = Form(default=None),
    doc_type: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    if opportunity_id is not None:
        opp = db.get(Opportunity, opportunity_id)
        if opp is None:
            raise HTTPException(status_code=404, detail="Oportunidad asociada no encontrada.")

    content = await file.read(MAX_DOCUMENT_BYTES + 1)
    try:
        doc = process_uploaded_or_downloaded_document(
            db,
            filename=file.filename or "",
            content=content,
            opportunity_id=opportunity_id,
            doc_type=doc_type,
            is_manual_upload=True,
        )
    except DocumentSecurityError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return _serialize_detail(db, doc)


@router.post("/{document_id}/download-official", response_model=DocumentDetailOut)
def download_official_document(
    document_id: int,
    payload: OfficialDownloadRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    doc = db.get(OpportunityDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")

    target_url = (payload.url.strip() if payload and payload.url else None) or doc.source_url
    if not target_url:
        raise HTTPException(status_code=400, detail="El documento no tiene una URL oficial configurada.")

    try:
        data, suggested_filename, final_url = download_official_document_bytes(target_url)
        effective_filename = doc.filename or suggested_filename
        updated = process_uploaded_or_downloaded_document(
            db,
            filename=effective_filename,
            content=data,
            opportunity_id=doc.opportunity_id,
            doc_type=doc.doc_type,
            source_url=final_url,
            is_manual_upload=False,
            external_doc_id=doc.external_doc_id,
            existing_document=doc,
        )
    except DocumentSecurityError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return _serialize_detail(db, updated)


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document_detail(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    doc = db.get(OpportunityDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")
    return _serialize_detail(db, doc)


@router.get("/{document_id}/file")
def get_document_file(
    document_id: int,
    db: Session = Depends(get_db),
) -> FileResponse:
    doc = db.get(OpportunityDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")
    if not doc.local_path:
        raise HTTPException(status_code=404, detail="El documento aún no tiene archivo local descargado.")

    try:
        safe_path = validate_stored_path_in_docs_root(doc.local_path)
    except DocumentSecurityError as exc:
        raise HTTPException(status_code=403, detail=exc.message) from exc

    if not safe_path.exists() or not safe_path.is_file():
        raise HTTPException(status_code=404, detail="Archivo físico no encontrado en almacenamiento.")

    safe_header_name = sanitize_filename(doc.filename)
    return FileResponse(
        path=safe_path,
        media_type=doc.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{safe_header_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{document_id}", response_model=DocumentDeleteOut)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentDeleteOut:
    doc = db.get(OpportunityDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")

    if doc.local_path:
        try:
            safe_path = validate_stored_path_in_docs_root(doc.local_path)
            if safe_path.exists() and safe_path.is_file():
                safe_path.unlink(missing_ok=True)
        except DocumentSecurityError:
            pass

    db.delete(doc)
    db.commit()
    return DocumentDeleteOut(status="deleted", id=document_id)
