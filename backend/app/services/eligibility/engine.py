from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.models.opportunity import Opportunity
from app.models.profile import UserProfile
from app.services.classification.classifier import (
    ClassificationResult,
    EvidenceRecord,
    _extract_snippet,
    _is_negated_at,
    normalize_spanish,
)

# Patrones de requisitos tributarios, jurídicos, técnicos y operativos
_BOLETA_HONORARIOS_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"boletas?\s+de\s+honorarios|"
    r"aceptan?\s+(?:boletas?\s+de\s+)?honorarios|"
    r"pago\s+(?:con|mediante|via)\s+(?:boleta\s+de\s+)?honorarios|"
    r"emision\s+de\s+boleta\s+de\s+honorarios|"
    r"honorarios\s+electronicos?"
    r")(?![a-z0-9])"
)
_BOTH_DOCS_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"boleta\s+(?:de\s+honorarios\s+)?o\s+factura|"
    r"factura\s+o\s+boleta(?:\s+de\s+honorarios)?|"
    r"boleta\s*/\s*factura|factura\s*/\s*boleta"
    r")(?![a-z0-9])"
)
_FACTURA_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"facturas?\s+electronicas?|"
    r"facturacion\s+electronica|"
    r"solo\s+factura|"
    r"exige\s+factura|"
    r"requiere\s+factura|"
    r"debera\s+emitir\s+factura|"
    r"pago\s+(?:contra|con)\s+factura|"
    r"emision\s+de\s+factura|"
    r"factura\s+afecta|"
    r"factura\s+exenta|"
    r"facturas?"
    r")(?![a-z0-9])"
)
_PRIMERA_CAT_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"primera\s+categoria|1ra\s+categoria|1a\s+categoria|"
    r"inicio\s+de\s+actividades\s+en\s+primera"
    r")(?![a-z0-9])"
)
_PERSONA_JURIDICA_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"personas?\s+juridicas?|"
    r"empresas?\s+constituidas?|"
    r"solo\s+empresas|"
    r"sociedad\s+por\s+acciones|"
    r"sociedad\s+limitada|"
    r"e\.?i\.?r\.?l\.?|"
    r"ltda\.?|"
    r"s\.?p\.?a\.?"
    r")(?![a-z0-9])"
)
_CERTIFICACION_STRONG_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"otec|sence|registro\s+sence|"
    r"distribuidor\s+autorizado|partner\s+autorizado|representante\s+oficial|"
    r"iso\s*9001|iso\s*27001|certificacion\s+oficial|certificado\s+sec"
    r")(?![a-z0-9])"
)
_CERTIFICACION_GENERIC_RE = re.compile(
    r"(?<![a-z0-9])certificacion(?:es)?(?:\s+(?:del\s+proveedor|tecnica|vigente))?(?![a-z0-9])"
)
_CERTIFICACION_NETWORK_CABLE_RE = re.compile(
    r"(?<![a-z0-9])certificacion\s+de\s+puntos\s+de\s+red(?![a-z0-9])"
)
_EXPERIENCE_YEARS_RE = re.compile(
    r"(?<![a-z0-9])(\d+)\s+anos?\s+de\s+experiencia(?![a-z0-9])"
)
_EXPERIENCE_GENERIC_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"experiencia\s+(?:minima|comprobable|acreditable|previa|demostrable)|"
    r"cartas?\s+de\s+experiencia|"
    r"certificados?\s+de\s+experiencia"
    r")(?![a-z0-9])"
)
_FINANCING_STRONG_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"boleta\s+de\s+garantia|"
    r"garantia\s+de\s+(?:seriedad|fiel\s+cumplimiento)|"
    r"seriedad\s+de\s+la\s+oferta|"
    r"fiel\s+cumplimiento\s+del\s+contrato|"
    r"entrega\s+inmediata|"
    r"stock\s+(?:disponible|inmediato)"
    r")(?![a-z0-9])"
)
_VISITA_TERRENO_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"visita\s+(?:a\s+)?terreno|visita\s+tecnica(?:\s+obligatoria)?|visita\s+obligatoria"
    r")(?![a-z0-9])"
)
_TEAM_STRONG_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"cuadrilla|equipo\s+multidisciplinario|"
    r"(?:2|3|4|5|dos|tres|cuatro|cinco|varios|multiples)\s+profesionales|"
    r"equipo\s+de\s+profesionales"
    r")(?![a-z0-9])"
)
_TEAM_GENERIC_RE = re.compile(
    r"(?<![a-z0-9])(?:equipo\s+de\s+trabajo|personal\s+tecnico|jefe\s+de\s+proyecto)(?![a-z0-9])"
)
_TOOLS_CUE_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"herramientas?\s+especializadas?|"
    r"herramientas?\s+propias?|"
    r"certificador\s+de\s+red|"
    r"escalera\s+telescopica|taladro|ponchadora|crimpeadora"
    r")(?![a-z0-9])"
)

_SII_CATEGORY_MAP: dict[str, set[str]] = {
    "desarrollo_software": {"620100", "620200"},
    "desarrollo_web": {"620100", "620200"},
    "problemas_software": {"620100", "620200"},
    "automatizacion_ia": {"620100", "620200"},
    "analisis_datos": {"620100", "620200", "960909"},
    "capacitacion": {"855000", "854909"},
    "soporte_reparacion": {"620100", "620200", "951100", "960909"},
    "redes": {"620200", "432100", "960909"},
    "camaras": {"432100", "802000", "960909"},
}


@dataclass
class EligibilityResult:
    eligibility_status: str = "informacion_insuficiente"
    has_hard_blocker: bool = False
    flags: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    admin_tax_score: float = 0.0  # 0..20
    individual_score: float = 10.0  # 0..10
    accepts_boleta_honorarios: bool = False
    requires_factura: bool = False
    requires_first_category: bool = False
    requires_tools: bool = False
    has_visita_terreno: bool = False
    evidence: list[EvidenceRecord] = field(default_factory=list)


def _find_non_negated(pattern: re.Pattern[str], fields: list[tuple[str, str]]) -> tuple[str, re.Match[str], str] | None:
    for field_name, text in fields:
        for m in pattern.finditer(text):
            if not _is_negated_at(text, m.start(), m.end()):
                return field_name, m, text
    return None


def _check_tools_availability(
    profile: UserProfile,
    classification: ClassificationResult,
    fields: list[tuple[str, str]],
) -> tuple[bool, str | None]:
    """Verifica disponibilidad de herramientas según categoría y UserResource."""
    slugs = set(classification.category_slugs)
    tools_cue = _find_non_negated(_TOOLS_CUE_RE, fields)

    tool_resources = [
        r for r in (profile.resources or []) if (r.resource_type or "").lower() == "herramienta"
    ]

    def _has_unavailable_matching(keywords: tuple[str, ...]) -> bool:
        matched_res = [
            r for r in tool_resources if any(kw in normalize_spanish(r.name) for kw in keywords)
        ]
        if matched_res:
            return not any(r.is_available for r in matched_res)
        return False

    if "camaras" in slugs:
        if _has_unavailable_matching(("camara", "cctv")) or (
            tools_cue is not None and not any("camara" in normalize_spanish(r.name) and r.is_available for r in tool_resources)
        ):
            return True, "Requiere herramientas especializadas para instalación de cámaras/CCTV no disponibles en el perfil."

    if "redes" in slugs:
        if _has_unavailable_matching(("redes", "cableado")) or (
            tools_cue is not None and not any("redes" in normalize_spanish(r.name) and r.is_available for r in tool_resources)
        ):
            return True, "Requiere herramientas propias para redes/cableado no disponibles en el perfil."

    if tools_cue is not None and not any(r.is_available for r in tool_resources):
        return True, "El requerimiento solicita herramientas especializadas no registradas como disponibles."

    return False, None


def evaluate_eligibility(
    opp: Opportunity,
    profile: UserProfile,
    classification: ClassificationResult,
) -> EligibilityResult:
    """Evalúa elegibilidad comercial, tributaria y operativa dinámicamente contra UserProfile."""
    res = EligibilityResult()
    flags: list[str] = []
    blockers: list[str] = []
    warnings: list[str] = []
    evidence: list[EvidenceRecord] = []

    norm_title = normalize_spanish(opp.title or "")
    norm_desc = normalize_spanish(opp.description or "")
    norm_items = normalize_spanish(
        " | ".join(
            " ".join(p for p in (it.name, it.description, it.category_name) if p)
            for it in (opp.items or [])
        )
    )
    fields: list[tuple[str, str]] = []
    if norm_title:
        fields.append(("title", norm_title))
    if norm_desc:
        fields.append(("description", norm_desc))
    if norm_items:
        fields.append(("items", norm_items))

    # 1. Estado del proveedor en Mercado Público
    if not profile.is_mp_registered or not profile.is_mp_habil:
        flags.append("proveedor_no_habil")
        blockers.append("El perfil indica proveedor no inscrito o no hábil en Mercado Público.")
        evidence.append(
            EvidenceRecord(
                evidence_type="eligibility",
                source_field="metadata",
                snippet="Proveedor no inscrito o no hábil en perfil.",
                rule_code="mp_not_habil",
                impact="blocker",
            )
        )
        res.has_hard_blocker = True
        res.eligibility_status = "incompatible"
        res.flags = flags
        res.blockers = blockers
        res.warnings = warnings
        res.admin_tax_score = 0.0
        res.individual_score = 0.0
        res.evidence = evidence
        return res

    candidate_statuses: list[str] = []
    admin_score = 20.0
    individual_score = 10.0

    # 2. Regla Compra Ágil: 1° llamado EMT vs 2° llamado abierto vs desconocido
    if opp.mechanism == "compra_agil":
        if opp.call_number == 1:
            if not profile.has_emt_classification:
                flags.append("compra_agil_primer_llamado_emt")
                blockers.append(
                    "Compra Ágil en 1° llamado exclusivo para Empresas de Menor Tamaño (EMT) y el perfil no posee sello EMT."
                )
                evidence.append(
                    EvidenceRecord(
                        evidence_type="eligibility",
                        source_field="metadata",
                        snippet="call_number=1 (1° llamado EMT) y has_emt_classification=False",
                        rule_code="compra_agil_call_1_requires_emt",
                        impact="blocker",
                    )
                )
                res.has_hard_blocker = True
                candidate_statuses.append("requiere_emt")
                admin_score -= 15.0
            else:
                flags.append("compra_agil_primer_llamado_emt_cubierto")
                evidence.append(
                    EvidenceRecord(
                        evidence_type="eligibility",
                        source_field="metadata",
                        snippet="call_number=1 cubierto por sello EMT del perfil.",
                        rule_code="compra_agil_call_1_covered",
                        impact="positive",
                    )
                )
        elif opp.call_number == 2:
            flags.append("compra_agil_segundo_llamado_abierto")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field="metadata",
                    snippet="Compra Ágil 2° llamado abierto a todo proveedor hábil.",
                    rule_code="compra_agil_call_2_open",
                    impact="positive",
                )
            )
        else:
            flags.append("llamado_desconocido")
            warnings.append("Llamado pendiente de verificación (1° EMT / 2° abierto)")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field="metadata",
                    snippet="call_number=None; no se infiere 2° llamado sin dato oficial.",
                    rule_code="call_number_unknown",
                    impact="warning",
                )
            )
            candidate_statuses.append("requiere_revision")
            admin_score -= 7.0

    # 3. Documento tributario: Boleta de honorarios vs Factura
    boleta_hit = _find_non_negated(_BOLETA_HONORARIOS_RE, fields)
    both_docs_hit = _find_non_negated(_BOTH_DOCS_RE, fields)
    factura_hit = _find_non_negated(_FACTURA_RE, fields)

    if boleta_hit or both_docs_hit:
        res.accepts_boleta_honorarios = True
        if profile.can_issue_boleta_honorarios:
            flags.append("acepta_boleta_honorarios")
            hit = boleta_hit or both_docs_hit
            assert hit is not None
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=hit[0],
                    snippet=_extract_snippet(hit[2], hit[1].start(), hit[1].end()),
                    rule_code="accepts_boleta_honorarios",
                    impact="positive",
                )
            )
        else:
            warnings.append("Acepta boleta de honorarios, pero el perfil actual no emite boleta de honorarios.")

    if factura_hit and not both_docs_hit and not boleta_hit:
        res.requires_factura = True
        if not profile.can_issue_factura:
            flags.append("requiere_factura")
            blockers.append("Exige emisión de factura electrónica y el perfil actual no emite factura.")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=factura_hit[0],
                    snippet=_extract_snippet(factura_hit[2], factura_hit[1].start(), factura_hit[1].end()),
                    rule_code="requires_factura",
                    impact="blocker",
                )
            )
            res.has_hard_blocker = True
            candidate_statuses.append("requiere_factura")
            admin_score -= 15.0
        else:
            flags.append("factura_cubierta_por_perfil")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=factura_hit[0],
                    snippet=_extract_snippet(factura_hit[2], factura_hit[1].start(), factura_hit[1].end()),
                    rule_code="factura_covered",
                    impact="positive",
                )
            )
    elif not boleta_hit and not both_docs_hit:
        # Sin mención explícita de boleta ni factura en licitación o Compra Ágil 2° llamado (o desconocido)
        if not profile.can_issue_factura and (
            opp.mechanism == "licitacion" or (opp.mechanism == "compra_agil" and opp.call_number in (2, None))
        ):
            flags.append("pendiente_confirmar_honorarios")
            warnings.append("Falta confirmar aceptación de boleta de honorarios")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field="metadata",
                    snippet="No se menciona explícitamente aceptación de boleta de honorarios o factura.",
                    rule_code="honorarios_confirmation_pending",
                    impact="warning",
                )
            )
            candidate_statuses.append("requiere_revision")
            admin_score -= 4.0

    # 4. Primera categoría explícita o implícita por comercialización de mercadería
    primera_hit = _find_non_negated(_PRIMERA_CAT_RE, fields)
    if primera_hit:
        res.requires_first_category = True
        if not profile.has_first_category:
            flags.append("requiere_primera_categoria")
            blockers.append("Exige inicio de actividades en Primera Categoría.")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=primera_hit[0],
                    snippet=_extract_snippet(primera_hit[2], primera_hit[1].start(), primera_hit[1].end()),
                    rule_code="requires_first_category",
                    impact="blocker",
                )
            )
            res.has_hard_blocker = True
            candidate_statuses.append("requiere_primera_categoria")
            admin_score -= 14.0
        else:
            flags.append("primera_categoria_cubierta")
    elif classification.acquisition_type == "producto" and not profile.has_first_category:
        res.requires_first_category = True
        flags.append("requiere_primera_categoria")
        blockers.append(
            "Venta/comercialización de mercadería requiere Primera Categoría y facturación comercial."
        )
        evidence.append(
            EvidenceRecord(
                evidence_type="eligibility",
                source_field="metadata",
                snippet="Adquisición de producto sin Primera Categoría habilitada en el perfil.",
                rule_code="product_requires_first_category",
                impact="blocker",
            )
        )
        res.has_hard_blocker = True
        candidate_statuses.append("requiere_primera_categoria")
        admin_score -= 12.0

    # 5. Persona jurídica / Empresa constituida
    pj_hit = _find_non_negated(_PERSONA_JURIDICA_RE, fields)
    if pj_hit:
        if (profile.person_type or "").lower() == "persona_natural":
            flags.append("requiere_persona_juridica")
            blockers.append("Restringida a persona jurídica o empresa constituida (perfil actual: persona natural).")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=pj_hit[0],
                    snippet=_extract_snippet(pj_hit[2], pj_hit[1].start(), pj_hit[1].end()),
                    rule_code="requires_legal_entity",
                    impact="blocker",
                )
            )
            res.has_hard_blocker = True
            candidate_statuses.append("requiere_persona_juridica")
            admin_score -= 18.0
        else:
            flags.append("persona_juridica_cubierta")

    # 6. Certificaciones / OTEC / SENCE / Distribuidor autorizado
    cert_strong = _find_non_negated(_CERTIFICACION_STRONG_RE, fields)
    if cert_strong:
        flags.append("requiere_certificacion")
        blockers.append("Solicita certificación especial, OTEC/SENCE o distribuidor autorizado.")
        evidence.append(
            EvidenceRecord(
                evidence_type="eligibility",
                source_field=cert_strong[0],
                snippet=_extract_snippet(cert_strong[2], cert_strong[1].start(), cert_strong[1].end()),
                rule_code="requires_certification_strong",
                impact="blocker",
            )
        )
        res.has_hard_blocker = True
        candidate_statuses.append("requiere_certificacion")
        admin_score -= 12.0
    else:
        # Evitar confundir "certificacion de puntos de red" (herramienta) con certificación de empresa
        if not _find_non_negated(_CERTIFICACION_NETWORK_CABLE_RE, fields):
            cert_gen = _find_non_negated(_CERTIFICACION_GENERIC_RE, fields)
            if cert_gen:
                flags.append("posible_certificacion")
                warnings.append("Menciona certificación; verificar si es obligatoria o deseable en bases.")
                evidence.append(
                    EvidenceRecord(
                        evidence_type="eligibility",
                        source_field=cert_gen[0],
                        snippet=_extract_snippet(cert_gen[2], cert_gen[1].start(), cert_gen[1].end()),
                        rule_code="certification_review",
                        impact="warning",
                    )
                )
                candidate_statuses.append("requiere_revision")
                admin_score -= 3.0

    # 7. Experiencia acreditable
    exp_years_hit = _find_non_negated(_EXPERIENCE_YEARS_RE, fields)
    if exp_years_hit:
        req_years = int(exp_years_hit[1].group(1))
        if req_years > profile.years_experience:
            flags.append("requiere_experiencia")
            blockers.append(
                f"Exige {req_years} años de experiencia y el perfil registra {profile.years_experience} años."
            )
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=exp_years_hit[0],
                    snippet=_extract_snippet(exp_years_hit[2], exp_years_hit[1].start(), exp_years_hit[1].end()),
                    rule_code="insufficient_experience_years",
                    impact="blocker",
                )
            )
            res.has_hard_blocker = True
            candidate_statuses.append("requiere_experiencia")
            admin_score -= 10.0
        else:
            flags.append("experiencia_suficiente_validar_respaldos")
            warnings.append(
                f"Solicita {req_years} años de experiencia (cubierto por perfil; preparar cartas/respaldos)."
            )
    else:
        exp_gen = _find_non_negated(_EXPERIENCE_GENERIC_RE, fields)
        if exp_gen:
            flags.append("requiere_experiencia")
            warnings.append("Exige acreditar experiencia previa; revisar certificados o cartas solicitadas.")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=exp_gen[0],
                    snippet=_extract_snippet(exp_gen[2], exp_gen[1].start(), exp_gen[1].end()),
                    rule_code="experience_verification",
                    impact="warning",
                )
            )
            candidate_statuses.append("requiere_revision")
            admin_score -= 2.0

    # 8. Financiamiento / Garantías / Stock / Entrega inmediata
    fin_hit = _find_non_negated(_FINANCING_STRONG_RE, fields)
    if fin_hit:
        flags.append("requiere_financiamiento")
        if (profile.available_capital_clp or Decimal("0.00")) <= Decimal("0.00"):
            blockers.append(
                "Exige garantía económica, stock propio o entrega inmediata sin capital disponible ($0)."
            )
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=fin_hit[0],
                    snippet=_extract_snippet(fin_hit[2], fin_hit[1].start(), fin_hit[1].end()),
                    rule_code="requires_financing_zero_capital",
                    impact="blocker",
                )
            )
            res.has_hard_blocker = True
            candidate_statuses.append("requiere_financiamiento")
            admin_score -= 10.0
        else:
            warnings.append("Contempla entrega inmediata/garantía; validar flujo de caja contra capital disponible.")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=fin_hit[0],
                    snippet=_extract_snippet(fin_hit[2], fin_hit[1].start(), fin_hit[1].end()),
                    rule_code="financing_warning",
                    impact="warning",
                )
            )
            candidate_statuses.append("requiere_revision")

    # 9. Visita a terreno
    visita_hit = _find_non_negated(_VISITA_TERRENO_RE, fields)
    if visita_hit:
        res.has_visita_terreno = True
        flags.append("visita_terreno")
        warnings.append("Contempla visita a terreno; revisar fecha, asistencia obligatoria y costo de traslado.")
        evidence.append(
            EvidenceRecord(
                evidence_type="eligibility",
                source_field=visita_hit[0],
                snippet=_extract_snippet(visita_hit[2], visita_hit[1].start(), visita_hit[1].end()),
                rule_code="site_visit_required",
                impact="warning",
            )
        )
        admin_score -= 2.0
        individual_score -= 1.0

    # 10. Equipo de trabajo / Cuadrilla vs ejecución individual
    team_strong = _find_non_negated(_TEAM_STRONG_RE, fields)
    team_generic = _find_non_negated(_TEAM_GENERIC_RE, fields)
    if team_strong:
        flags.append("requiere_equipo")
        individual_score = 2.0
        if profile.prefers_individual_execution:
            blockers.append("Exige cuadrilla o múltiples profesionales (perfil configurado para ejecución individual).")
            evidence.append(
                EvidenceRecord(
                    evidence_type="eligibility",
                    source_field=team_strong[0],
                    snippet=_extract_snippet(team_strong[2], team_strong[1].start(), team_strong[1].end()),
                    rule_code="requires_team_strong",
                    impact="blocker",
                )
            )
            res.has_hard_blocker = True
            candidate_statuses.append("requiere_equipo")
        else:
            warnings.append("Requiere múltiples profesionales o cuadrilla.")
    elif team_generic:
        flags.append("posible_equipo_trabajo")
        individual_score = min(individual_score, 4.0)
        warnings.append("Menciona equipo de trabajo; verificar si admite postulante individual.")
        evidence.append(
            EvidenceRecord(
                evidence_type="eligibility",
                source_field=team_generic[0],
                snippet=_extract_snippet(team_generic[2], team_generic[1].start(), team_generic[1].end()),
                rule_code="team_review",
                impact="warning",
            )
        )
        candidate_statuses.append("requiere_revision")

    # 11. Verificación dinámica de herramientas en UserResource (Caso C)
    missing_tools, tools_msg = _check_tools_availability(profile, classification, fields)
    if missing_tools and tools_msg:
        res.requires_tools = True
        flags.append("requiere_herramientas")
        warnings.append(tools_msg)
        evidence.append(
            EvidenceRecord(
                evidence_type="eligibility",
                source_field="metadata",
                snippet=tools_msg[:390],
                rule_code="missing_required_tools",
                impact="warning",
            )
        )
        # No es imposible si las herramientas se arriendan o adquieren, pero no está lista sin revisión/herramientas
        candidate_statuses.append("requiere_herramientas")
        admin_score -= 4.0
        individual_score = min(individual_score, 7.0)

    # 12. Validación informativa contra TaxActivity del perfil
    active_sii_codes = {act.sii_code for act in (profile.tax_activities or []) if act.is_active}
    if classification.primary_category in _SII_CATEGORY_MAP and active_sii_codes:
        expected_codes = _SII_CATEGORY_MAP[classification.primary_category]
        if active_sii_codes.intersection(expected_codes):
            flags.append("actividad_sii_compatible")
        elif not profile.has_first_category:
            flags.append("revisar_giro_sii")
            warnings.append("Verificar compatibilidad del rubro con tus actividades SII registradas.")
            admin_score -= 2.0

    # Ajuste de ejecución individual según tipo de adquisición / modalidad
    if classification.acquisition_type == "mixto":
        individual_score = min(individual_score, 6.5)
    elif classification.acquisition_type == "producto":
        individual_score = min(individual_score, 5.5)
    if classification.modality == "presencial" and opp.region_code not in (None, profile.region_code):
        individual_score = min(individual_score, 5.0)

    # Información insuficiente si no hay descripción ni ítems y no se trajo detalle
    if not opp.detail_fetched and not (opp.description or "").strip() and not opp.items:
        flags.append("informacion_insuficiente")
        warnings.append("Detalle oficial aún no enriquecido; faltan descripción e ítems.")
        if not candidate_statuses:
            candidate_statuses.append("informacion_insuficiente")

    # Selección determinista del estado de elegibilidad por precedencia
    precedence = [
        "incompatible",
        "requiere_persona_juridica",
        "requiere_emt",
        "requiere_primera_categoria",
        "requiere_factura",
        "requiere_certificacion",
        "requiere_experiencia",
        "requiere_financiamiento",
        "requiere_equipo",
        "requiere_herramientas",
        "informacion_insuficiente",
        "requiere_revision",
    ]
    chosen_status = "compatible"
    for status_name in precedence:
        if status_name in candidate_statuses:
            chosen_status = status_name
            break

    res.eligibility_status = chosen_status
    res.flags = list(dict.fromkeys(flags))
    res.blockers = list(dict.fromkeys(blockers))
    res.warnings = list(dict.fromkeys(warnings))
    res.admin_tax_score = round(max(0.0, min(20.0, admin_score)), 2)
    res.individual_score = round(max(0.0, min(10.0, individual_score)), 2)
    res.evidence = evidence
    return res
