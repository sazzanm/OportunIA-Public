from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import desc, exists, extract, func, or_, select
from sqlalchemy.orm import Session

from app.models.market import PurchaseOrder, PurchaseOrderItem
from app.services.mercado_publico.normalizer_oc import classify_oc_lifecycle

_Q = Decimal("0.01")
_D0 = Decimal("0.00")
_VAT_RATE = Decimal("0.19")
_VAT_DIVISOR = Decimal("1.19")
_MIN_RELIABLE_SAMPLE = 5


def _q(val: Decimal) -> Decimal:
    return val.quantize(_Q, rounding=ROUND_HALF_UP)


def _to_dec(val: Any, default: Decimal = _D0) -> Decimal:
    if val is None or val == "":
        return default
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError):
        return default


def _quantile_decimal(sorted_values: list[Decimal], q: Decimal) -> Decimal | None:
    n = len(sorted_values)
    if n == 0:
        return None
    if n == 1:
        return _q(sorted_values[0])
    pos = q * Decimal(n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - Decimal(lo)
    val = sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac
    return _q(val)


def _order_sort_dt(po: PurchaseOrder) -> datetime:
    dt = po.created_at_source or po.sent_at or po.synced_at
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_market_intelligence(
    db: Session,
    *,
    q: str | None = None,
    buyer_id: int | None = None,
    supplier_id: int | None = None,
    region_code: int | None = None,
    year: int | None = None,
    include_cancelled: bool = False,
    limit: int = 50,
) -> dict[str, Any]:
    """Calcula estadísticas de precios, tendencias y actores comparables a partir de OCs."""
    stmt = select(PurchaseOrder)
    filters = []

    if q and q.strip():
        tokens = [tok.strip() for tok in q.strip().split() if tok.strip()]
        for token in tokens:
            pat = f"%{token}%"
            item_match = exists(
                select(PurchaseOrderItem.id).where(
                    PurchaseOrderItem.purchase_order_id == PurchaseOrder.id,
                    or_(
                        PurchaseOrderItem.buyer_spec.ilike(pat),
                        PurchaseOrderItem.supplier_spec.ilike(pat),
                    ),
                )
            )
            filters.append(
                or_(
                    PurchaseOrder.title.ilike(pat),
                    PurchaseOrder.description.ilike(pat),
                    PurchaseOrder.buyer_name.ilike(pat),
                    PurchaseOrder.supplier_name.ilike(pat),
                    PurchaseOrder.oc_code.ilike(pat),
                    PurchaseOrder.tender_code.ilike(pat),
                    item_match,
                )
            )

    if buyer_id is not None:
        filters.append(PurchaseOrder.buyer_id == buyer_id)
    if supplier_id is not None:
        filters.append(PurchaseOrder.supplier_id == supplier_id)
    if region_code is not None:
        filters.append(PurchaseOrder.region_code == region_code)
    if year is not None:
        date_expr = func.coalesce(PurchaseOrder.created_at_source, PurchaseOrder.sent_at)
        filters.append(extract("year", date_expr) == year)

    if filters:
        stmt = stmt.where(*filters)

    stmt = stmt.order_by(
        desc(func.coalesce(PurchaseOrder.created_at_source, PurchaseOrder.sent_at, PurchaseOrder.synced_at)),
        desc(PurchaseOrder.id),
    )

    raw_rows = db.scalars(stmt).all()

    # Deduplicación explícita por oc_code
    unique_orders: list[PurchaseOrder] = []
    seen_codes: set[str] = set()
    for po in raw_rows:
        if po.oc_code in seen_codes:
            continue
        seen_codes.add(po.oc_code)
        unique_orders.append(po)

    accepted_count = 0
    pending_count = 0
    cancelled_count = 0
    unknown_count = 0
    comparable_orders: list[PurchaseOrder] = []

    for po in unique_orders:
        lifecycle = classify_oc_lifecycle(po.status_code)
        if lifecycle == "aceptada":
            accepted_count += 1
        elif lifecycle == "pendiente":
            pending_count += 1
        elif lifecycle == "cancelada":
            cancelled_count += 1
        else:
            unknown_count += 1

        if include_cancelled or lifecycle != "cancelada":
            comparable_orders.append(po)

    clp_values = sorted(
        Decimal(po.total_amount_clp)
        for po in comparable_orders
        if po.total_amount_clp is not None
    )
    sample_size = len(clp_values)

    if sample_size > 0:
        total_sum = sum(clp_values, _D0)
        average_clp: Decimal | None = _q(total_sum / Decimal(sample_size))
        median_clp = _quantile_decimal(clp_values, Decimal("0.5"))
        min_clp: Decimal | None = _q(clp_values[0])
        max_clp: Decimal | None = _q(clp_values[-1])
        p25_clp = _quantile_decimal(clp_values, Decimal("0.25"))
        p75_clp = _quantile_decimal(clp_values, Decimal("0.75"))
    else:
        average_clp = None
        median_clp = None
        min_clp = None
        max_clp = None
        p25_clp = None
        p75_clp = None

    insufficient_sample = sample_size < _MIN_RELIABLE_SAMPLE
    if sample_size == 0:
        sample_warning: str | None = (
            "Sin órdenes de compra con monto en CLP para calcular estadísticas de precios."
        )
    elif insufficient_sample:
        sample_warning = (
            f"Muestra insuficiente ({sample_size} órdenes con monto CLP; mínimo recomendado: "
            f"{_MIN_RELIABLE_SAMPLE}). Interpretar percentiles con cautela."
        )
    else:
        sample_warning = None

    # Tendencia mensual YYYY-MM
    monthly_buckets: dict[str, list[Decimal]] = defaultdict(list)
    monthly_counts: dict[str, int] = defaultdict(int)
    for po in comparable_orders:
        dt = po.created_at_source or po.sent_at
        if dt is None:
            continue
        month_key = dt.strftime("%Y-%m")
        monthly_counts[month_key] += 1
        if po.total_amount_clp is not None:
            monthly_buckets[month_key].append(Decimal(po.total_amount_clp))

    monthly_trend = []
    for month_key in sorted(monthly_counts.keys()):
        amounts = monthly_buckets[month_key]
        m_total = _q(sum(amounts, _D0))
        m_avg = _q(m_total / Decimal(len(amounts))) if amounts else None
        m_med = _quantile_decimal(sorted(amounts), Decimal("0.5")) if amounts else None
        monthly_trend.append(
            {
                "month": month_key,
                "order_count": monthly_counts[month_key],
                "total_clp": m_total,
                "average_clp": m_avg,
                "median_clp": m_med,
            }
        )

    # Top compradores (máx 8)
    buyer_agg: dict[tuple[int | None, str], dict[str, Any]] = {}
    for po in comparable_orders:
        b_name = po.buyer_name or "Organismo sin nombre"
        key = (po.buyer_id, b_name)
        entry = buyer_agg.setdefault(
            key,
            {
                "buyer_id": po.buyer_id,
                "buyer_name": b_name,
                "buyer_rut": po.buyer_rut,
                "order_count": 0,
                "clp_amounts": [],
            },
        )
        entry["order_count"] += 1
        if not entry["buyer_rut"] and po.buyer_rut:
            entry["buyer_rut"] = po.buyer_rut
        if po.total_amount_clp is not None:
            entry["clp_amounts"].append(Decimal(po.total_amount_clp))

    top_buyers = []
    for entry in buyer_agg.values():
        amounts = entry["clp_amounts"]
        total_clp = _q(sum(amounts, _D0))
        avg_clp = _q(total_clp / Decimal(len(amounts))) if amounts else None
        top_buyers.append(
            {
                "buyer_id": entry["buyer_id"],
                "buyer_name": entry["buyer_name"],
                "buyer_rut": entry["buyer_rut"],
                "order_count": entry["order_count"],
                "total_clp": total_clp,
                "average_clp": avg_clp,
            }
        )
    top_buyers.sort(key=lambda r: (-r["total_clp"], -r["order_count"], r["buyer_name"]))
    top_buyers = top_buyers[:8]

    # Top proveedores (máx 8)
    supplier_agg: dict[tuple[int | None, str], dict[str, Any]] = {}
    for po in comparable_orders:
        if not po.supplier_id and not po.supplier_name and not po.supplier_rut:
            continue
        s_name = po.supplier_name or "Proveedor sin nombre"
        key = (po.supplier_id, s_name)
        entry = supplier_agg.setdefault(
            key,
            {
                "supplier_id": po.supplier_id,
                "supplier_name": s_name,
                "supplier_rut": po.supplier_rut,
                "order_count": 0,
                "clp_amounts": [],
            },
        )
        entry["order_count"] += 1
        if not entry["supplier_rut"] and po.supplier_rut:
            entry["supplier_rut"] = po.supplier_rut
        if po.total_amount_clp is not None:
            entry["clp_amounts"].append(Decimal(po.total_amount_clp))

    top_suppliers = []
    for entry in supplier_agg.values():
        amounts = entry["clp_amounts"]
        total_clp = _q(sum(amounts, _D0))
        avg_clp = _q(total_clp / Decimal(len(amounts))) if amounts else None
        top_suppliers.append(
            {
                "supplier_id": entry["supplier_id"],
                "supplier_name": entry["supplier_name"],
                "supplier_rut": entry["supplier_rut"],
                "order_count": entry["order_count"],
                "total_clp": total_clp,
                "average_clp": avg_clp,
            }
        )
    top_suppliers.sort(key=lambda r: (-r["total_clp"], -r["order_count"], r["supplier_name"]))
    top_suppliers = top_suppliers[:8]

    comparable_sorted = sorted(comparable_orders, key=_order_sort_dt, reverse=True)
    top_orders = comparable_sorted[: max(0, limit)]
    item_counts_by_po: dict[int, int] = {}
    if top_orders:
        top_ids = [po.id for po in top_orders]
        for po_id, cnt in db.execute(
            select(PurchaseOrderItem.purchase_order_id, func.count(PurchaseOrderItem.id))
            .where(PurchaseOrderItem.purchase_order_id.in_(top_ids))
            .group_by(PurchaseOrderItem.purchase_order_id)
        ).all():
            item_counts_by_po[int(po_id)] = int(cnt)

    orders_out = [
        {
            "id": po.id,
            "oc_code": po.oc_code,
            "tender_code": po.tender_code,
            "title": po.title,
            "status_code": po.status_code,
            "status_label": po.status_label,
            "lifecycle": classify_oc_lifecycle(po.status_code),
            "buyer_id": po.buyer_id,
            "buyer_name": po.buyer_name,
            "supplier_id": po.supplier_id,
            "supplier_name": po.supplier_name,
            "region_code": po.region_code,
            "region_name": po.region_name,
            "currency": po.currency,
            "total_amount": po.total_amount,
            "total_amount_clp": po.total_amount_clp,
            "payment_terms": po.payment_terms,
            "created_at_source": po.created_at_source,
            "items_count": item_counts_by_po.get(po.id, 0),
        }
        for po in top_orders
    ]

    return {
        "query": q,
        "include_cancelled": include_cancelled,
        "total_matched": len(unique_orders),
        "accepted_count": accepted_count,
        "pending_count": pending_count,
        "cancelled_count": cancelled_count,
        "unknown_count": unknown_count,
        "sample_size": sample_size,
        "average_clp": average_clp,
        "median_clp": median_clp,
        "min_clp": min_clp,
        "max_clp": max_clp,
        "p25_clp": p25_clp,
        "p75_clp": p75_clp,
        "insufficient_sample": insufficient_sample,
        "sample_warning": sample_warning,
        "monthly_trend": monthly_trend,
        "top_buyers": top_buyers,
        "top_suppliers": top_suppliers,
        "orders": orders_out,
    }


def _read_attr(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def calculate_resale_metrics(quote_in: Any) -> dict[str, Any]:
    """Calcula costos, precio mínimo, oferta sugerida, capital de trabajo y riesgo de reventa."""
    quantity = max(1, int(_read_attr(quote_in, "quantity", 1) or 1))
    unit_cost_clp = max(_D0, _to_dec(_read_attr(quote_in, "unit_cost_clp", _D0)))
    includes_vat = bool(_read_attr(quote_in, "includes_vat", True))
    has_stock = bool(_read_attr(quote_in, "has_stock", True))

    shipping_cost = max(_D0, _to_dec(_read_attr(quote_in, "shipping_cost_clp", _D0)))
    installation_cost = max(_D0, _to_dec(_read_attr(quote_in, "installation_cost_clp", _D0)))
    warranty_cost = max(_D0, _to_dec(_read_attr(quote_in, "warranty_cost_clp", _D0)))
    target_margin_pct = max(_D0, _to_dec(_read_attr(quote_in, "target_margin_pct", Decimal("20.00"))))

    supplier_payment_days = max(0, int(_read_attr(quote_in, "supplier_payment_days", 0) or 0))
    buyer_payment_days = max(0, int(_read_attr(quote_in, "buyer_payment_days", 30) or 0))
    confirmed_credit = bool(_read_attr(quote_in, "confirmed_credit", False))

    qty_dec = Decimal(quantity)
    raw_merchandise = unit_cost_clp * qty_dec
    if includes_vat:
        merchandise_cost_clp = _q(raw_merchandise)
        merchandise_net_clp = _q(merchandise_cost_clp / _VAT_DIVISOR)
        vat_amount_clp = _q(merchandise_cost_clp - merchandise_net_clp)
    else:
        merchandise_net_clp = _q(raw_merchandise)
        vat_amount_clp = _q(merchandise_net_clp * _VAT_RATE)
        merchandise_cost_clp = _q(merchandise_net_clp + vat_amount_clp)

    extra_costs_clp = _q(shipping_cost + installation_cost + warranty_cost)
    total_cost_clp = _q(merchandise_cost_clp + extra_costs_clp)
    minimum_sale_price_clp = total_cost_clp

    margin_factor = Decimal("1") + (target_margin_pct / Decimal("100"))
    suggested_offer_clp = _q(total_cost_clp * margin_factor)
    estimated_profit_clp = _q(suggested_offer_clp - total_cost_clp)

    financing_days = max(0, buyer_payment_days - supplier_payment_days)
    if confirmed_credit and supplier_payment_days >= buyer_payment_days:
        max_working_capital_clp = _D0
    else:
        max_working_capital_clp = total_cost_clp

    if (
        financing_days > 30
        or (not confirmed_credit and financing_days > 15)
        or (not has_stock and not confirmed_credit)
    ):
        risk_label = "alto"
    elif max_working_capital_clp == _D0 and has_stock:
        risk_label = "bajo"
    else:
        risk_label = "medio"

    return {
        "merchandise_net_clp": merchandise_net_clp,
        "vat_amount_clp": vat_amount_clp,
        "merchandise_cost_clp": merchandise_cost_clp,
        "extra_costs_clp": extra_costs_clp,
        "total_cost_clp": total_cost_clp,
        "minimum_sale_price_clp": minimum_sale_price_clp,
        "suggested_offer_clp": suggested_offer_clp,
        "estimated_profit_clp": estimated_profit_clp,
        "max_working_capital_clp": max_working_capital_clp,
        "financing_days": financing_days,
        "risk_label": risk_label,
    }
