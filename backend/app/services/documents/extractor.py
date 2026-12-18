from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from docx import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


@dataclass(slots=True)
class ExtractedPage:
    page_number: int
    text: str


@dataclass(slots=True)
class ExtractionResult:
    pages: list[ExtractedPage] = field(default_factory=list)
    page_count: int = 0
    extraction_status: str = "extracted"  # extracted | needs_ocr | failed
    ocr_available: bool = False
    ocr_path: str | None = None
    error: str | None = None


@dataclass(slots=True)
class TextChunk:
    page_number: int
    chunk_index: int
    content: str
    char_count: int


def _windows_tesseract_candidates() -> list[Path]:
    candidates: list[Path] = []
    env_cmd = os.environ.get("TESSERACT_CMD", "").strip()
    if env_cmd:
        candidates.append(Path(env_cmd))
    candidates.extend(
        [
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
            Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        ]
    )
    return candidates


def detect_tesseract() -> tuple[bool, str | None]:
    """Detecta opcionalmente tesseract en PATH, TESSERACT_CMD o rutas estándar Windows."""
    path = shutil.which("tesseract")
    if path:
        return (True, path)
    for candidate in _windows_tesseract_candidates():
        try:
            if candidate.is_file():
                return (True, str(candidate))
        except OSError:
            continue
    return (False, None)


def _ocr_pdf_page_images(page, ocr_path: str) -> str:
    """Ejecuta Tesseract OCR sobre las imágenes embebidas de una página PDF."""
    images = getattr(page, "images", None)
    if not images:
        return ""
    texts: list[str] = []
    for img in images:
        raw_img = getattr(img, "data", None)
        if not raw_img:
            continue
        for lang_arg in ("spa+eng", "eng"):
            try:
                proc = subprocess.run(
                    [ocr_path, "stdin", "stdout", "-l", lang_arg],
                    input=raw_img,
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout:
                    decoded = proc.stdout.decode("utf-8", errors="ignore").strip()
                    if decoded:
                        texts.append(decoded)
                        break
            except (OSError, subprocess.SubprocessError):
                break
    return "\n".join(texts).strip()


def _decode_text_auto(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _extract_pdf(data: bytes) -> ExtractionResult:
    ocr_available, ocr_path = detect_tesseract()
    try:
        reader = PdfReader(io.BytesIO(data))
        pages: list[ExtractedPage] = []
        for idx, page in enumerate(reader.pages, start=1):
            raw_text = page.extract_text() or ""
            cleaned = raw_text.strip()
            if not cleaned and ocr_available and ocr_path:
                cleaned = _ocr_pdf_page_images(page, ocr_path)
            pages.append(ExtractedPage(page_number=idx, text=cleaned))

        page_count = len(pages)
        has_any_text = any(bool(p.text.strip()) for p in pages)
        if not has_any_text:
            return ExtractionResult(
                pages=pages,
                page_count=page_count,
                extraction_status="needs_ocr",
                ocr_available=ocr_available,
                ocr_path=ocr_path,
                error=None if ocr_available else "PDF sin texto extraíble; se requiere OCR (Tesseract no detectado).",
            )

        return ExtractionResult(
            pages=pages,
            page_count=page_count,
            extraction_status="extracted",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
        )
    except Exception as exc:
        return ExtractionResult(
            pages=[],
            page_count=0,
            extraction_status="failed",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
            error=f"Error al leer PDF: {str(exc)[:300]}",
        )


def _paragraph_has_page_break(paragraph_elem) -> bool:
    for elem in paragraph_elem.iter():
        if elem.tag == qn("w:br") and elem.get(qn("w:type")) == "page":
            return True
        if elem.tag == qn("w:lastRenderedPageBreak"):
            return True
    return False


def _extract_docx(data: bytes) -> ExtractionResult:
    ocr_available, ocr_path = detect_tesseract()
    try:
        doc = DocxDocument(io.BytesIO(data))
        pages_lines: list[list[str]] = [[]]

        body = doc.element.body
        for child in body:
            if child.tag == qn("w:p"):
                para = Paragraph(child, doc)
                text = para.text.strip()
                if text:
                    pages_lines[-1].append(text)
                if _paragraph_has_page_break(child):
                    pages_lines.append([])
            elif child.tag == qn("w:tbl"):
                table = Table(child, doc)
                for row in table.rows:
                    cells_text = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                    non_empty = [c for c in cells_text if c]
                    if non_empty:
                        pages_lines[-1].append(" | ".join(cells_text))

        # Eliminar páginas vacías finales generadas por un salto de página al cierre
        while len(pages_lines) > 1 and not pages_lines[-1]:
            pages_lines.pop()

        pages = [
            ExtractedPage(page_number=idx, text="\n".join(lines).strip())
            for idx, lines in enumerate(pages_lines, start=1)
        ]
        return ExtractionResult(
            pages=pages,
            page_count=len(pages),
            extraction_status="extracted",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
        )
    except Exception as exc:
        return ExtractionResult(
            pages=[],
            page_count=0,
            extraction_status="failed",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
            error=f"Error al leer DOCX: {str(exc)[:300]}",
        )


def _extract_xlsx(data: bytes) -> ExtractionResult:
    ocr_available, ocr_path = detect_tesseract()
    wb = None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        pages: list[ExtractedPage] = []
        for idx, sheet in enumerate(wb.worksheets, start=1):
            lines: list[str] = [f"[Hoja: {sheet.title}]"]
            for row in sheet.iter_rows(values_only=True):
                formatted_cells = ["" if cell is None else str(cell).strip() for cell in row]
                if any(formatted_cells):
                    lines.append(" | ".join(formatted_cells))
            pages.append(ExtractedPage(page_number=idx, text="\n".join(lines).strip()))

        return ExtractionResult(
            pages=pages,
            page_count=len(pages),
            extraction_status="extracted",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
        )
    except Exception as exc:
        return ExtractionResult(
            pages=[],
            page_count=0,
            extraction_status="failed",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
            error=f"Error al leer XLSX: {str(exc)[:300]}",
        )
    finally:
        if wb is not None:
            wb.close()


def _extract_csv(data: bytes) -> ExtractionResult:
    ocr_available, ocr_path = detect_tesseract()
    try:
        raw_text = _decode_text_auto(data)
        sample = raw_text[:4096]
        delimiter = ","
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            delimiter = dialect.delimiter
        except csv.Error:
            if sample.count(";") > sample.count(","):
                delimiter = ";"

        reader = csv.reader(io.StringIO(raw_text), delimiter=delimiter)
        lines: list[str] = []
        for row in reader:
            cleaned_cells = [cell.strip() for cell in row]
            if any(cleaned_cells):
                lines.append(" | ".join(cleaned_cells))

        page_text = "\n".join(lines).strip()
        pages = [ExtractedPage(page_number=1, text=page_text)]
        return ExtractionResult(
            pages=pages,
            page_count=1,
            extraction_status="extracted",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
        )
    except Exception as exc:
        return ExtractionResult(
            pages=[],
            page_count=0,
            extraction_status="failed",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
            error=f"Error al leer CSV: {str(exc)[:300]}",
        )


def _extract_txt(data: bytes) -> ExtractionResult:
    ocr_available, ocr_path = detect_tesseract()
    try:
        raw_text = _decode_text_auto(data)
        if "\f" in raw_text:
            raw_pages = raw_text.split("\f")
            pages = [
                ExtractedPage(page_number=idx, text=segment.strip())
                for idx, segment in enumerate(raw_pages, start=1)
                if segment.strip() or idx == 1
            ]
        else:
            pages = [ExtractedPage(page_number=1, text=raw_text.strip())]

        return ExtractionResult(
            pages=pages,
            page_count=len(pages),
            extraction_status="extracted",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
        )
    except Exception as exc:
        return ExtractionResult(
            pages=[],
            page_count=0,
            extraction_status="failed",
            ocr_available=ocr_available,
            ocr_path=ocr_path,
            error=f"Error al leer TXT: {str(exc)[:300]}",
        )


def extract_document_pages(data: bytes, ext: str) -> ExtractionResult:
    """Extrae texto página por página según la extensión validada del documento."""
    ext_lower = ext.lower()
    if ext_lower == ".pdf":
        return _extract_pdf(data)
    if ext_lower == ".docx":
        return _extract_docx(data)
    if ext_lower == ".xlsx":
        return _extract_xlsx(data)
    if ext_lower == ".csv":
        return _extract_csv(data)
    if ext_lower == ".txt":
        return _extract_txt(data)

    ocr_available, ocr_path = detect_tesseract()
    return ExtractionResult(
        pages=[],
        page_count=0,
        extraction_status="failed",
        ocr_available=ocr_available,
        ocr_path=ocr_path,
        error=f"Extensión no soportada para extracción: {ext_lower}",
    )


def chunk_extracted_pages(pages: list[ExtractedPage], *, max_chars: int = 1600) -> list[TextChunk]:
    """Divide el texto extraído por página en fragmentos acotados preservando page_number."""
    chunks: list[TextChunk] = []
    chunk_idx = 0
    for page in pages:
        text = page.text.strip()
        if not text:
            continue
        if len(text) <= max_chars:
            chunks.append(
                TextChunk(
                    page_number=page.page_number,
                    chunk_index=chunk_idx,
                    content=text,
                    char_count=len(text),
                )
            )
            chunk_idx += 1
            continue

        start = 0
        while start < len(text):
            end = min(start + max_chars, len(text))
            if end < len(text):
                newline_pos = text.rfind("\n", start + max_chars // 2, end)
                space_pos = text.rfind(" ", start + max_chars // 2, end)
                split_at = max(newline_pos, space_pos)
                if split_at > start:
                    end = split_at
            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    TextChunk(
                        page_number=page.page_number,
                        chunk_index=chunk_idx,
                        content=piece,
                        char_count=len(piece),
                    )
                )
                chunk_idx += 1
            start = end
            while start < len(text) and text[start].isspace():
                start += 1
    return chunks
