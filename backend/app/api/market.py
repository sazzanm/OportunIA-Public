from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.database.session import get_db
from app.models.market import PurchaseOrder, ResaleQuote, Supplier
from app.models.opportunity import Buyer, Opportunity
from app.schemas.hito3_market import (
    BuyerDetailOut,
    BuyerRecentOpportunityOut,
    BuyerSummaryOut,
    BuyerWatchOut,
    BuyerWatchRequest,
    MarketIntelligenceOut,
    PurchaseOrderSummaryOut,
    ResaleMetricsOut,
    ResaleQuoteCreate,
    ResaleQuoteOut,
    SupplierDetailOut,
    SupplierSummaryOut,
    SyncOCOut,
    SyncOCRequest,
    TopBuyerStatOut,
    TopSupplierStatOut,
)
from app.services.market.analytics import (
    calculate_resale_metrics,
    compute_market_intelligence,
)
from app.services.market.oc_sync_service import sync_purchase_orders_by_date
from app.services.mercado_publico.errors import (
    MercadoPublicoAPIError,
    QuotaExhaustedError,
    RateLimitError,
    TicketInvalidError,
    TicketMissingError,
)
from app.services.mercado_publico.normalizer_oc import classify_oc_lifecycle

router = APIRouter(prefix="/market", tags=["market"])

_D0 = Decimal("0.00")
_Q = Decimal("0.01")


def _q(val: Decimal) -> Decimal:
    return val.quantize(_Q, rounding=ROUND_HALF_UP)


def _po_to_summary(po: PurchaseOrder) -> PurchaseOrderSummaryOut:
    return PurchaseOrderSummaryOut(
        id=po.id,
        oc_code=po.oc_code,
        tender_code=po.tender_code,
        title=po.title,
        status_code=po.status_code,
        status_label=po.status_label,
        lifecycle=classify_oc_lifecycle(po.status_code),
        buyer_id=po.buyer_id,
        buyer_name=po.buyer_name,
        supplier_id=po.supplier_id,
        supplier_name=po.supplier_name,
        region_code=po.region_code,
        region_name=po.region_name,
        currency=po.currency,
        total_amount=po.total_amount,
        total_amount_clp=po.total_amount_clp,
        payment_terms=po.payment_terms,
        created_at_source=po.created_at_source,
        items_count=len(po.items),
    )


def _aggregate_orders_stats(orders: list[PurchaseOrder]) -> dict[str, Any]:
    total_count = len(orders)
    accepted_count = 0
    cancelled_count = 0
    clp_amounts: list[Decimal] = []

    for po in orders:
        lifecycle = classify_oc_lifecycle(po.status_code)
        if lifecycle == "cancelada":
            cancelled_count += 1
            continue
        if lifecycle == "aceptada":
            accepted_count += 1
        if po.total_amount_clp is not None:
            clp_amounts.append(Decimal(po.total_amount_clp))

    total_clp = _q(sum(clp_amounts, _D0))
    avg_clp = _q(total_clp / Decimal(len(clp_amounts))) if clp_amounts else None
    return {
        "purchase_orders_count": total_count,
        "accepted_orders_count": accepted_count,
        "cancelled_orders_count": cancelled_count,
        "total_amount_clp": total_clp,
        "average_amount_clp": avg_clp,
    }


def _build_resale_quote_out(quote: ResaleQuote) -> ResaleQuoteOut:
    metrics = calculate_resale_metrics(quote)
    return ResaleQuoteOut(
        id=quote.id,
        opportunity_id=quote.opportunity_id,
        product_name=quote.product_name,
        brand=quote.brand,
        model=quote.model,
        sku=quote.sku,
        quantity=quote.quantity,
        distributor=quote.distributor,
        reference_url=quote.reference_url,
        unit_cost_clp=quote.unit_cost_clp,
        includes_vat=quote.includes_vat,
        has_stock=quote.has_stock,
        shipping_cost_clp=quote.shipping_cost_clp,
        installation_cost_clp=quote.installation_cost_clp,
        warranty_cost_clp=quote.warranty_cost_clp,
        target_margin_pct=quote.target_margin_pct,
        supplier_payment_days=quote.supplier_payment_days,
        buyer_payment_days=quote.buyer_payment_days,
        confirmed_credit=quote.confirmed_credit,
        notes=quote.notes,
        created_at=quote.created_at,
        metrics=ResaleMetricsOut(**metrics),
    )


@router.post("/sync-oc", response_model=SyncOCOut)
def sync_oc(
    payload: SyncOCRequest = Body(default_factory=SyncOCRequest),
    db: Session = Depends(get_db),
) -> SyncOCOut:
    try:
        result = sync_purchase_orders_by_date(
            db,
            fecha_ddmmaaaa=payload.fecha_ddmmaaaa,
            enrich_limit=payload.enrich_limit,
            is_manual=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (TicketMissingError, TicketInvalidError) as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    except (RateLimitError, QuotaExhaustedError) as exc:
        raise HTTPException(status_code=429, detail=exc.message) from exc
    except MercadoPublicoAPIError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc

    return SyncOCOut(**result)


@router.get("/intelligence", response_model=MarketIntelligenceOut)
def get_market_intelligence(
    q: str | None = Query(default=None, max_length=200),
    buyer_id: int | None = Query(default=None, ge=1),
    supplier_id: int | None = Query(default=None, ge=1),
    region_code: int | None = Query(default=None, ge=1, le=16),
    year: int | None = Query(default=None, ge=2000, le=2100),
    include_cancelled: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> MarketIntelligenceOut:
    data = compute_market_intelligence(
        db,
        q=q,
        buyer_id=buyer_id,
        supplier_id=supplier_id,
        region_code=region_code,
        year=year,
        include_cancelled=include_cancelled,
        limit=limit,
    )
    return MarketIntelligenceOut(**data)


@router.get("/buyers", response_model=list[BuyerSummaryOut])
def list_buyers(
    q: str | None = Query(default=None, max_length=200),
    watched_only: bool = Query(default=False),
    region_code: int | None = Query(default=None, ge=1, le=16),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[BuyerSummaryOut]:
    stmt = select(Buyer)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Buyer.name.ilike(pat),
                Buyer.rut.ilike(pat),
                Buyer.organism_code.ilike(pat),
                Buyer.commune.ilike(pat),
            )
        )
    if watched_only:
        stmt = stmt.where(Buyer.is_watched.is_(True))
    if region_code is not None:
        stmt = stmt.where(Buyer.region_code == region_code)

    buyers = db.scalars(stmt.order_by(desc(Buyer.is_watched), Buyer.name.asc())).all()
    if not buyers:
        return []

    buyer_ids = [b.id for b in buyers]
    opp_counts_rows = db.execute(
        select(Opportunity.buyer_id, func.count(Opportunity.id))
        .where(Opportunity.buyer_id.in_(buyer_ids))
        .group_by(Opportunity.buyer_id)
    ).all()
    opp_counts = {bid: int(cnt) for bid, cnt in opp_counts_rows if bid is not None}

    orders = db.scalars(
        select(PurchaseOrder).where(PurchaseOrder.buyer_id.in_(buyer_ids))
    ).all()
    orders_by_buyer: dict[int, list[PurchaseOrder]] = {bid: [] for bid in buyer_ids}
    for po in orders:
        if po.buyer_id is not None:
            orders_by_buyer[po.buyer_id].append(po)

    summaries: list[BuyerSummaryOut] = []
    for buyer in buyers:
        stats = _aggregate_orders_stats(orders_by_buyer.get(buyer.id, []))
        summaries.append(
            BuyerSummaryOut(
                id=buyer.id,
                organism_code=buyer.organism_code,
                rut=buyer.rut,
                name=buyer.name,
                unit_code=buyer.unit_code,
                unit_name=buyer.unit_name,
                region_code=buyer.region_code,
                region_name=buyer.region_name,
                commune=buyer.commune,
                address=buyer.address,
                is_watched=buyer.is_watched,
                opportunities_count=opp_counts.get(buyer.id, 0),
                **stats,
            )
        )

    summaries.sort(
        key=lambda b: (
            not b.is_watched,
            -b.total_amount_clp,
            -b.opportunities_count,
            b.name.lower(),
        )
    )
    return summaries[:limit]


@router.get("/buyers/{buyer_id}", response_model=BuyerDetailOut)
def get_buyer_detail(buyer_id: int, db: Session = Depends(get_db)) -> BuyerDetailOut:
    buyer = db.get(Buyer, buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404, detail="Comprador no encontrado.")

    opp_count = (
        db.scalar(select(func.count(Opportunity.id)).where(Opportunity.buyer_id == buyer_id)) or 0
    )
    recent_opps = db.scalars(
        select(Opportunity)
        .where(Opportunity.buyer_id == buyer_id)
        .order_by(desc(Opportunity.published_at), desc(Opportunity.id))
        .limit(20)
    ).all()

    orders = db.scalars(
        select(PurchaseOrder)
        .options(selectinload(PurchaseOrder.items))
        .where(PurchaseOrder.buyer_id == buyer_id)
        .order_by(desc(func.coalesce(PurchaseOrder.created_at_source, PurchaseOrder.sent_at, PurchaseOrder.synced_at)), desc(PurchaseOrder.id))
    ).all()
    stats = _aggregate_orders_stats(orders)

    supplier_agg: dict[tuple[int | None, str], dict[str, Any]] = {}
    for po in orders:
        if classify_oc_lifecycle(po.status_code) == "cancelada":
            continue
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
                "amounts": [],
            },
        )
        entry["order_count"] += 1
        if po.total_amount_clp is not None:
            entry["amounts"].append(Decimal(po.total_amount_clp))

    top_suppliers: list[TopSupplierStatOut] = []
    for entry in supplier_agg.values():
        amounts = entry["amounts"]
        tot = _q(sum(amounts, _D0))
        avg = _q(tot / Decimal(len(amounts))) if amounts else None
        top_suppliers.append(
            TopSupplierStatOut(
                supplier_id=entry["supplier_id"],
                supplier_name=entry["supplier_name"],
                supplier_rut=entry["supplier_rut"],
                order_count=entry["order_count"],
                total_clp=tot,
                average_clp=avg,
            )
        )
    top_suppliers.sort(key=lambda s: (-s.total_clp, -s.order_count, s.supplier_name))

    return BuyerDetailOut(
        id=buyer.id,
        organism_code=buyer.organism_code,
        rut=buyer.rut,
        name=buyer.name,
        unit_code=buyer.unit_code,
        unit_name=buyer.unit_name,
        region_code=buyer.region_code,
        region_name=buyer.region_name,
        commune=buyer.commune,
        address=buyer.address,
        is_watched=buyer.is_watched,
        opportunities_count=int(opp_count),
        **stats,
        recent_opportunities=[BuyerRecentOpportunityOut.model_validate(o) for o in recent_opps],
        recent_orders=[_po_to_summary(po) for po in orders[:20]],
        top_suppliers=top_suppliers[:8],
    )


@router.post("/buyers/{buyer_id}/watch", response_model=BuyerWatchOut)
def toggle_buyer_watch(
    buyer_id: int,
    payload: BuyerWatchRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> BuyerWatchOut:
    buyer = db.get(Buyer, buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404, detail="Comprador no encontrado.")

    if payload is not None and payload.is_watched is not None:
        buyer.is_watched = payload.is_watched
    else:
        buyer.is_watched = not buyer.is_watched

    db.commit()
    db.refresh(buyer)
    return BuyerWatchOut(id=buyer.id, name=buyer.name, is_watched=buyer.is_watched)


@router.get("/suppliers", response_model=list[SupplierSummaryOut])
def list_suppliers(
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[SupplierSummaryOut]:
    stmt = select(Supplier)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Supplier.name.ilike(pat),
                Supplier.rut.ilike(pat),
                Supplier.code.ilike(pat),
                Supplier.activity.ilike(pat),
                Supplier.commune.ilike(pat),
            )
        )

    suppliers = db.scalars(stmt.order_by(Supplier.name.asc())).all()
    if not suppliers:
        return []

    supplier_ids = [s.id for s in suppliers]
    orders = db.scalars(
        select(PurchaseOrder).where(PurchaseOrder.supplier_id.in_(supplier_ids))
    ).all()
    orders_by_supplier: dict[int, list[PurchaseOrder]] = {sid: [] for sid in supplier_ids}
    for po in orders:
        if po.supplier_id is not None:
            orders_by_supplier[po.supplier_id].append(po)

    summaries: list[SupplierSummaryOut] = []
    for supplier in suppliers:
        sup_orders = orders_by_supplier.get(supplier.id, [])
        stats = _aggregate_orders_stats(sup_orders)
        distinct_buyers = {
            po.buyer_id if po.buyer_id is not None else po.buyer_name
            for po in sup_orders
            if (po.buyer_id is not None or po.buyer_name)
            and classify_oc_lifecycle(po.status_code) != "cancelada"
        }
        summaries.append(
            SupplierSummaryOut(
                id=supplier.id,
                code=supplier.code,
                rut=supplier.rut,
                name=supplier.name,
                activity=supplier.activity,
                region_name=supplier.region_name,
                commune=supplier.commune,
                distinct_buyers_count=len(distinct_buyers),
                **stats,
            )
        )

    summaries.sort(
        key=lambda s: (
            -s.total_amount_clp,
            -s.purchase_orders_count,
            s.name.lower(),
        )
    )
    return summaries[:limit]


@router.get("/suppliers/{supplier_id}", response_model=SupplierDetailOut)
def get_supplier_detail(supplier_id: int, db: Session = Depends(get_db)) -> SupplierDetailOut:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")

    orders = db.scalars(
        select(PurchaseOrder)
        .options(selectinload(PurchaseOrder.items))
        .where(PurchaseOrder.supplier_id == supplier_id)
        .order_by(desc(func.coalesce(PurchaseOrder.created_at_source, PurchaseOrder.sent_at, PurchaseOrder.synced_at)), desc(PurchaseOrder.id))
    ).all()
    stats = _aggregate_orders_stats(orders)

    buyer_agg: dict[tuple[int | None, str], dict[str, Any]] = {}
    distinct_buyers = set()
    for po in orders:
        if classify_oc_lifecycle(po.status_code) == "cancelada":
            continue
        b_name = po.buyer_name or "Organismo sin nombre"
        if po.buyer_id is not None or po.buyer_name:
            distinct_buyers.add(po.buyer_id if po.buyer_id is not None else po.buyer_name)
        key = (po.buyer_id, b_name)
        entry = buyer_agg.setdefault(
            key,
            {
                "buyer_id": po.buyer_id,
                "buyer_name": b_name,
                "buyer_rut": po.buyer_rut,
                "order_count": 0,
                "amounts": [],
            },
        )
        entry["order_count"] += 1
        if po.total_amount_clp is not None:
            entry["amounts"].append(Decimal(po.total_amount_clp))

    top_buyers: list[TopBuyerStatOut] = []
    for entry in buyer_agg.values():
        amounts = entry["amounts"]
        tot = _q(sum(amounts, _D0))
        avg = _q(tot / Decimal(len(amounts))) if amounts else None
        top_buyers.append(
            TopBuyerStatOut(
                buyer_id=entry["buyer_id"],
                buyer_name=entry["buyer_name"],
                buyer_rut=entry["buyer_rut"],
                order_count=entry["order_count"],
                total_clp=tot,
                average_clp=avg,
            )
        )
    top_buyers.sort(key=lambda b: (-b.total_clp, -b.order_count, b.buyer_name))

    return SupplierDetailOut(
        id=supplier.id,
        code=supplier.code,
        rut=supplier.rut,
        name=supplier.name,
        activity=supplier.activity,
        region_name=supplier.region_name,
        commune=supplier.commune,
        distinct_buyers_count=len(distinct_buyers),
        **stats,
        recent_orders=[_po_to_summary(po) for po in orders[:30]],
        top_buyers=top_buyers[:8],
    )


@router.get("/resale-quotes", response_model=list[ResaleQuoteOut])
def list_resale_quotes(
    opportunity_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
) -> list[ResaleQuoteOut]:
    stmt = select(ResaleQuote)
    if opportunity_id is not None:
        stmt = stmt.where(ResaleQuote.opportunity_id == opportunity_id)
    quotes = db.scalars(stmt.order_by(desc(ResaleQuote.created_at), desc(ResaleQuote.id))).all()
    return [_build_resale_quote_out(q) for q in quotes]


@router.post("/resale-quotes", response_model=ResaleQuoteOut)
def create_resale_quote(
    payload: ResaleQuoteCreate,
    db: Session = Depends(get_db),
) -> ResaleQuoteOut:
    if payload.opportunity_id is not None:
        opp = db.get(Opportunity, payload.opportunity_id)
        if opp is None:
            raise HTTPException(status_code=404, detail="Oportunidad asociada no encontrada.")

    quote = ResaleQuote(
        opportunity_id=payload.opportunity_id,
        product_name=payload.product_name.strip(),
        brand=payload.brand.strip() if payload.brand else None,
        model=payload.model.strip() if payload.model else None,
        sku=payload.sku.strip() if payload.sku else None,
        quantity=payload.quantity,
        distributor=payload.distributor.strip() if payload.distributor else None,
        reference_url=payload.reference_url.strip() if payload.reference_url else None,
        unit_cost_clp=payload.unit_cost_clp,
        includes_vat=payload.includes_vat,
        has_stock=payload.has_stock,
        shipping_cost_clp=payload.shipping_cost_clp,
        installation_cost_clp=payload.installation_cost_clp,
        warranty_cost_clp=payload.warranty_cost_clp,
        target_margin_pct=payload.target_margin_pct,
        supplier_payment_days=payload.supplier_payment_days,
        buyer_payment_days=payload.buyer_payment_days,
        confirmed_credit=payload.confirmed_credit,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(quote)
    db.commit()
    db.refresh(quote)
    return _build_resale_quote_out(quote)


@router.delete("/resale-quotes/{quote_id}")
def delete_resale_quote(quote_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    quote = db.get(ResaleQuote, quote_id)
    if quote is None:
        raise HTTPException(status_code=404, detail="Cotización de reventa no encontrada.")
    db.delete(quote)
    db.commit()
    return {"deleted": True, "id": quote_id}
