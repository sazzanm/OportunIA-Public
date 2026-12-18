from __future__ import annotations

import io
import os
import re
import unicodedata
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.documents_ai import ProposalDraft
from app.models.opportunity import Opportunity
from app.schemas.hito4_proposals_backups import parse_incomplete_fields_json
from app.services.proposals.generator import DRAFT_TYPE_LABELS, extract_incomplete_fields

HUMAN_REVIEW_WARNING = (
    "ADVERTENCIA DE REVISIÓN HUMANA OBLIGATORIA: Este borrador fue generado con datos reales "
    "almacenados en OportunIA. Verifique todos los antecedentes, cifras y complete cada campo "
    "marcado como [PENDIENTE DE COMPLETAR: ...] antes de presentar su postulación."
)

EXPORT_MEDIA_TYPES: dict[str, str] = {
    "md": "text/markdown; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

_FONT_REGISTERED: tuple[str, str] | None = None


def _slugify_filename(text: str, max_len: int = 60) -> str:
    normalized = unicodedata.normalize("NFKD", text or "borrador")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_text).strip("_").lower()
    return (slug[:max_len].strip("_") or "borrador")


def _strip_md_inline(text: str) -> str:
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    return cleaned.strip()


def _parse_markdown_blocks(markdown: str) -> list[dict[str, object]]:
    blocks: list[dict[str, object]] = []
    lines = markdown.splitlines()
    idx = 0
    while idx < len(lines):
        raw = lines[idx]
        line = raw.strip()
        if not line:
            idx += 1
            continue

        if line.startswith("|") and idx + 1 < len(lines) and lines[idx + 1].strip().startswith("|"):
            table_rows: list[list[str]] = []
            while idx < len(lines) and lines[idx].strip().startswith("|"):
                row_line = lines[idx].strip().strip("|")
                cells = [_strip_md_inline(c.strip()) for c in row_line.split("|")]
                if not all(re.fullmatch(r"[-:\s]+", c) for c in cells if c):
                    table_rows.append(cells)
                idx += 1
            if table_rows:
                blocks.append({"type": "table", "rows": table_rows})
            continue

        if line.startswith("### "):
            blocks.append({"type": "h3", "text": _strip_md_inline(line[4:])})
        elif line.startswith("## "):
            blocks.append({"type": "h2", "text": _strip_md_inline(line[3:])})
        elif line.startswith("# "):
            blocks.append({"type": "h1", "text": _strip_md_inline(line[2:])})
        elif line.startswith("> "):
            blocks.append({"type": "quote", "text": _strip_md_inline(line[2:])})
        elif line.startswith("- ") or line.startswith("* "):
            blocks.append({"type": "bullet", "text": _strip_md_inline(line[2:])})
        elif re.match(r"^\d+\.\s+", line):
            blocks.append({"type": "bullet", "text": _strip_md_inline(line)})
        else:
            blocks.append({"type": "paragraph", "text": _strip_md_inline(line)})
        idx += 1
    return blocks


def _get_pdf_fonts() -> tuple[str, str]:
    global _FONT_REGISTERED
    if _FONT_REGISTERED is not None:
        return _FONT_REGISTERED

    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    candidates = [
        ("OportunIASans", windir / "Fonts" / "arial.ttf", windir / "Fonts" / "arialbd.ttf"),
        ("OportunIASans", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    ]
    for family, regular_path, bold_path in candidates:
        if regular_path.is_file():
            try:
                pdfmetrics.registerFont(TTFont(family, str(regular_path)))
                bold_name = family
                if bold_path.is_file():
                    bold_name = f"{family}-Bold"
                    pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                _FONT_REGISTERED = (family, bold_name)
                return _FONT_REGISTERED
            except Exception:
                pass

    _FONT_REGISTERED = ("Helvetica", "Helvetica-Bold")
    return _FONT_REGISTERED


def _safe_pdf_text(text: str, use_unicode_ttf: bool) -> str:
    if not use_unicode_ttf:
        replacements = {
            "—": "-",
            "–": "-",
            "“": '"',
            "”": '"',
            "’": "'",
            "☐": "[ ]",
            "☑": "[x]",
            "•": "-",
        }
        for src, dst in replacements.items():
            text = text.replace(src, dst)
        text = text.encode("latin-1", "replace").decode("latin-1")
    return xml_escape(text)


def _export_md(draft: ProposalDraft, incomplete_fields: list[str]) -> bytes:
    content = draft.content_markdown
    if "REVISIÓN HUMANA" not in content.upper():
        banner = f"> **{HUMAN_REVIEW_WARNING}**\n\n"
        content = banner + content
    if incomplete_fields and "## Campos Pendientes" not in content:
        pending_lines = "\n".join(f"- [ ] {item}" for item in incomplete_fields)
        content = f"{content.rstrip()}\n\n## Campos Pendientes de Completar ({len(incomplete_fields)})\n\n{pending_lines}\n"
    return content.encode("utf-8")


def _export_docx(
    draft: ProposalDraft,
    incomplete_fields: list[str],
    opportunity: Opportunity | None,
) -> bytes:
    doc = DocxDocument()
    doc.add_heading(draft.title, level=0)

    warn_para = doc.add_paragraph()
    warn_run = warn_para.add_run(HUMAN_REVIEW_WARNING)
    warn_run.bold = True
    warn_run.font.color.rgb = RGBColor(0x9A, 0x34, 0x12)
    warn_run.font.size = Pt(10)

    type_label = DRAFT_TYPE_LABELS.get(draft.draft_type, draft.draft_type)
    meta_rows = [
        ("Tipo de borrador", f"{type_label} ({draft.draft_type})"),
        ("Modo de generación", draft.generation_mode + (f" ({draft.model_name})" if draft.model_name else "")),
        ("Oportunidad asociada", f"{opportunity.external_code} — {opportunity.title}" if opportunity else "No vinculada"),
        ("Organismo comprador", (opportunity.buyer_name or "No informado") if opportunity else "No informado"),
        ("Campos pendientes", str(len(incomplete_fields))),
        ("Última actualización", draft.updated_at.strftime("%d/%m/%Y %H:%M") if draft.updated_at else "-"),
    ]

    meta_table = doc.add_table(rows=len(meta_rows), cols=2)
    meta_table.style = "Table Grid"
    for r_idx, (k, v) in enumerate(meta_rows):
        meta_table.cell(r_idx, 0).text = k
        meta_table.cell(r_idx, 1).text = v

    if incomplete_fields:
        doc.add_heading("Campos Pendientes de Completar", level=2)
        for item in incomplete_fields:
            doc.add_paragraph(item, style="List Bullet")

    for block in _parse_markdown_blocks(draft.content_markdown):
        btype = block["type"]
        if btype == "h1":
            continue  # ya mostrado como título principal
        elif btype == "h2":
            doc.add_heading(str(block["text"]), level=1)
        elif btype == "h3":
            doc.add_heading(str(block["text"]), level=2)
        elif btype == "bullet":
            doc.add_paragraph(str(block["text"]), style="List Bullet")
        elif btype == "quote":
            p = doc.add_paragraph(str(block["text"]))
            if p.runs:
                p.runs[0].italic = True
        elif btype == "table":
            rows = block["rows"]
            assert isinstance(rows, list)
            max_cols = max(len(r) for r in rows)
            tbl = doc.add_table(rows=len(rows), cols=max_cols)
            tbl.style = "Table Grid"
            for r_i, row_vals in enumerate(rows):
                for c_i in range(max_cols):
                    val = row_vals[c_i] if c_i < len(row_vals) else ""
                    tbl.cell(r_i, c_i).text = val
        else:
            doc.add_paragraph(str(block["text"]))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _export_pdf(
    draft: ProposalDraft,
    incomplete_fields: list[str],
    opportunity: Opportunity | None,
) -> bytes:
    regular_font, bold_font = _get_pdf_fonts()
    use_unicode_ttf = regular_font != "Helvetica"

    buf = io.BytesIO()
    pdf_doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=draft.title,
    )

    base_styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "OportunIATitle",
        parent=base_styles["Heading1"],
        fontName=bold_font,
        fontSize=15,
        leading=19,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=8,
    )
    h2_style = ParagraphStyle(
        "OportunIAH2",
        parent=base_styles["Heading2"],
        fontName=bold_font,
        fontSize=12,
        leading=15,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=10,
        spaceAfter=4,
    )
    h3_style = ParagraphStyle(
        "OportunIAH3",
        parent=base_styles["Heading3"],
        fontName=bold_font,
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#334155"),
        spaceBefore=6,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "OportunIABody",
        parent=base_styles["Normal"],
        fontName=regular_font,
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=4,
    )
    warn_style = ParagraphStyle(
        "OportunIAWarn",
        parent=body_style,
        fontName=bold_font,
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#7C2D12"),
    )

    story: list[object] = []
    story.append(Paragraph(_safe_pdf_text(draft.title, use_unicode_ttf), title_style))

    warn_table = Table(
        [[Paragraph(_safe_pdf_text(HUMAN_REVIEW_WARNING, use_unicode_ttf), warn_style)]],
        colWidths=[pdf_doc.width],
    )
    warn_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF3C7")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#D97706")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(warn_table)
    story.append(Spacer(1, 8))

    type_label = DRAFT_TYPE_LABELS.get(draft.draft_type, draft.draft_type)
    meta_data = [
        [
            Paragraph(_safe_pdf_text("Tipo de borrador", use_unicode_ttf), body_style),
            Paragraph(_safe_pdf_text(f"{type_label} ({draft.draft_type})", use_unicode_ttf), body_style),
        ],
        [
            Paragraph(_safe_pdf_text("Modo de generación", use_unicode_ttf), body_style),
            Paragraph(_safe_pdf_text(draft.generation_mode, use_unicode_ttf), body_style),
        ],
        [
            Paragraph(_safe_pdf_text("Oportunidad", use_unicode_ttf), body_style),
            Paragraph(
                _safe_pdf_text(
                    f"{opportunity.external_code} - {opportunity.title}" if opportunity else "No vinculada",
                    use_unicode_ttf,
                ),
                body_style,
            ),
        ],
        [
            Paragraph(_safe_pdf_text("Campos pendientes", use_unicode_ttf), body_style),
            Paragraph(_safe_pdf_text(str(len(incomplete_fields)), use_unicode_ttf), body_style),
        ],
    ]
    meta_tbl = Table(meta_data, colWidths=[4.2 * cm, pdf_doc.width - 4.2 * cm])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 8))

    if incomplete_fields:
        story.append(Paragraph(_safe_pdf_text("Campos Pendientes de Completar", use_unicode_ttf), h2_style))
        for item in incomplete_fields:
            story.append(Paragraph(_safe_pdf_text(f"- {item}", use_unicode_ttf), body_style))

    for block in _parse_markdown_blocks(draft.content_markdown):
        btype = block["type"]
        if btype == "h1":
            continue
        elif btype == "h2":
            story.append(Paragraph(_safe_pdf_text(str(block["text"]), use_unicode_ttf), h2_style))
        elif btype == "h3":
            story.append(Paragraph(_safe_pdf_text(str(block["text"]), use_unicode_ttf), h3_style))
        elif btype == "bullet":
            story.append(Paragraph(_safe_pdf_text(f"- {block['text']}", use_unicode_ttf), body_style))
        elif btype == "table":
            rows = block["rows"]
            assert isinstance(rows, list)
            max_cols = max(len(r) for r in rows)
            col_w = pdf_doc.width / max(1, max_cols)
            tbl_rows = []
            for r in rows:
                padded = [r[i] if i < len(r) else "" for i in range(max_cols)]
                tbl_rows.append([Paragraph(_safe_pdf_text(cell, use_unicode_ttf), body_style) for cell in padded])
            tbl = Table(tbl_rows, colWidths=[col_w] * max_cols)
            tbl.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.append(Spacer(1, 4))
            story.append(tbl)
            story.append(Spacer(1, 4))
        else:
            story.append(Paragraph(_safe_pdf_text(str(block["text"]), use_unicode_ttf), body_style))

    pdf_doc.build(story)
    return buf.getvalue()


def _export_xlsx(
    draft: ProposalDraft,
    incomplete_fields: list[str],
    opportunity: Opportunity | None,
) -> bytes:
    wb = Workbook()

    # Hoja 1: Resumen
    ws_resumen = wb.active
    ws_resumen.title = "Resumen"
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    warn_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
    warn_font = Font(color="7C2D12", bold=True)

    ws_resumen.append(["Campo", "Valor"])
    for cell in ws_resumen[1]:
        cell.fill = header_fill
        cell.font = header_font

    type_label = DRAFT_TYPE_LABELS.get(draft.draft_type, draft.draft_type)
    resumen_rows = [
        ("Título del borrador", draft.title),
        ("Tipo de documento", f"{type_label} ({draft.draft_type})"),
        ("Modo de generación", draft.generation_mode),
        ("Modelo IA", draft.model_name or "-"),
        ("Oportunidad asociada", f"{opportunity.external_code} - {opportunity.title}" if opportunity else "No vinculada"),
        ("Organismo comprador", (opportunity.buyer_name or "-") if opportunity else "-"),
        ("Cantidad de campos pendientes", len(incomplete_fields)),
        ("Última actualización", draft.updated_at.strftime("%d/%m/%Y %H:%M") if draft.updated_at else "-"),
        ("Advertencia de revisión humana", HUMAN_REVIEW_WARNING),
    ]
    for label, val in resumen_rows:
        ws_resumen.append([label, val])
    ws_resumen[ws_resumen.max_row][0].fill = warn_fill
    ws_resumen[ws_resumen.max_row][0].font = warn_font
    ws_resumen[ws_resumen.max_row][1].fill = warn_fill
    ws_resumen[ws_resumen.max_row][1].font = warn_font
    ws_resumen.column_dimensions["A"].width = 32
    ws_resumen.column_dimensions["B"].width = 88

    # Hoja 2: Contenido
    ws_contenido = wb.create_sheet(title="Contenido")
    ws_contenido.append(["Sección", "Tipo", "Contenido"])
    for cell in ws_contenido[1]:
        cell.fill = header_fill
        cell.font = header_font

    current_section = "General"
    for block in _parse_markdown_blocks(draft.content_markdown):
        btype = str(block["type"])
        if btype in ("h1", "h2", "h3"):
            current_section = str(block["text"])
            ws_contenido.append([current_section, btype, current_section])
        elif btype == "table":
            rows = block["rows"]
            assert isinstance(rows, list)
            for row_vals in rows:
                ws_contenido.append([current_section, "tabla", " | ".join(row_vals)])
        else:
            ws_contenido.append([current_section, btype, str(block["text"])])

    ws_contenido.column_dimensions["A"].width = 34
    ws_contenido.column_dimensions["B"].width = 14
    ws_contenido.column_dimensions["C"].width = 96
    for row in ws_contenido.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    # Hoja 3: Checklist_Incompletos
    ws_check = wb.create_sheet(title="Checklist_Incompletos")
    ws_check.append(["#", "Campo Pendiente de Completar", "Estado"])
    for cell in ws_check[1]:
        cell.fill = header_fill
        cell.font = header_font

    if incomplete_fields:
        for idx, field in enumerate(incomplete_fields, start=1):
            ws_check.append([idx, field, "Pendiente"])
    else:
        ws_check.append([1, "Sin campos [PENDIENTE DE COMPLETAR] detectados; verificar manualmente antes de enviar.", "Revisar"])

    ws_check.column_dimensions["A"].width = 8
    ws_check.column_dimensions["B"].width = 76
    ws_check.column_dimensions["C"].width = 16

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_proposal(
    draft: ProposalDraft,
    fmt: str,
    *,
    opportunity: Opportunity | None = None,
) -> tuple[bytes, str, str]:
    """Exporta un borrador a md, docx, pdf o xlsx devolviendo (bytes, media_type, filename)."""
    clean_fmt = fmt.strip().lower()
    if clean_fmt not in EXPORT_MEDIA_TYPES:
        raise ValueError(f"Formato de exportación inválido '{fmt}'. Permitidos: md, docx, pdf, xlsx")

    incomplete_fields = parse_incomplete_fields_json(draft.incomplete_fields_json)
    if not incomplete_fields:
        incomplete_fields = extract_incomplete_fields(draft.content_markdown)

    base_name = _slugify_filename(f"{draft.draft_type}_{draft.title}")
    filename = f"{base_name}.{clean_fmt}"

    if clean_fmt == "md":
        payload = _export_md(draft, incomplete_fields)
    elif clean_fmt == "docx":
        payload = _export_docx(draft, incomplete_fields, opportunity)
    elif clean_fmt == "pdf":
        payload = _export_pdf(draft, incomplete_fields, opportunity)
    else:
        payload = _export_xlsx(draft, incomplete_fields, opportunity)

    return payload, EXPORT_MEDIA_TYPES[clean_fmt], filename
