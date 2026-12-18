from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.market import PurchaseOrder, PurchaseOrderItem, Supplier
from app.models.opportunity import Buyer
from app.services.mercado_publico.client_v1 import MercadoPublicoV1Client
from app.services.mercado_publico.errors import (
    MercadoPublicoAPIError,
    QuotaExhaustedError,
    RateLimitError,
)
from app.services.mercado_publico.normalizer_oc import (
    NormalizedPurchaseOrder,
    parse_oc_response,
)
from app.services.mercado_publico.quota import QuotaManager

logger = logging.getLogger(__name__)

SANTIAGO_TZ = ZoneInfo("America/Santiago")
_FECHA_RE = re.compile(r"^\d{8}$")


def default_fecha_ddmmaaaa() -> str:
    return datetime.now(SANTIAGO_TZ).strftime("%d%m%Y")


def _upsert_buyer(db: Session, norm: NormalizedPurchaseOrder) -> Buyer | None:
    if not norm.buyer_name and not norm.buyer_rut and not norm.buyer_code:
        return None

    buyer: Buyer | None = None
    if norm.buyer_code:
        buyer = db.scalar(select(Buyer).where(Buyer.organism_code == norm.buyer_code))
    if buyer is None and norm.buyer_rut:
        buyer = db.scalar(select(Buyer).where(Buyer.rut == norm.buyer_rut))
    if buyer is None and norm.buyer_name:
        buyer = db.scalar(select(Buyer).where(Buyer.name == norm.buyer_name))

    if buyer is None:
        buyer = Buyer(
            organism_code=norm.buyer_code,
            rut=norm.buyer_rut,
            name=norm.buyer_name or "Organismo sin nombre",
            unit_code=norm.buyer_unit_code,
            unit_name=norm.buyer_unit_name,
            region_code=norm.region_code,
            region_name=norm.region_name,
            commune=norm.commune,
            address=norm.buyer_address,
        )
        db.add(buyer)
        db.flush()
    else:
        if norm.buyer_code and not buyer.organism_code:
            buyer.organism_code = norm.buyer_code
        if norm.buyer_rut and not buyer.rut:
            buyer.rut = norm.buyer_rut
        if norm.buyer_unit_code and not buyer.unit_code:
            buyer.unit_code = norm.buyer_unit_code
        if norm.buyer_unit_name and not buyer.unit_name:
            buyer.unit_name = norm.buyer_unit_name
        if norm.region_code and not buyer.region_code:
            buyer.region_code = norm.region_code
        if norm.region_name and not buyer.region_name:
            buyer.region_name = norm.region_name
        if norm.commune and not buyer.commune:
            buyer.commune = norm.commune
        if norm.buyer_address and not buyer.address:
            buyer.address = norm.buyer_address

    return buyer


def _upsert_supplier(db: Session, norm: NormalizedPurchaseOrder) -> Supplier | None:
    if not norm.supplier_name and not norm.supplier_rut and not norm.supplier_code:
        return None

    supplier: Supplier | None = None
    if norm.supplier_rut:
        supplier = db.scalar(select(Supplier).where(Supplier.rut == norm.supplier_rut))
    if supplier is None and norm.supplier_code:
        supplier = db.scalar(select(Supplier).where(Supplier.code == norm.supplier_code))
    if supplier is None and norm.supplier_name:
        supplier = db.scalar(select(Supplier).where(Supplier.name == norm.supplier_name))

    if supplier is None:
        supplier = Supplier(
            code=norm.supplier_code,
            rut=norm.supplier_rut,
            name=norm.supplier_name or "Proveedor sin nombre",
            activity=norm.supplier_activity,
            region_name=norm.supplier_region_name,
            commune=norm.supplier_commune,
        )
        db.add(supplier)
        db.flush()
    else:
        if norm.supplier_code and not supplier.code:
            supplier.code = norm.supplier_code
        if norm.supplier_rut and not supplier.rut:
            supplier.rut = norm.supplier_rut
        if norm.supplier_name and supplier.name == "Proveedor sin nombre":
            supplier.name = norm.supplier_name
        if norm.supplier_activity and not supplier.activity:
            supplier.activity = norm.supplier_activity
        if norm.supplier_region_name and not supplier.region_name:
            supplier.region_name = norm.supplier_region_name
        if norm.supplier_commune and not supplier.commune:
            supplier.commune = norm.supplier_commune

    return supplier


def _build_po_item(item_norm) -> PurchaseOrderItem:
    return PurchaseOrderItem(
        correlative=item_norm.correlative,
        category_code=item_norm.category_code,
        category_name=item_norm.category_name,
        product_code=item_norm.product_code,
        buyer_spec=item_norm.buyer_spec,
        supplier_spec=item_norm.supplier_spec,
        quantity=item_norm.quantity,
        currency=item_norm.currency,
        unit_price_net=item_norm.unit_price_net,
        total_amount=item_norm.total_amount,
    )


def _upsert_purchase_order(
    db: Session,
    norm: NormalizedPurchaseOrder,
    *,
    now: datetime,
) -> tuple[PurchaseOrder, bool, bool]:
    buyer = _upsert_buyer(db, norm)
    supplier = _upsert_supplier(db, norm)

    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.oc_code == norm.oc_code))
    if po is None:
        po = PurchaseOrder(
            oc_code=norm.oc_code,
            tender_code=norm.tender_code,
            title=norm.title,
            description=norm.description,
            oc_type=norm.oc_type,
            status_code=norm.status_code,
            status_label=norm.status_label,
            buyer_id=buyer.id if buyer else None,
            buyer_code=norm.buyer_code,
            buyer_name=norm.buyer_name,
            buyer_rut=norm.buyer_rut,
            region_code=norm.region_code,
            region_name=norm.region_name,
            commune=norm.commune,
            supplier_id=supplier.id if supplier else None,
            supplier_rut=norm.supplier_rut,
            supplier_name=norm.supplier_name,
            currency=norm.currency,
            net_amount=norm.net_amount,
            tax_amount=norm.tax_amount,
            discounts_amount=norm.discounts_amount,
            charges_amount=norm.charges_amount,
            total_amount=norm.total_amount,
            total_amount_clp=norm.total_amount_clp,
            payment_terms=norm.payment_terms,
            dispatch_type=norm.dispatch_type,
            created_at_source=norm.created_at_source,
            sent_at=norm.sent_at,
            accepted_at=norm.accepted_at,
            cancelled_at=norm.cancelled_at,
            detail_fetched=norm.detail_fetched,
            raw_json=norm.raw_json,
            synced_at=now,
        )
        for item_norm in norm.items:
            po.items.append(_build_po_item(item_norm))
        db.add(po)
        db.flush()
        return po, True, False

    po.status_code = norm.status_code
    if norm.status_label:
        po.status_label = norm.status_label
    if norm.title:
        po.title = norm.title
    if norm.tender_code is not None:
        po.tender_code = norm.tender_code
    if norm.description is not None or not po.detail_fetched:
        if norm.description is not None:
            po.description = norm.description
    if norm.oc_type is not None:
        po.oc_type = norm.oc_type

    if buyer is not None:
        po.buyer_id = buyer.id
    if norm.buyer_code is not None:
        po.buyer_code = norm.buyer_code
    if norm.buyer_name is not None:
        po.buyer_name = norm.buyer_name
    if norm.buyer_rut is not None:
        po.buyer_rut = norm.buyer_rut
    if norm.region_code is not None:
        po.region_code = norm.region_code
    if norm.region_name is not None:
        po.region_name = norm.region_name
    if norm.commune is not None:
        po.commune = norm.commune

    if supplier is not None:
        po.supplier_id = supplier.id
    if norm.supplier_rut is not None:
        po.supplier_rut = norm.supplier_rut
    if norm.supplier_name is not None:
        po.supplier_name = norm.supplier_name

    if norm.currency is not None:
        po.currency = norm.currency
    if norm.net_amount is not None:
        po.net_amount = norm.net_amount
    if norm.tax_amount is not None:
        po.tax_amount = norm.tax_amount
    if norm.discounts_amount is not None:
        po.discounts_amount = norm.discounts_amount
    if norm.charges_amount is not None:
        po.charges_amount = norm.charges_amount
    if norm.total_amount is not None:
        po.total_amount = norm.total_amount
        po.total_amount_clp = norm.total_amount_clp
    if norm.payment_terms is not None:
        po.payment_terms = norm.payment_terms
    if norm.dispatch_type is not None:
        po.dispatch_type = norm.dispatch_type

    if norm.created_at_source is not None:
        po.created_at_source = norm.created_at_source
    if norm.sent_at is not None:
        po.sent_at = norm.sent_at
    if norm.accepted_at is not None:
        po.accepted_at = norm.accepted_at
    if norm.cancelled_at is not None:
        po.cancelled_at = norm.cancelled_at

    if norm.detail_fetched or not po.detail_fetched:
        po.raw_json = norm.raw_json
    if norm.detail_fetched:
        po.detail_fetched = True

    if norm.items and (norm.detail_fetched or not po.items):
        po.items.clear()
        db.flush()
        for item_norm in norm.items:
            po.items.append(_build_po_item(item_norm))

    po.synced_at = now
    db.flush()
    return po, False, True


def sync_purchase_orders_by_date(
    db: Session,
    *,
    fecha_ddmmaaaa: str | None = None,
    enrich_limit: int = 5,
    client: MercadoPublicoV1Client | None = None,
    is_manual: bool = True,
) -> dict[str, Any]:
    """Sincroniza Órdenes de Compra para una fecha DDMMAAAA y enriquece hasta `enrich_limit` sin ítems."""
    target_fecha = (fecha_ddmmaaaa or default_fecha_ddmmaaaa()).strip()
    if not _FECHA_RE.match(target_fecha):
        raise ValueError("fecha_ddmmaaaa debe tener exactamente 8 dígitos en formato DDMMAAAA.")

    active_client = client or MercadoPublicoV1Client(QuotaManager(db))
    list_payload = active_client.fetch_ordenes_by_date(target_fecha, is_manual=is_manual)
    normalized_orders = parse_oc_response(list_payload, is_detail=False)

    now = datetime.now(timezone.utc)
    created = 0
    updated = 0
    touched_by_code: dict[str, PurchaseOrder] = {}

    for norm in normalized_orders:
        if not norm.oc_code:
            continue
        po, is_created, is_updated = _upsert_purchase_order(db, norm, now=now)
        if is_created:
            created += 1
        elif is_updated and norm.oc_code not in touched_by_code:
            updated += 1
        touched_by_code[norm.oc_code] = po

    enriched = 0
    if enrich_limit > 0:
        candidates = [
            po for po in touched_by_code.values() if not po.detail_fetched or len(po.items) == 0
        ]
        for po in candidates[:enrich_limit]:
            try:
                detail_payload = active_client._get(
                    "ordenesdecompra.json",
                    {"codigo": po.oc_code},
                    api_name="v1_oc",
                    is_manual=is_manual,
                )
            except (RateLimitError, QuotaExhaustedError) as exc:
                logger.warning("Enriquecimiento de OC detenido por cuota/rate limit: %s", exc)
                break
            except MercadoPublicoAPIError as exc:
                logger.warning("No se pudo enriquecer detalle de OC %s: %s", po.oc_code, exc)
                continue

            detail_orders = parse_oc_response(detail_payload, is_detail=True)
            match = next((o for o in detail_orders if o.oc_code == po.oc_code), None)
            if match is None and detail_orders:
                match = detail_orders[0]
            if match is not None:
                _upsert_purchase_order(db, match, now=datetime.now(timezone.utc))
                enriched += 1

    db.commit()
    return {
        "fecha": target_fecha,
        "fetched": len(normalized_orders),
        "created": created,
        "updated": updated,
        "enriched": enriched,
    }
