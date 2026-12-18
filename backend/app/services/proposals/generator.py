from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.documents_ai import PROPOSAL_DRAFT_TYPES, DocumentFinding
from app.models.intelligence import FinancialEstimate, OpportunityScore
from app.models.opportunity import Opportunity, OpportunityItem
from app.models.profile import AppSetting, TaxActivity, UserProfile, UserResource, UserSkill
from app.models.tracking import Submission

logger = logging.getLogger(__name__)

_CHILE_TZ = ZoneInfo("America/Santiago")
_PENDING_MARKER_RE = re.compile(r"\[PENDIENTE DE COMPLETAR(?:\s*:\s*([^\]]+))?\]", re.IGNORECASE)

DRAFT_TYPE_LABELS: dict[str, str] = {
    "propuesta_tecnica": "Propuesta Técnica",
    "cotizacion": "Cotización Comercial",
    "propuesta_economica": "Propuesta Económica",
    "carta_presentacion": "Carta de Presentación",
    "plan_trabajo": "Plan de Trabajo",
    "cronograma": "Cronograma de Ejecución",
    "metodologia": "Metodología de Trabajo",
    "checklist_antecedentes": "Checklist de Antecedentes y Requisitos",
    "consultas_organismo": "Consultas al Organismo Comprador",
}

_PERSON_TYPE_LABELS: dict[str, str] = {
    "persona_natural": "Persona Natural",
    "persona_juridica": "Persona Jurídica / Empresa",
    "eirl": "E.I.R.L.",
    "spa": "SpA",
}

_TAX_REGIME_LABELS: dict[str, str] = {
    "segunda_categoria": "Segunda Categoría (Boleta de Honorarios)",
    "primera_categoria": "Primera Categoría (Factura / Régimen Pyme o General)",
    "mixto": "Régimen Mixto (Primera y Segunda Categoría)",
}

_TAX_DOC_LABELS: dict[str, str] = {
    "boleta_honorarios": "Boleta de Honorarios Electrónica",
    "factura_afecta": "Factura Electrónica Afecta a IVA",
    "factura_exenta": "Factura Electrónica Exenta de IVA",
    "por_confirmar": "Por confirmar según bases",
}


@dataclass(frozen=True)
class GeneratedProposal:
    title: str
    draft_type: str
    content_markdown: str
    incomplete_fields: list[str]
    generation_mode: str
    model_name: str | None


def extract_incomplete_fields(markdown: str) -> list[str]:
    """Recopila y deduplica en orden todos los marcadores [PENDIENTE DE COMPLETAR...]."""
    if not markdown:
        return []
    seen: set[str] = set()
    results: list[str] = []
    for match in _PENDING_MARKER_RE.finditer(markdown):
        detail = (match.group(1) or "").strip()
        label = detail if detail else "Campo pendiente de completar"
        if label not in seen:
            seen.add(label)
            results.append(label)
    return results


def _pending(label: str) -> str:
    return f"[PENDIENTE DE COMPLETAR: {label}]"


def _fmt_clp(value: Decimal | float | int | None, missing_label: str) -> str:
    if value is None:
        return _pending(missing_label)
    amount = int(round(float(value)))
    formatted = f"{amount:,}".replace(",", ".")
    return f"${formatted} CLP"


def _fmt_dt(dt: datetime | None, missing_label: str) -> str:
    if dt is None:
        return _pending(missing_label)
    if dt.tzinfo is None:
        return dt.strftime("%d/%m/%Y %H:%M")
    return dt.astimezone(_CHILE_TZ).strftime("%d/%m/%Y %H:%M (%Z)")


def _safe_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except ValueError:
        return []


def _format_tax_summary(profile: UserProfile | None) -> tuple[str, list[str]]:
    if profile is None:
        return (
            f"- **Situación tributaria**: {_pending('Configurar perfil comercial del oferente')}",
            [],
        )
    person = _PERSON_TYPE_LABELS.get(profile.person_type, profile.person_type)
    regime = _TAX_REGIME_LABELS.get(profile.tax_regime, profile.tax_regime)
    docs: list[str] = []
    if profile.can_issue_boleta_honorarios:
        docs.append("Boleta de Honorarios")
    if profile.can_issue_factura:
        docs.append("Factura")
    docs_str = ", ".join(docs) if docs else _pending("Tipo de documento tributario habilitado en SII")
    mp_status = (
        f"Registrado ({'Habilitado' if profile.is_mp_habil else 'No hábil / por regularizar'})"
        if profile.is_mp_registered
        else "No registrado en Mercado Público"
    )
    accred = (
        profile.mp_accreditation_valid_until.strftime("%d/%m/%Y")
        if profile.mp_accreditation_valid_until
        else _pending("Fecha de vigencia acreditación Mercado Público")
    )
    active_activities: list[TaxActivity] = [a for a in profile.tax_activities if a.is_active]
    act_lines = [
        f"  - Código SII `{a.sii_code}` — {a.name} ({'Exento IVA' if a.vat_exempt else 'Afecto IVA'})"
        for a in active_activities
    ]
    lines = [
        f"- **Tipo de contribuyente**: {person}",
        f"- **Régimen tributario**: {regime}",
        f"- **Documentos tributarios disponibles**: {docs_str}",
        f"- **Estado en Mercado Público**: {mp_status}",
        f"- **Vigencia acreditación Mercado Público**: {accred}",
    ]
    if act_lines:
        lines.append("- **Actividades económicas SII activas**:")
        lines.extend(act_lines)
    else:
        lines.append(f"- **Actividades económicas SII activas**: {_pending('Cargar giros SII en el perfil')}")
    return "\n".join(lines), [a.name for a in active_activities]


def _format_skills_and_resources(profile: UserProfile | None) -> tuple[list[str], list[str]]:
    if profile is None:
        return (
            [f"- {_pending('Configurar habilidades en el perfil')}"],
            [f"- {_pending('Configurar recursos propios en el perfil')}"],
        )
    active_skills: list[UserSkill] = [s for s in profile.skills if s.is_active]
    available_resources: list[UserResource] = [r for r in profile.resources if r.is_available]

    skill_lines = (
        [
            f"- **{s.name}** (categoría: {s.category}, nivel: {s.proficiency_level}"
            f"{', verificada' if s.is_verified else ', sin verificar'})"
            for s in active_skills
        ]
        if active_skills
        else [f"- {_pending('Registrar habilidades técnicas en el perfil')}"]
    )
    resource_lines = (
        [
            f"- **{r.name}** ({r.resource_type})" + (f" — {r.notes}" if r.notes else "")
            for r in available_resources
        ]
        if available_resources
        else [f"- {_pending('Registrar equipamiento o recursos disponibles en el perfil')}"]
    )
    return skill_lines, resource_lines


def _opportunity_header_section(opp: Opportunity | None, submission: Submission | None) -> list[str]:
    if opp is None:
        return [
            "## 1. Antecedentes del Proceso de Compra",
            "",
            f"- **Código del proceso**: {_pending('Código de Compra Ágil o Licitación')}",
            f"- **Título / Objeto**: {submission.title if submission else _pending('Título de la oportunidad')}",
            f"- **Organismo comprador**: {_pending('Nombre del organismo comprador')}",
            f"- **Fecha de cierre**: {_fmt_dt(submission.deadline_at if submission else None, 'Fecha y hora de cierre de postulación')}",
            "",
        ]
    mech_label = "Compra Ágil" if opp.mechanism == "compra_agil" else "Licitación Pública"
    budget_text = (
        _fmt_clp(opp.budget_amount_clp or opp.budget_amount, "Presupuesto oficial del proceso")
        if opp.budget_visible is not False
        else f"No visible públicamente ({_pending('Confirmar presupuesto referencial si aplica')})"
    )
    lines = [
        "## 1. Antecedentes del Proceso de Compra",
        "",
        f"- **Código proceso**: `{opp.external_code}` ({mech_label}"
        + (f" — Tipo `{opp.process_type}`" if opp.process_type else "")
        + ")",
        f"- **Título**: {opp.title}",
        f"- **Organismo comprador**: {opp.buyer_name or _pending('Nombre del organismo comprador')}",
        f"- **RUT comprador**: {opp.buyer_rut or _pending('RUT del organismo comprador')}",
        f"- **Ubicación**: {', '.join(p for p in (opp.commune, opp.region_name) if p) or _pending('Comuna y región del comprador')}",
        f"- **Presupuesto publicado**: {budget_text}",
        f"- **Fecha de cierre**: {_fmt_dt(opp.closing_at, 'Fecha de cierre de ofertas')}",
        f"- **Enlace oficial**: {opp.official_url}",
        "",
    ]
    return lines


def _offerer_section(profile: UserProfile | None, heading_num: int = 2) -> list[str]:
    lines = [f"## {heading_num}. Identificación del Oferente", ""]
    if profile is None:
        lines.extend(
            [
                f"- **Nombre / Razón Social**: {_pending('Nombre completo o razón social del oferente')}",
                f"- **RUT del oferente**: {_pending('RUT del oferente')}",
                f"- **Correo electrónico de contacto**: {_pending('Correo de contacto del oferente')}",
                f"- **Teléfono de contacto**: {_pending('Teléfono de contacto del oferente')}",
                "",
            ]
        )
        return lines

    lines.extend(
        [
            f"- **Nombre en perfil**: {profile.display_name}",
            f"- **Nombre legal / Razón social**: {_pending('Nombre legal completo o razón social oficial')}",
            f"- **RUT del oferente**: {_pending('RUT del oferente')}",
            f"- **Profesión / Especialidad**: {profile.profession}",
            f"- **Experiencia declarada en perfil**: {profile.years_experience} años",
            f"- **Domicilio operativo**: {profile.commune}, Región {profile.region_name}",
            f"- **Disponibilidad semanal declarada**: {profile.weekly_available_hours} horas/semana",
            f"- **Modalidad de ejecución**: {'Individual directa' if profile.prefers_individual_execution else 'Con apoyo / equipo'}",
            f"- **Vehículo propio disponible**: {'Sí' if profile.has_vehicle else 'No'}",
            f"- **Correo electrónico de contacto**: {_pending('Correo electrónico oficial de contacto')}",
            f"- **Teléfono de contacto**: {_pending('Teléfono de contacto del oferente')}",
        ]
    )
    tax_text, _ = _format_tax_summary(profile)
    lines.append(tax_text)
    lines.append("")
    return lines


def _findings_section(findings: list[DocumentFinding], heading_num: int) -> list[str]:
    lines = [f"## {heading_num}. Hallazgos Documentales y Requisitos Detectados", ""]
    if not findings:
        lines.append(
            f"No hay hallazgos documentales cargados en el sistema para este proceso. "
            f"{_pending('Revisar bases administrativas, especificaciones técnicas y anexos oficiales')}"
        )
        lines.append("")
        return lines

    for f in findings:
        sev = f.severity.upper()
        lines.append(
            f"- **[{sev}] {f.finding_type}** (Pág. {f.page_number}, regla `{f.matched_rule}`): {f.snippet}"
        )
    lines.append("")
    return lines


def _items_table(items: list[OpportunityItem]) -> list[str]:
    if not items:
        return [
            f"No se registran ítems detallados en la ficha local. "
            f"{_pending('Desglose de ítems o partidas solicitadas en las bases')}",
            "",
        ]
    lines = [
        "| # | Producto / Servicio | Cantidad | Unidad | Descripción |",
        "| --- | --- | --- | --- | --- |",
    ]
    for idx, item in enumerate(items, start=1):
        qty = f"{item.quantity:g}" if item.quantity is not None else _pending("Cantidad")
        unit = item.unit_of_measure or _pending("Unidad")
        desc_text = (item.description or "").replace("\n", " ").strip() or "-"
        name_text = item.name.replace("\n", " ").strip()
        lines.append(f"| {item.correlative or idx} | {name_text} | {qty} | {unit} | {desc_text[:180]} |")
    lines.append("")
    return lines


def _resolve_offer_amount(
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    submission: Submission | None,
) -> tuple[Decimal | None, str]:
    if submission is not None and submission.offered_amount_clp is not None:
        return submission.offered_amount_clp, "Monto ofertado en seguimiento de postulación"
    if estimate is not None and estimate.proposed_offer_clp is not None:
        return estimate.proposed_offer_clp, "Oferta estimada en análisis financiero"
    if opp is not None and (opp.budget_amount_clp or opp.budget_amount) is not None and opp.budget_visible is not False:
        return (opp.budget_amount_clp or opp.budget_amount), "Referencia de presupuesto publicado (por confirmar oferta final)"
    return None, "Sin monto configurado"


def _build_propuesta_tecnica(
    profile: UserProfile | None,
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    score: OpportunityScore | None,
    findings: list[DocumentFinding],
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    lines.extend(_offerer_section(profile, heading_num=2))

    lines.extend(["## 3. Alcance Técnico y Requerimiento del Organismo", ""])
    if opp and opp.description:
        lines.append(opp.description.strip())
        lines.append("")
    else:
        lines.append(_pending("Descripción detallada del alcance técnico según las bases"))
        lines.append("")

    lines.append("### Ítems / Entregables Solicitados")
    lines.append("")
    lines.extend(_items_table(opp.items if opp else []))

    skill_lines, resource_lines = _format_skills_and_resources(profile)
    lines.extend(["## 4. Capacidades Técnicas y Recursos Disponibles del Oferente", ""])
    lines.append("### Habilidades Verificadas en Perfil")
    lines.append("")
    lines.extend(skill_lines)
    lines.append("")
    lines.append("### Equipamiento y Recursos Operativos Disponibles")
    lines.append("")
    lines.extend(resource_lines)
    lines.append("")

    lines.extend(["## 5. Experiencia Acreditable y Certificaciones", ""])
    if profile:
        lines.append(
            f"- **Trayectoria declarada en perfil**: {profile.years_experience} años como {profile.profession}."
        )
    lines.append(
        f"- **Proyectos previos / clientes acreditables**: {_pending('Listado de contratos o clientes previos verificables si las bases lo exigen')}"
    )
    lines.append(
        f"- **Títulos y certificaciones adjuntas**: {_pending('Copia de título profesional y certificaciones exigidas por las bases')}"
    )
    lines.append(
        f"- **Equipo de trabajo adicional**: "
        + (
            "Ejecución individual declarada por el oferente (sin personal adicional)."
            if (profile and profile.prefers_individual_execution)
            else _pending("Identificación y currículum del equipo adicional si aplica")
        )
    )
    lines.append("")

    lines.extend(_findings_section(findings, heading_num=6))

    lines.extend(["## 7. Plazo, Lugar de Entrega y Condiciones", ""])
    delivery_days = opp.delivery_days if opp else None
    delivery_addr = opp.delivery_address if opp else None
    modality = score.modality if score and score.modality != "desconocido" else None
    lines.extend(
        [
            f"- **Modalidad estimada**: {modality or _pending('Confirmar modalidad presencial/remota/mixta')}",
            f"- **Plazo de entrega/ejecución**: {f'{delivery_days} días' if delivery_days is not None else _pending('Plazo de entrega en días hábiles o corridos')}",
            f"- **Lugar de entrega / ejecución**: {delivery_addr or _pending('Dirección exacta o modalidad remota de entrega')}",
            f"- **Horas estimadas de dedicación**: "
            + (
                f"{estimate.estimated_hours:g} horas"
                if (estimate and estimate.estimated_hours is not None)
                else (
                    f"{score.estimated_hours_likely:g} horas (estimación análisis)"
                    if (score and score.estimated_hours_likely is not None)
                    else _pending("Estimación de horas de trabajo")
                )
            ),
            "",
        ]
    )
    return lines


def _build_cotizacion(
    profile: UserProfile | None,
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    findings: list[DocumentFinding],
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    lines.extend(_offerer_section(profile, heading_num=2))

    offer_amount, offer_source = _resolve_offer_amount(opp, estimate, submission)
    tax_doc = _TAX_DOC_LABELS.get(
        estimate.tax_doc_type if estimate else "",
        "Boleta de Honorarios (2ª Categoría)"
        if (profile and profile.can_issue_boleta_honorarios and not profile.can_issue_factura)
        else _pending("Confirmar tipo de documento tributario (Boleta / Factura)"),
    )

    lines.extend(["## 3. Detalle de Ítems Cotizados", ""])
    items = opp.items if opp else []
    if items:
        lines.extend(
            [
                "| # | Descripción | Cantidad | Unidad | Valor Unitario (CLP) | Subtotal (CLP) |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for idx, item in enumerate(items, start=1):
            qty = f"{item.quantity:g}" if item.quantity is not None else _pending("Cant.")
            unit = item.unit_of_measure or _pending("Unidad")
            lines.append(
                f"| {item.correlative or idx} | {item.name.strip()} | {qty} | {unit} | "
                f"{_pending('Precio unitario')} | {_pending('Subtotal ítem')} |"
            )
        lines.append("")
    else:
        lines.append(
            f"- **Servicio / Ítem principal**: {opp.title if opp else _pending('Descripción del bien o servicio cotizado')}"
        )
        lines.append(f"- **Valor total ofertado**: {_fmt_clp(offer_amount, 'Valor total de la cotización en CLP')}")
        lines.append("")

    lines.extend(["## 4. Resumen Económico y Tributario", ""])
    lines.extend(
        [
            f"- **Monto total ofertado**: {_fmt_clp(offer_amount, 'Valor total de la oferta en CLP')} ({offer_source})",
            f"- **Documento tributario a emitir**: {tax_doc}",
            f"- **Retención / Impuestos estimados**: "
            + (
                _fmt_clp(estimate.retention_amount_clp, "Monto retención")
                if (estimate and estimate.retention_amount_clp is not None)
                else (
                    _fmt_clp(estimate.vat_amount_clp, "Monto IVA")
                    if (estimate and estimate.vat_amount_clp is not None)
                    else _pending("Confirmar retención de honorarios o IVA aplicable")
                )
            ),
            f"- **Líquido estimado a recibir**: "
            + (
                _fmt_clp(estimate.net_cash_received_clp, "Líquido estimado")
                if (estimate and estimate.net_cash_received_clp is not None)
                else _pending("Cálculo de monto líquido neto")
            ),
            f"- **Validez de la cotización**: {_pending('Días de vigencia de la cotización (ej. 30 días corridos)')}",
            f"- **Condiciones de pago**: {(opp.payment_terms_raw if opp else None) or _pending('Condición de pago (ej. 30 días contra recepción conforme)')}",
            f"- **Plazo de entrega**: {(f'{opp.delivery_days} días' if (opp and opp.delivery_days is not None) else _pending('Plazo de entrega comprometido'))}",
            "",
        ]
    )
    if findings:
        lines.extend(_findings_section(findings, heading_num=5))
    return lines


def _build_propuesta_economica(
    profile: UserProfile | None,
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    score: OpportunityScore | None,
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    lines.extend(_offerer_section(profile, heading_num=2))
    offer_amount, offer_source = _resolve_offer_amount(opp, estimate, submission)

    lines.extend(["## 3. Estructura de la Oferta Económica", ""])
    lines.extend(
        [
            f"- **Valor oferta propuesto**: {_fmt_clp(offer_amount, 'Valor total oferta económica en CLP')} ({offer_source})",
            f"- **Presupuesto incluye impuestos**: "
            + (
                "Sí"
                if (estimate and estimate.budget_includes_tax is True)
                else ("No (Neto)" if (estimate and estimate.budget_includes_tax is False) else _pending("Confirmar si el presupuesto publicado es bruto o neto"))
            ),
            f"- **Horas estimadas de dedicación**: "
            + (
                f"{estimate.estimated_hours:g} hrs"
                if (estimate and estimate.estimated_hours is not None)
                else (
                    f"{submission.estimated_hours:g} hrs"
                    if (submission and submission.estimated_hours is not None)
                    else _pending("Horas totales estimadas")
                )
            ),
            f"- **Tarifa horaria de referencia**: "
            + _fmt_clp(
                (estimate.hourly_rate_clp if estimate and estimate.hourly_rate_clp is not None else (profile.hourly_rate_target_clp if profile else None)),
                "Tarifa horaria en CLP",
            ),
            "",
        ]
    )

    lines.extend(["## 4. Desglose de Costos Directos y Capital de Trabajo", ""])
    if estimate is None:
        lines.append(
            f"No existe análisis financiero guardado para esta oportunidad. "
            f"{_pending('Completar desglose de costos directos, traslados, insumos y capital de trabajo')}"
        )
        lines.append("")
    else:
        cost_items = [
            ("Materiales", estimate.materials_cost_clp),
            ("Mercadería", estimate.merchandise_cost_clp),
            ("Licencias / Software", estimate.licenses_cost_clp),
            ("Herramientas", estimate.tools_cost_clp),
            ("Transporte / Combustible", estimate.transport_cost_clp),
            ("Estacionamientos y peajes", estimate.parking_tolls_clp),
            ("Despacho / Envíos", estimate.shipping_cost_clp),
            ("Subcontratación", estimate.subcontract_cost_clp),
            ("Garantías", estimate.guarantee_cost_clp),
            ("Reserva de contingencia", estimate.contingency_reserve_clp),
        ]
        non_zero = [(name, val) for name, val in cost_items if val is not None and val > 0]
        if non_zero:
            lines.extend(["| Concepto | Monto Estimado |", "| --- | --- |"])
            for name, val in non_zero:
                lines.append(f"| {name} | {_fmt_clp(val, name)} |")
            lines.append("")
        lines.extend(
            [
                f"- **Costos directos totales**: {_fmt_clp(estimate.direct_costs_clp, 'Total costos directos')}",
                f"- **Capital de trabajo máximo requerido**: {_fmt_clp(estimate.max_working_capital_clp, 'Capital de trabajo requerido')}",
                f"- **Retención / IVA estimado**: "
                + (
                    _fmt_clp(estimate.retention_amount_clp, "Retención")
                    if estimate.retention_amount_clp is not None
                    else _fmt_clp(estimate.vat_amount_clp, "IVA")
                ),
                f"- **Ingreso líquido esperado**: {_fmt_clp(estimate.net_cash_received_clp, 'Ingreso líquido esperado')}",
                f"- **Utilidad estimada**: {_fmt_clp(estimate.estimated_profit_clp, 'Utilidad neta estimada')}",
                f"- **Ingreso efectivo por hora**: {_fmt_clp(estimate.effective_hourly_income_clp, 'Ingreso efectivo por hora')}",
                f"- **Días estimados de pago**: {estimate.payment_days_estimated or _pending('Plazo estimado de pago en días')}",
                "",
            ]
        )

    if score is not None:
        lines.extend(
            [
                "## 5. Evaluación de Viabilidad Financiera (Sistema)",
                "",
                f"- **Estado de capital**: {score.capital_status.upper()} (Elegible capital cero: {'Sí' if score.capital_zero_eligible else 'No'})",
                f"- **Resumen de análisis**: {score.explanation_summary or _pending('Observaciones financieras')}",
                "",
            ]
        )
    return lines


def _build_carta_presentacion(
    profile: UserProfile | None,
    opp: Opportunity | None,
    submission: Submission | None,
) -> list[str]:
    buyer = opp.buyer_name if (opp and opp.buyer_name) else _pending("Nombre del organismo comprador")
    code = opp.external_code if opp else _pending("Código del proceso")
    title = opp.title if opp else (submission.title if submission else _pending("Nombre del proceso"))
    city = profile.commune if profile else _pending("Ciudad")
    today_str = datetime.now(_CHILE_TZ).strftime("%d/%m/%Y")

    lines = [
        f"{city}, {today_str}",
        "",
        f"**Señores:** {buyer}",
        f"**Atención:** Unidad de Abastecimiento / Compras Públicas",
        f"**Referencia:** Proceso `{code}` — {title}",
        "",
        "De mi consideración:",
        "",
    ]

    if profile:
        skill_names = [s.name for s in profile.skills if s.is_active][:6]
        skills_text = ", ".join(skill_names) if skill_names else _pending("Principales especialidades del oferente")
        lines.append(
            f"Junto con saludar cordialmente, presento ante ustedes la postulación correspondiente al proceso "
            f"`{code}` (**{title}**), en calidad de {profile.profession} con {profile.years_experience} años de "
            f"experiencia declarada, con base operativa en la comuna de {profile.commune}, Región {profile.region_name}."
        )
        lines.append("")
        lines.append(
            f"De acuerdo con la información registrada en nuestro perfil comercial, cuento con competencias activas en "
            f"{skills_text}, disponibilidad semanal de {profile.weekly_available_hours} horas y "
            f"{'habilitación vigente en Mercado Público' if profile.is_mp_habil else _pending('Regularizar habilidad en Mercado Público')}."
        )
    else:
        lines.append(
            f"Junto con saludar cordialmente, presento la postulación al proceso `{code}` (**{title}**). "
            f"{_pending('Completar perfil del oferente con profesión, experiencia y competencias reales')}"
        )

    lines.extend(
        [
            "",
            "## Antecedentes del Suscriptor",
            "",
            f"- **Nombre completo / Razón social**: {_pending('Nombre legal completo o razón social')}",
            f"- **RUT**: {_pending('RUT del oferente')}",
            f"- **Domicilio completo**: {_pending('Dirección comercial completa')}",
            f"- **Correo electrónico**: {_pending('Correo electrónico oficial')}",
            f"- **Teléfono**: {_pending('Teléfono de contacto')}",
            f"- **Experiencia / referencias verificables**: {_pending('Adjuntar respaldo de experiencia solo si corresponde y es verificable')}",
            "",
            "Sin otro particular, queda atento a sus consultas y requerimientos.",
            "",
            f"Atentamente,",
            "",
            f"**{_pending('Firma y nombre completo del oferente')}**",
            f"RUT: {_pending('RUT del oferente')}",
            "",
        ]
    )
    return lines


def _build_plan_trabajo(
    profile: UserProfile | None,
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    score: OpportunityScore | None,
    findings: list[DocumentFinding],
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    skill_lines, resource_lines = _format_skills_and_resources(profile)

    hours_est = (
        f"{estimate.estimated_hours:g} horas"
        if (estimate and estimate.estimated_hours is not None)
        else (
            f"{score.estimated_hours_likely:g} horas"
            if (score and score.estimated_hours_likely is not None)
            else _pending("Total de horas estimadas de ejecución")
        )
    )
    weekly_hrs = f"{profile.weekly_available_hours} hrs/semana" if profile else _pending("Disponibilidad semanal")

    lines.extend(
        [
            "## 2. Objetivo y Alcance Operativo",
            "",
            f"- **Objetivo**: {(opp.title if opp else (submission.title if submission else _pending('Objetivo del servicio/entrega')))}",
            f"- **Descripción base**: {(opp.description.strip() if (opp and opp.description) else _pending('Detalle de requerimientos de las bases'))}",
            f"- **Capacidad de dedicación**: {weekly_hrs} (estimado total del proyecto: {hours_est})",
            "",
            "## 3. Fases de Trabajo Propuestas",
            "",
            "1. **Fase 1 — Levantamiento y validación de requisitos**: Revisión formal de bases, coordinación inicial con contraparte técnica ("
            + _pending("Nombre de contraparte técnica")
            + ") y confirmación de accesos o especificaciones.",
            "2. **Fase 2 — Ejecución técnica / preparación de entregables**: Desarrollo o prestación conforme a los ítems solicitados:",
        ]
    )
    if opp and opp.items:
        for item in opp.items:
            qty = f"{item.quantity:g}" if item.quantity is not None else _pending("cant.")
            lines.append(f"   - Ítem `{item.name}` ({qty} {item.unit_of_measure or 'u.'})")
    else:
        lines.append(f"   - {_pending('Detallar entregables específicos por ítem')}")
    lines.extend(
        [
            "3. **Fase 3 — Pruebas, entrega y recepción conforme**: Validación con el organismo comprador y emisión de documento tributario.",
            "",
            "## 4. Recursos y Capacidades Asignadas (Reales)",
            "",
            "### Habilidades del Perfil",
            *skill_lines,
            "",
            "### Equipamiento Disponible",
            *resource_lines,
            "",
        ]
    )
    lines.extend(_findings_section(findings, heading_num=5))
    return lines


def _build_cronograma(
    profile: UserProfile | None,
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    lines.extend(
        [
            "## 2. Hitos del Proceso de Compra (Fechas Oficiales)",
            "",
            "| Hito | Fecha / Hora |",
            "| --- | --- |",
            f"| Publicación | {_fmt_dt(opp.published_at if opp else None, 'Fecha de publicación')} |",
            f"| Inicio de preguntas | {_fmt_dt(opp.questions_start_at if opp else None, 'Inicio período de consultas')} |",
            f"| Cierre de preguntas | {_fmt_dt(opp.questions_end_at if opp else None, 'Cierre período de consultas')} |",
            f"| Publicación de respuestas | {_fmt_dt(opp.answers_at if opp else None, 'Fecha de respuestas del organismo')} |",
            f"| Cierre de recepción de ofertas | {_fmt_dt((opp.closing_at if opp else (submission.deadline_at if submission else None)), 'Fecha de cierre de ofertas')} |",
            "",
            "## 3. Planificación Tentativa de Ejecución",
            "",
            f"- **Plazo máximo informado en ficha**: "
            + (f"{opp.delivery_days} días" if (opp and opp.delivery_days is not None) else _pending("Plazo de entrega / vigencia contractual en días")),
            f"- **Disponibilidad semanal del oferente**: {f'{profile.weekly_available_hours} horas/semana' if profile else _pending('Horas semanales disponibles')}",
            f"- **Esfuerzo estimado**: "
            + (f"{estimate.estimated_hours:g} horas" if (estimate and estimate.estimated_hours is not None) else _pending("Horas totales estimadas")),
            "",
            "| Etapa | Responsable | Duración / Hito | Entregable |",
            "| --- | --- | --- | --- |",
            f"| Inicio y coordinación | {profile.display_name if profile else _pending('Oferente')} | {_pending('Día 1 - fecha inicio')} | Acta o confirmación de inicio |",
            f"| Desarrollo / Ejecución | {profile.display_name if profile else _pending('Oferente')} | {_pending('Días intermedios según plazo')} | Avance de ítems solicitados |",
            f"| Entrega y cierre | {profile.display_name if profile else _pending('Oferente')} | {(f'Hasta día {opp.delivery_days}' if (opp and opp.delivery_days is not None) else _pending('Fecha de entrega final'))} | Recepción conforme y documento tributario |",
            "",
        ]
    )
    return lines


def _build_metodologia(
    profile: UserProfile | None,
    opp: Opportunity | None,
    score: OpportunityScore | None,
    findings: list[DocumentFinding],
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    skill_lines, resource_lines = _format_skills_and_resources(profile)

    acq_type = score.acquisition_type if score else "desconocido"
    modality = score.modality if score else "desconocido"
    category = score.primary_category if score else None

    lines.extend(
        [
            "## 2. Enfoque Metodológico",
            "",
            f"- **Tipo de requerimiento detectado**: `{acq_type}`" + (f" (categoría principal: `{category}`)" if category else ""),
            f"- **Modalidad de prestación**: {modality if modality != 'desconocido' else _pending('Definir modalidad presencial/remota/mixta según bases')}",
            f"- **Ejecución**: {'Individual directa por el titular del perfil' if (profile and profile.prefers_individual_execution) else _pending('Definir roles del equipo ejecutor')}",
            "",
            "### Principios de Trabajo",
            "1. **Trazabilidad con bases**: Cada entregable se vincula directamente con los ítems y especificaciones del proceso.",
            "2. **Comunicación con contraparte**: Coordinación formal con " + _pending("Contraparte técnica designada por el organismo") + ".",
            "3. **Control de calidad y respaldo**: Validación funcional previa a la entrega y respaldo documental de recepción conforme.",
            "",
            "## 3. Soporte Técnico y Recursos Aplicados",
            "",
            "### Competencias del Oferente",
            *skill_lines,
            "",
            "### Infraestructura y Herramientas Disponibles",
            *resource_lines,
            "",
        ]
    )
    if findings:
        lines.extend(_findings_section(findings, heading_num=4))
    return lines


def _build_checklist_antecedentes(
    profile: UserProfile | None,
    opp: Opportunity | None,
    score: OpportunityScore | None,
    findings: list[DocumentFinding],
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    lines.extend(["## 2. Checklist Administrativo y Tributario del Oferente", ""])

    if profile:
        lines.extend(
            [
                f"- [{'x' if profile.is_mp_registered else ' '}] Inscripción vigente en Mercado Público ({'Registrado' if profile.is_mp_registered else 'No registrado'})",
                f"- [{'x' if profile.is_mp_habil else ' '}] Estado Hábil en Registro de Proveedores ({'Hábil' if profile.is_mp_habil else 'Por regularizar'})",
                f"- [ ] Verificar vigencia acreditación Mercado Público: "
                + (profile.mp_accreditation_valid_until.strftime("%d/%m/%Y") if profile.mp_accreditation_valid_until else _pending("Fecha de vigencia acreditación")),
                f"- [ ] Confirmar RUT del oferente para anexos/formularios: {_pending('RUT del oferente')}",
                f"- [ ] Confirmar compatibilidad tributaria ({_TAX_REGIME_LABELS.get(profile.tax_regime, profile.tax_regime)}) con exigencia de bases",
                f"- [ ] Adjuntar certificado de antecedentes / declaraciones juradas exigidas ({_pending('Revisar anexos administrativos de las bases')})",
            ]
        )
    else:
        lines.append(f"- [ ] {_pending('Completar configuración del perfil comercial y tributario')}")
    lines.append("")

    lines.extend(["## 3. Checklist Derivado de Bases y Hallazgos Documentales", ""])
    if findings:
        for f in findings:
            lines.append(f"- [ ] **[{f.severity.upper()}] {f.finding_type}** (Pág. {f.page_number}): {f.snippet}")
    else:
        lines.append(f"- [ ] {_pending('Subir o revisar bases/adjuntos para detectar requisitos obligatorios (garantías, multas, experiencia)')}")
    lines.append("")

    if score:
        blockers = _safe_json_list(score.blockers_json)
        warnings = _safe_json_list(score.warnings_json)
        if blockers or warnings:
            lines.extend(["## 4. Alertas de Elegibilidad y Capital", ""])
            for b in blockers:
                lines.append(f"- [ ] **[BLOQUEADOR]** {b}")
            for w in warnings:
                lines.append(f"- [ ] **[ADVERTENCIA]** {w}")
            lines.append("")

    if submission:
        existing_checklist = _safe_json_list(submission.checklist_json)
        if existing_checklist:
            lines.extend(["## 5. Ítems del Checklist de Postulación", ""])
            for item in existing_checklist:
                if isinstance(item, dict):
                    label = item.get("label") or item.get("title") or str(item)
                    done = bool(item.get("done") or item.get("completed"))
                    lines.append(f"- [{'x' if done else ' '}] {label}")
            lines.append("")
    return lines


def _build_consultas_organismo(
    profile: UserProfile | None,
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    findings: list[DocumentFinding],
    submission: Submission | None,
) -> list[str]:
    lines = _opportunity_header_section(opp, submission)
    q_end = _fmt_dt(opp.questions_end_at if opp else None, "Fecha límite para enviar consultas en el portal")
    lines.extend(
        [
            "## 2. Ventana Oficial de Consultas",
            "",
            f"- **Fecha límite de preguntas**: {q_end}",
            "",
            "## 3. Borrador de Consultas Sugeridas para el Foro",
            "",
        ]
    )

    questions: list[str] = []
    if opp is None:
        questions.append(
            f"1. {_pending('Indicar código y nombre del proceso para redactar consultas específicas sobre las bases')}"
        )
    else:
        if opp.budget_visible is False or (opp.budget_amount_clp is None and opp.budget_amount is None):
            questions.append(
                "1. **Presupuesto disponible / referencial**: ¿Podría el organismo confirmar el presupuesto máximo disponible para este proceso y si dicho monto incluye o no impuestos (IVA / retención de honorarios)?"
            )
        elif estimate is None or estimate.budget_includes_tax is None:
            questions.append(
                "1. **Tratamiento tributario del presupuesto**: ¿El presupuesto publicado considera monto bruto con impuestos incluidos (IVA o retención de boleta de honorarios) o monto neto?"
            )

        if profile and profile.can_issue_boleta_honorarios and not profile.can_issue_factura:
            questions.append(
                f"{len(questions) + 1}. **Documento tributario aceptado**: Se solicita confirmar si el organismo acepta la emisión de Boleta de Honorarios Electrónica de Segunda Categoría por parte de Persona Natural, o si exige obligatoriamente Factura Electrónica."
            )

        if opp.delivery_days is None or not opp.delivery_address:
            questions.append(
                f"{len(questions) + 1}. **Plazo y modalidad de entrega**: ¿Podría precisar el plazo máximo de entrega/ejecución en días hábiles o corridos y si la prestación puede realizarse de manera remota o requiere presencialidad en {opp.commune or 'dependencias del organismo'}?"
            )

        if not opp.description or len(opp.description.strip()) < 40:
            questions.append(
                f"{len(questions) + 1}. **Especificaciones técnicas**: Dado que la descripción resumida es breve, ¿existen especificaciones técnicas adicionales, formatos obligatorios o criterios de aceptación específicos no publicados en la ficha?"
            )

    for f in findings:
        if f.severity in ("blocker", "warning"):
            questions.append(
                f"{len(questions) + 1}. **Aclaración sobre requisito detectado ({f.finding_type}, Pág. {f.page_number})**: Respecto al texto \"{f.snippet[:160]}\", se solicita aclarar su alcance exacto y forma de acreditación."
            )

    questions.append(
        f"{len(questions) + 1}. {_pending('Agregar preguntas adicionales tras revisión manual completa de bases y anexos')}"
    )
    lines.extend(questions)
    lines.append("")
    return lines


def _build_deterministic_markdown(
    *,
    draft_type: str,
    title: str,
    profile: UserProfile | None,
    opp: Opportunity | None,
    estimate: FinancialEstimate | None,
    score: OpportunityScore | None,
    findings: list[DocumentFinding],
    submission: Submission | None,
) -> str:
    type_label = DRAFT_TYPE_LABELS.get(draft_type, draft_type)
    header = [
        f"# {title}",
        "",
        f"> **Tipo de documento:** {type_label}",
        "> **AVISO IMPORTANTE (REVISIÓN HUMANA OBLIGATORIA):** Este borrador fue generado con datos reales almacenados en OportunIA. No inventa experiencia, clientes, certificaciones ni montos. Complete y verifique todos los campos marcados como `[PENDIENTE DE COMPLETAR: ...]` antes de presentar su oferta en Mercado Público.",
        "",
    ]

    if draft_type == "propuesta_tecnica":
        body = _build_propuesta_tecnica(profile, opp, estimate, score, findings, submission)
    elif draft_type == "cotizacion":
        body = _build_cotizacion(profile, opp, estimate, findings, submission)
    elif draft_type == "propuesta_economica":
        body = _build_propuesta_economica(profile, opp, estimate, score, submission)
    elif draft_type == "carta_presentacion":
        body = _build_carta_presentacion(profile, opp, submission)
    elif draft_type == "plan_trabajo":
        body = _build_plan_trabajo(profile, opp, estimate, score, findings, submission)
    elif draft_type == "cronograma":
        body = _build_cronograma(profile, opp, estimate, submission)
    elif draft_type == "metodologia":
        body = _build_metodologia(profile, opp, score, findings, submission)
    elif draft_type == "checklist_antecedentes":
        body = _build_checklist_antecedentes(profile, opp, score, findings, submission)
    elif draft_type == "consultas_organismo":
        body = _build_consultas_organismo(profile, opp, estimate, findings, submission)
    else:
        raise ValueError(f"Tipo de borrador no soportado: {draft_type}")

    markdown = "\n".join(header + body).strip() + "\n"
    return markdown


def _resolve_ai_runtime_settings(db: Session) -> tuple[bool, str, str]:
    settings = get_settings()
    ai_enabled = bool(settings.ai_enabled)
    base_url = settings.ollama_base_url
    model_name = settings.ollama_model.strip()

    row_enabled = db.get(AppSetting, "ai_enabled")
    if row_enabled is not None:
        try:
            ai_enabled = bool(json.loads(row_enabled.value_json))
        except ValueError:
            ai_enabled = row_enabled.value_json.strip().lower() == "true"

    row_url = db.get(AppSetting, "ollama_base_url")
    if row_url is not None:
        try:
            parsed_url = json.loads(row_url.value_json)
            if isinstance(parsed_url, str) and parsed_url.strip():
                base_url = parsed_url.strip()
        except ValueError:
            if row_url.value_json.strip():
                base_url = row_url.value_json.strip()

    row_model = db.get(AppSetting, "ollama_model")
    if row_model is not None:
        try:
            parsed_model = json.loads(row_model.value_json)
            if isinstance(parsed_model, str):
                model_name = parsed_model.strip()
        except ValueError:
            model_name = row_model.value_json.strip()

    return ai_enabled, base_url, model_name


def _try_enrich_with_ollama(
    db: Session,
    deterministic_md: str,
    draft_type: str,
    incomplete_fields: list[str],
) -> tuple[str, str, str | None]:
    ai_enabled, base_url, model_name = _resolve_ai_runtime_settings(db)
    if not ai_enabled or not model_name:
        return deterministic_md, "deterministic", None

    url = f"{base_url.rstrip('/')}/api/generate"
    prompt = (
        "Eres un asistente de redacción para postulaciones en Mercado Público Chile (español de Chile).\n"
        "Mejora únicamente la redacción y fluidez profesional del siguiente borrador Markdown.\n"
        "REGLAS ESTRICTAS:\n"
        "1. NO inventes experiencia previa, clientes, proyectos, títulos, certificaciones, RUT, montos ni personal.\n"
        "2. Conserva exactamente todos los datos numéricos, fechas, códigos y hechos reales del borrador.\n"
        "3. Conserva intactos todos los marcadores [PENDIENTE DE COMPLETAR: ...].\n"
        "4. Devuelve únicamente el documento Markdown mejorado, sin comentarios extra.\n\n"
        f"Tipo de documento: {DRAFT_TYPE_LABELS.get(draft_type, draft_type)}\n\n"
        f"{deterministic_md}"
    )
    try:
        resp = httpx.post(
            url,
            json={"model": model_name, "prompt": prompt, "stream": False},
            timeout=90.0,
        )
        resp.raise_for_status()
        data = resp.json()
        candidate = (data.get("response") or "").strip()
        if not candidate or len(candidate) < 80:
            return deterministic_md, "deterministic", None

        # Garantiza que no se perdieron los marcadores pendientes críticos
        if incomplete_fields and not extract_incomplete_fields(candidate):
            missing_block = "\n".join(f"- {_pending(f)}" for f in incomplete_fields)
            candidate = f"{candidate}\n\n## Campos Pendientes por Completar\n\n{missing_block}\n"

        return candidate + ("\n" if not candidate.endswith("\n") else ""), "ollama", model_name
    except Exception as exc:
        logger.warning("Fallback automático a generador determinista (Ollama no disponible): %s", exc)
        return deterministic_md, "deterministic", None


def generate_proposal_draft(
    db: Session,
    *,
    opportunity_id: int | None = None,
    submission_id: int | None = None,
    draft_type: str,
    title: str | None = None,
    use_ai: bool = False,
) -> GeneratedProposal:
    """Genera un borrador de propuesta estructurado con datos reales y sin alucinaciones."""
    if draft_type not in PROPOSAL_DRAFT_TYPES:
        raise ValueError(
            f"Tipo de borrador inválido '{draft_type}'. Valores permitidos: {', '.join(PROPOSAL_DRAFT_TYPES)}"
        )

    submission: Submission | None = None
    if submission_id is not None:
        submission = db.get(Submission, submission_id)
        if submission is None:
            raise LookupError("Postulación no encontrada.")
        if opportunity_id is None and submission.opportunity_id is not None:
            opportunity_id = submission.opportunity_id

    opp: Opportunity | None = None
    if opportunity_id is not None:
        opp = db.get(Opportunity, opportunity_id)
        if opp is None:
            raise LookupError("Oportunidad no encontrada.")

    profile = db.scalar(select(UserProfile).order_by(UserProfile.id.asc()).limit(1))
    estimate = (
        db.scalar(select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id))
        if opp is not None
        else None
    )
    score = (
        db.scalar(select(OpportunityScore).where(OpportunityScore.opportunity_id == opp.id))
        if opp is not None
        else None
    )
    findings = (
        list(
            db.scalars(
                select(DocumentFinding)
                .where(DocumentFinding.opportunity_id == opp.id)
                .order_by(DocumentFinding.page_number.asc(), desc(DocumentFinding.id))
            ).all()
        )
        if opp is not None
        else []
    )

    type_label = DRAFT_TYPE_LABELS.get(draft_type, draft_type)
    resolved_title = (title or "").strip()
    if not resolved_title:
        if opp is not None:
            resolved_title = f"{type_label} — {opp.external_code}: {opp.title}"[:300]
        elif submission is not None:
            resolved_title = f"{type_label} — {submission.title}"[:300]
        else:
            resolved_title = f"{type_label} — Borrador Base"

    deterministic_md = _build_deterministic_markdown(
        draft_type=draft_type,
        title=resolved_title,
        profile=profile,
        opp=opp,
        estimate=estimate,
        score=score,
        findings=findings,
        submission=submission,
    )
    incomplete_fields = extract_incomplete_fields(deterministic_md)

    final_md = deterministic_md
    generation_mode = "deterministic"
    model_name: str | None = None
    if use_ai:
        final_md, generation_mode, model_name = _try_enrich_with_ollama(
            db, deterministic_md, draft_type, incomplete_fields
        )
        incomplete_fields = extract_incomplete_fields(final_md)

    return GeneratedProposal(
        title=resolved_title,
        draft_type=draft_type,
        content_markdown=final_md,
        incomplete_fields=incomplete_fields,
        generation_mode=generation_mode,
        model_name=model_name,
    )
