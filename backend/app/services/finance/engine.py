from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.intelligence import FinancialEstimate
from app.models.opportunity import Opportunity
from app.models.profile import AppSetting, UserProfile
from app.services.classification.classifier import (
    ClassificationResult,
    EvidenceRecord,
    normalize_spanish,
)
from app.services.eligibility.engine import EligibilityResult

SANTIAGO_TZ = ZoneInfo("America/Santiago")
_D0 = Decimal("0.00")
_Q = Decimal("0.01")
_VAT_RATE = Decimal("0.19")
_VAT_DIVISOR = Decimal("1.19")

DEFAULT_RETENTION_RATES: dict[str, str] = {
    "2026": "15.25",
    "2027": "16.00",
    "2028": "17.00",
}

_PURE_DIGITAL_CATEGORIES: frozenset[str] = frozenset(
    {
        "desarrollo_software",
        "desarrollo_web",
        "problemas_software",
        "automatizacion_ia",
        "analisis_datos",
        "capacitacion",
    }
)
_LICENSE_PURCHASE_RE = re.compile(
    r"(?<![a-z0-9])(?:provision|compra|adquisicion|suministro)\s+de\s+licencias?(?![a-z0-9])"
)


def _q(value: Decimal) -> Decimal:
    return value.quantize(_Q, rounding=ROUND_HALF_UP)


def _to_dec(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return _q(value)
    try:
        return _q(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        return None


def load_retention_rates(db: Session) -> dict[str, str]:
    row = db.get(AppSetting, "honorarios_retention_rates")
    if row is None:
        return dict(DEFAULT_RETENTION_RATES)
    try:
        parsed = json.loads(row.value_json)
        if isinstance(parsed, dict) and parsed:
            return {str(k): str(v) for k, v in parsed.items()}
    except ValueError:
        pass
    return dict(DEFAULT_RETENTION_RATES)


def resolve_retention_rate_pct(opp: Opportunity, retention_rates: dict[str, str]) -> Decimal:
    ref_dt = opp.published_at or opp.closing_at or datetime.now(SANTIAGO_TZ)
    target_year = ref_dt.year
    if str(target_year) in retention_rates:
        return _to_dec(retention_rates[str(target_year)]) or Decimal("15.25")

    numeric_years = sorted(
        (int(k), _to_dec(v))
        for k, v in retention_rates.items()
        if str(k).isdigit() and _to_dec(v) is not None
    )
    if not numeric_years:
        return Decimal("15.25")
    for yr, rate in reversed(numeric_years):
        if target_year >= yr and rate is not None:
            return rate
    return numeric_years[0][1] or Decimal("15.25")


@dataclass
class FinanceResult:
    capital_status: str = "amarillo"  # verde | amarillo | rojo
    capital_zero_eligible: bool = False
    is_manual_override: bool = False
    budget_includes_tax: bool | None = None

    proposed_offer_clp: Decimal | None = None
    materials_cost_clp: Decimal | None = None
    merchandise_cost_clp: Decimal | None = None
    licenses_cost_clp: Decimal | None = None
    tools_cost_clp: Decimal | None = None
    transport_cost_clp: Decimal | None = None
    parking_tolls_clp: Decimal | None = None
    shipping_cost_clp: Decimal | None = None
    subcontract_cost_clp: Decimal | None = None
    guarantee_cost_clp: Decimal | None = None
    contingency_reserve_clp: Decimal | None = None

    estimated_hours: Decimal | None = None
    hourly_rate_clp: Decimal | None = None
    payment_days_estimated: int | None = None
    retention_rate_pct: Decimal = Decimal("15.25")
    tax_doc_type: str = "boleta_honorarios"

    max_working_capital_clp: Decimal | None = None
    gross_income_clp: Decimal | None = None
    retention_amount_clp: Decimal | None = None
    vat_amount_clp: Decimal | None = None
    net_cash_received_clp: Decimal | None = None
    direct_costs_clp: Decimal | None = None
    estimated_profit_clp: Decimal | None = None
    effective_hourly_income_clp: Decimal | None = None

    estimated_profit_min_clp: Decimal | None = None
    estimated_profit_likely_clp: Decimal | None = None
    estimated_profit_max_clp: Decimal | None = None
    estimated_hours_likely: float | None = None

    scenarios_json: str = "{}"
    uncertainty_level: str = "alta"  # baja | media | alta
    is_incomplete: bool = True
    evidence: list[EvidenceRecord] = field(default_factory=list)


def _compute_tax_breakdown(
    gross_or_net_offer: Decimal,
    tax_doc_type: str,
    retention_rate_pct: Decimal,
    budget_includes_tax: bool,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Retorna (gross_income, retention_amount, vat_amount, net_cash_received).

    La retención de honorarios se descuenta una sola vez del bruto para obtener el líquido
    y nunca se suma a los costos operativos directos.
    """
    if tax_doc_type == "factura_afecta":
        if budget_includes_tax:
            net_sale = _q(gross_or_net_offer / _VAT_DIVISOR)
            vat_amount = _q(gross_or_net_offer - net_sale)
            gross_income = _q(gross_or_net_offer)
        else:
            net_sale = _q(gross_or_net_offer)
            vat_amount = _q(net_sale * _VAT_RATE)
            gross_income = _q(net_sale + vat_amount)
        return gross_income, _D0, vat_amount, net_sale

    # boleta_honorarios o por_confirmar (referencia honorarios)
    gross_income = _q(gross_or_net_offer)
    retention_amount = _q(gross_income * retention_rate_pct / Decimal("100"))
    net_cash = _q(gross_income - retention_amount)
    return gross_income, retention_amount, _D0, net_cash


def _estimate_hours_from_net(
    net_cash: Decimal,
    profile: UserProfile,
    classification: ClassificationResult,
) -> Decimal:
    target_rate = _to_dec(profile.hourly_rate_target_clp)
    if target_rate is None or target_rate <= _D0:
        target_rate = Decimal("25000.00")
    raw_hours = net_cash / target_rate
    if classification.acquisition_type == "producto":
        min_h, max_h = Decimal("4.00"), Decimal("40.00")
    elif classification.primary_category in {"capacitacion", "soporte_reparacion"}:
        min_h, max_h = Decimal("4.00"), Decimal("160.00")
    else:
        min_h, max_h = Decimal("8.00"), Decimal("320.00")
    clamped = max(min_h, min(max_h, raw_hours))
    return _q(clamped)


def _infer_payment_days(opp: Opportunity) -> int | None:
    raw = normalize_spanish(opp.payment_terms_raw or "")
    if not raw:
        return None
    if "al dia" in raw or "contra entrega" in raw:
        return 15
    m = re.search(r"(\d+)\s*dias?", raw)
    if m:
        return int(m.group(1))
    return 30


def _build_scenarios_payload(
    *,
    gross_offer: Decimal | None,
    tax_doc_type: str,
    retention_rate_pct: Decimal,
    budget_includes_tax: bool,
    direct_costs: Decimal | None,
    base_hours: Decimal | None,
    unknown_costs: list[str],
    components: dict[str, Any] | None = None,
    reason: str | None = None,
) -> tuple[dict[str, Any], Decimal | None, Decimal | None, Decimal | None]:
    if gross_offer is None or direct_costs is None:
        payload: dict[str, Any] = {
            "conservador": None,
            "probable": None,
            "optimista": None,
            "unknown_costs": unknown_costs,
            "reason": reason or "Costos o presupuesto desconocidos; no se asume $0 ni se proyecta utilidad.",
        }
        if components is not None:
            payload["components"] = components
        return payload, None, None, None

    hrs = base_hours if (base_hours is not None and base_hours > _D0) else Decimal("20.00")

    def _calc_case(offer_mult: Decimal, cost_mult: Decimal, hour_mult: Decimal) -> dict[str, Any]:
        sc_offer = _q(gross_offer * offer_mult)
        sc_gross, sc_ret, sc_vat, sc_net = _compute_tax_breakdown(
            sc_offer, tax_doc_type, retention_rate_pct, budget_includes_tax
        )
        sc_costs = _q(direct_costs * cost_mult)
        sc_profit = _q(sc_net - sc_costs)
        sc_hours = _q(max(Decimal("1.00"), hrs * hour_mult))
        sc_hourly = _q(sc_profit / sc_hours)
        return {
            "gross_income_clp": str(sc_gross),
            "retention_amount_clp": str(sc_ret),
            "vat_amount_clp": str(sc_vat),
            "net_cash_received_clp": str(sc_net),
            "direct_costs_clp": str(sc_costs),
            "profit_clp": str(sc_profit),
            "hours": str(sc_hours),
            "effective_hourly_clp": str(sc_hourly),
        }

    cons = _calc_case(Decimal("0.90"), Decimal("1.15"), Decimal("1.25"))
    prob = _calc_case(Decimal("1.00"), Decimal("1.00"), Decimal("1.00"))
    opt = _calc_case(Decimal("1.05"), Decimal("0.95"), Decimal("0.85"))

    p_min = Decimal(cons["profit_clp"])
    p_likely = Decimal(prob["profit_clp"])
    p_max = Decimal(opt["profit_clp"])

    payload = {
        "conservador": cons,
        "probable": prob,
        "optimista": opt,
        "unknown_costs": unknown_costs,
    }
    if components is not None:
        payload["components"] = components
    if reason:
        payload["reason"] = reason
    return payload, p_min, p_likely, p_max


def evaluate_finance(
    opp: Opportunity,
    profile: UserProfile,
    classification: ClassificationResult,
    eligibility: EligibilityResult,
    retention_rates: dict[str, str],
    *,
    manual_estimate: FinancialEstimate | None = None,
) -> FinanceResult:
    """Motor financiero Capital $0 usando Decimal exclusivamente, sin convertir costos desconocidos en $0."""
    res = FinanceResult()
    res.retention_rate_pct = resolve_retention_rate_pct(opp, retention_rates)
    available_capital = _to_dec(profile.available_capital_clp) or _D0
    available_merch_capital = _to_dec(profile.merchandise_capital_clp) or _D0
    effective_capital_pool = max(available_capital, available_merch_capital)
    payment_days = _infer_payment_days(opp)
    res.payment_days_estimated = payment_days

    # Caso 1: Sobrescritura manual desde calculadora / ficha
    if manual_estimate is not None and manual_estimate.is_manual_override:
        res.is_manual_override = True
        res.tax_doc_type = manual_estimate.tax_doc_type or "boleta_honorarios"
        res.budget_includes_tax = (
            True if manual_estimate.budget_includes_tax is None else manual_estimate.budget_includes_tax
        )
        res.proposed_offer_clp = _to_dec(manual_estimate.proposed_offer_clp)
        offer_base = res.proposed_offer_clp or _to_dec(opp.budget_amount_clp)

        res.materials_cost_clp = _to_dec(manual_estimate.materials_cost_clp)
        res.merchandise_cost_clp = _to_dec(manual_estimate.merchandise_cost_clp)
        res.licenses_cost_clp = _to_dec(manual_estimate.licenses_cost_clp)
        res.tools_cost_clp = _to_dec(manual_estimate.tools_cost_clp)
        res.transport_cost_clp = _to_dec(manual_estimate.transport_cost_clp)
        res.parking_tolls_clp = _to_dec(manual_estimate.parking_tolls_clp)
        res.shipping_cost_clp = _to_dec(manual_estimate.shipping_cost_clp)
        res.subcontract_cost_clp = _to_dec(manual_estimate.subcontract_cost_clp)
        res.guarantee_cost_clp = _to_dec(manual_estimate.guarantee_cost_clp)
        res.contingency_reserve_clp = _to_dec(manual_estimate.contingency_reserve_clp)
        res.payment_days_estimated = (
            manual_estimate.payment_days_estimated
            if manual_estimate.payment_days_estimated is not None
            else payment_days
        )

        upfront_fields = [
            res.materials_cost_clp,
            res.merchandise_cost_clp,
            res.licenses_cost_clp,
            res.tools_cost_clp,
            res.transport_cost_clp,
            res.parking_tolls_clp,
            res.shipping_cost_clp,
            res.subcontract_cost_clp,
            res.guarantee_cost_clp,
        ]
        upfront_capital = _q(sum((v or _D0) for v in upfront_fields))
        contingency = res.contingency_reserve_clp or _D0
        direct_costs = _q(upfront_capital + contingency)

        res.max_working_capital_clp = upfront_capital
        res.direct_costs_clp = direct_costs
        res.hourly_rate_clp = _to_dec(manual_estimate.hourly_rate_clp) or _to_dec(profile.hourly_rate_target_clp)

        if offer_base is None:
            res.is_incomplete = True
            res.uncertainty_level = "alta"
            res.capital_status = "rojo" if upfront_capital > effective_capital_pool else "amarillo"
            res.capital_zero_eligible = False
            sc_payload, _, _, _ = _build_scenarios_payload(
                gross_offer=None,
                tax_doc_type=res.tax_doc_type,
                retention_rate_pct=res.retention_rate_pct,
                budget_includes_tax=res.budget_includes_tax,
                direct_costs=direct_costs,
                base_hours=_to_dec(manual_estimate.estimated_hours),
                unknown_costs=["proposed_offer_clp"],
            )
            res.scenarios_json = json.dumps(sc_payload, ensure_ascii=False)
            return res

        gross, ret, vat, net_cash = _compute_tax_breakdown(
            offer_base, res.tax_doc_type, res.retention_rate_pct, res.budget_includes_tax
        )
        res.gross_income_clp = gross
        res.retention_amount_clp = ret
        res.vat_amount_clp = vat
        res.net_cash_received_clp = net_cash
        res.estimated_profit_clp = _q(net_cash - direct_costs)

        hours = _to_dec(manual_estimate.estimated_hours)
        if hours is None or hours <= _D0:
            hours = _estimate_hours_from_net(net_cash, profile, classification)
        res.estimated_hours = hours
        res.estimated_hours_likely = float(hours)
        res.effective_hourly_income_clp = _q(res.estimated_profit_clp / hours) if hours > _D0 else None

        sc_payload, p_min, p_likely, p_max = _build_scenarios_payload(
            gross_offer=offer_base,
            tax_doc_type=res.tax_doc_type,
            retention_rate_pct=res.retention_rate_pct,
            budget_includes_tax=res.budget_includes_tax,
            direct_costs=direct_costs,
            base_hours=hours,
            unknown_costs=[],
        )
        res.scenarios_json = json.dumps(sc_payload, ensure_ascii=False)
        res.estimated_profit_min_clp = p_min
        res.estimated_profit_likely_clp = p_likely
        res.estimated_profit_max_clp = p_max

        res.is_incomplete = False
        res.uncertainty_level = "baja"
        if upfront_capital <= effective_capital_pool:
            res.capital_status = "verde"
            res.capital_zero_eligible = upfront_capital == _D0
        else:
            res.capital_status = "rojo"
            res.capital_zero_eligible = False
        res.evidence.append(
            EvidenceRecord(
                evidence_type="finance",
                source_field="metadata",
                snippet=f"Cálculo manual recalculado: líquido ${net_cash}, costos ${direct_costs}, utilidad ${res.estimated_profit_clp}.",
                rule_code="manual_finance_recalculated",
                impact="positive" if res.capital_status == "verde" else "warning",
            )
        )
        return res

    # Caso 2: Evaluación automática conservadora (sin inventar $0 en costos desconocidos)
    if eligibility.requires_factura or (profile.can_issue_factura and not profile.can_issue_boleta_honorarios):
        res.tax_doc_type = "factura_afecta"
    elif "pendiente_confirmar_honorarios" in eligibility.flags and not profile.can_issue_factura:
        res.tax_doc_type = "por_confirmar"
    elif eligibility.accepts_boleta_honorarios or profile.can_issue_boleta_honorarios:
        res.tax_doc_type = "boleta_honorarios"
    else:
        res.tax_doc_type = "por_confirmar"

    res.budget_includes_tax = True
    res.hourly_rate_clp = _to_dec(profile.hourly_rate_target_clp)
    budget = _to_dec(opp.budget_amount_clp)
    res.proposed_offer_clp = budget

    norm_full = normalize_spanish(f"{opp.title or ''} {opp.description or ''}")
    has_merch_cat = any(c.requires_merchandise for c in classification.categories)
    has_special_tools_cat = any(c.requires_special_tools for c in classification.categories)
    is_pure_digital_service = (
        classification.acquisition_type == "servicio"
        and not has_merch_cat
        and (classification.primary_category in _PURE_DIGITAL_CATEGORIES or not has_special_tools_cat)
    )
    mentions_license_purchase = bool(_LICENSE_PURCHASE_RE.search(norm_full))

    unknown_costs: list[str] = []

    if classification.acquisition_type == "servicio" and not has_merch_cat:
        res.merchandise_cost_clp = _D0
        if is_pure_digital_service and not mentions_license_purchase:
            res.materials_cost_clp = _D0
            res.licenses_cost_clp = _D0
            res.shipping_cost_clp = _D0
            res.subcontract_cost_clp = _D0
        elif classification.buyer_provides_materials:
            res.materials_cost_clp = _D0
            res.merchandise_cost_clp = _D0
            res.licenses_cost_clp = _D0
            res.shipping_cost_clp = _D0
            res.subcontract_cost_clp = _D0
        else:
            unknown_costs.append("materials_cost_clp")

        if mentions_license_purchase:
            res.licenses_cost_clp = None
            unknown_costs.append("licenses_cost_clp")

        if classification.modality == "remoto" and not eligibility.has_visita_terreno:
            res.transport_cost_clp = _D0
            res.parking_tolls_clp = _D0
        else:
            res.transport_cost_clp = None
            res.parking_tolls_clp = None
            unknown_costs.append("transport_cost_clp")

        if eligibility.requires_tools or has_special_tools_cat:
            res.tools_cost_clp = None
            unknown_costs.append("tools_cost_clp")
        else:
            res.tools_cost_clp = _D0

        if "requiere_financiamiento" in eligibility.flags:
            res.guarantee_cost_clp = None
            unknown_costs.append("guarantee_cost_clp")
        else:
            res.guarantee_cost_clp = _D0
    else:
        # Producto, mixto o desconocido: costos de mercadería/traslado/instalación son desconocidos
        if classification.acquisition_type in ("producto", "mixto") or has_merch_cat:
            res.merchandise_cost_clp = None
            unknown_costs.append("merchandise_cost_clp")
            res.shipping_cost_clp = None
            unknown_costs.append("shipping_cost_clp")
        else:
            unknown_costs.append("costos_operativos_no_determinados")

        if classification.modality == "presencial" or classification.acquisition_type == "mixto":
            res.transport_cost_clp = None
            unknown_costs.append("transport_cost_clp")
        if classification.acquisition_type == "mixto":
            res.materials_cost_clp = None
            unknown_costs.append("materials_cost_clp")
        if "requiere_financiamiento" in eligibility.flags:
            res.guarantee_cost_clp = None
            unknown_costs.append("guarantee_cost_clp")

    # Calcular ingresos e impuestos si existe presupuesto oficial
    if budget is not None:
        gross, ret, vat, net_cash = _compute_tax_breakdown(
            budget, res.tax_doc_type, res.retention_rate_pct, True
        )
        res.gross_income_clp = gross
        res.retention_amount_clp = ret
        res.vat_amount_clp = vat
        res.net_cash_received_clp = net_cash
    else:
        net_cash = None

    # Desglose de componentes para oportunidades mixtas (Caso I)
    components_breakdown: dict[str, Any] | None = None
    if classification.acquisition_type == "mixto":
        components_breakdown = {
            "producto": {
                "label": "Compra/provisión de equipamiento o mercadería",
                "cost_clp": None,
                "status": "desconocido_pendiente",
            },
            "servicio": {
                "label": "Instalación, configuración y/o capacitación",
                "cost_clp": None,
                "status": "por_estimar",
            },
            "budget_total_clp": str(budget) if budget is not None else None,
        }

    # Evaluación de semáforo Capital $0
    if classification.acquisition_type == "producto" or (has_merch_cat and classification.acquisition_type == "mixto"):
        # Estimación prudente de capital requerido para determinar Rojo vs Amarillo
        est_merch_ratio = Decimal("0.75") if classification.acquisition_type == "producto" else Decimal("0.60")
        est_req_capital = _q(budget * est_merch_ratio) if budget is not None else None
        res.max_working_capital_clp = est_req_capital
        res.is_incomplete = True
        res.uncertainty_level = "alta"
        res.capital_zero_eligible = False

        if est_req_capital is not None and est_req_capital > effective_capital_pool:
            res.capital_status = "rojo"
            res.evidence.append(
                EvidenceRecord(
                    evidence_type="finance",
                    source_field="metadata",
                    snippet=f"Compra de mercadería/equipamiento estimada (~${est_req_capital}) supera el capital disponible (${effective_capital_pool}).",
                    rule_code="capital_exceeds_available_red",
                    impact="blocker",
                )
            )
        elif effective_capital_pool <= _D0 and classification.acquisition_type == "producto":
            res.capital_status = "rojo"
            res.evidence.append(
                EvidenceRecord(
                    evidence_type="finance",
                    source_field="metadata",
                    snippet="Requiere compra anticipada de mercadería con capital disponible $0.",
                    rule_code="product_zero_capital_red",
                    impact="blocker",
                )
            )
        else:
            res.capital_status = "amarillo"
            res.evidence.append(
                EvidenceRecord(
                    evidence_type="finance",
                    source_field="metadata",
                    snippet="Costos de mercadería/traslado/instalación pendientes de cotización (no se asume $0).",
                    rule_code="mixed_or_product_costs_unknown",
                    impact="warning",
                )
            )

        sc_payload, _, _, _ = _build_scenarios_payload(
            gross_offer=budget,
            tax_doc_type=res.tax_doc_type,
            retention_rate_pct=res.retention_rate_pct,
            budget_includes_tax=True,
            direct_costs=None,
            base_hours=None,
            unknown_costs=unknown_costs,
            components=components_breakdown,
            reason="Costos de mercadería/instalación/traslado desconocidos; ingresar cotización manual para proyectar utilidad.",
        )
        res.scenarios_json = json.dumps(sc_payload, ensure_ascii=False)
        return res

    # Caso H: presupuesto desconocido (no se asume $0 ni se proyecta utilidad)
    if budget is None or net_cash is None:
        res.capital_status = "amarillo"
        res.capital_zero_eligible = False
        res.is_incomplete = True
        res.uncertainty_level = "alta"
        res.estimated_profit_clp = None
        unknown_list = ["budget_amount_clp", *unknown_costs]
        if payment_days is None:
            unknown_list.append("payment_terms_raw")
        sc_payload, _, _, _ = _build_scenarios_payload(
            gross_offer=None,
            tax_doc_type=res.tax_doc_type,
            retention_rate_pct=res.retention_rate_pct,
            budget_includes_tax=True,
            direct_costs=None,
            base_hours=None,
            unknown_costs=list(dict.fromkeys(unknown_list)),
            components=components_breakdown,
            reason="Presupuesto oficial no informado; no se asume $0 ni se proyecta utilidad.",
        )
        res.scenarios_json = json.dumps(sc_payload, ensure_ascii=False)
        res.evidence.append(
            EvidenceRecord(
                evidence_type="finance",
                source_field="metadata",
                snippet="Presupuesto y/o condiciones de pago no informados; utilidad dejada como desconocida (Amarillo).",
                rule_code="budget_unknown_amber",
                impact="warning",
            )
        )
        return res

    # Caso C u otros servicios con costos pendientes (herramientas/traslado/garantía desconocidos)
    if unknown_costs:
        res.capital_status = "amarillo"
        res.capital_zero_eligible = False
        res.is_incomplete = True
        res.uncertainty_level = "alta"
        res.estimated_profit_clp = None
        sc_payload, _, _, _ = _build_scenarios_payload(
            gross_offer=budget,
            tax_doc_type=res.tax_doc_type,
            retention_rate_pct=res.retention_rate_pct,
            budget_includes_tax=True,
            direct_costs=None,
            base_hours=None,
            unknown_costs=unknown_costs,
            components=components_breakdown,
            reason=f"Existen costos previos sin confirmar ({', '.join(unknown_costs)}); no se asume $0.",
        )
        res.scenarios_json = json.dumps(sc_payload, ensure_ascii=False)
        res.evidence.append(
            EvidenceRecord(
                evidence_type="finance",
                source_field="metadata",
                snippet=f"Costos sin confirmar ({', '.join(unknown_costs)}); excluida del filtro estricto Capital $0.",
                rule_code="unknown_costs_amber",
                impact="warning",
            )
        )
        return res

    # Servicio digital/remoto con todos los costos conocidos en $0 (Caso A)
    res.contingency_reserve_clp = _D0
    res.direct_costs_clp = _D0
    res.max_working_capital_clp = _D0
    res.estimated_profit_clp = _q(net_cash - _D0)

    hours = _estimate_hours_from_net(net_cash, profile, classification)
    res.estimated_hours = hours
    res.estimated_hours_likely = float(hours)
    res.effective_hourly_income_clp = _q(res.estimated_profit_clp / hours) if hours > _D0 else None

    sc_payload, p_min, p_likely, p_max = _build_scenarios_payload(
        gross_offer=budget,
        tax_doc_type=res.tax_doc_type,
        retention_rate_pct=res.retention_rate_pct,
        budget_includes_tax=True,
        direct_costs=_D0,
        base_hours=hours,
        unknown_costs=[],
        components=components_breakdown,
    )
    res.scenarios_json = json.dumps(sc_payload, ensure_ascii=False)
    res.estimated_profit_min_clp = p_min
    res.estimated_profit_likely_clp = p_likely
    res.estimated_profit_max_clp = p_max

    res.is_incomplete = payment_days is None
    res.uncertainty_level = "media" if payment_days is None else "baja"

    if not eligibility.requires_tools and _D0 <= effective_capital_pool:
        res.capital_status = "verde"
        res.capital_zero_eligible = True
        res.evidence.append(
            EvidenceRecord(
                evidence_type="finance",
                source_field="metadata",
                snippet=f"Ejecutable con Capital $0: bruto ${res.gross_income_clp}, retención ${res.retention_amount_clp} ({res.retention_rate_pct}%), líquido estimado ${res.net_cash_received_clp}.",
                rule_code="capital_zero_green",
                impact="positive",
            )
        )
    else:
        res.capital_status = "amarillo"
        res.capital_zero_eligible = False

    return res
