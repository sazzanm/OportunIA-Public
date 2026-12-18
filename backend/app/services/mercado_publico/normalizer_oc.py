from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.services.mercado_publico.normalizer import (
    REGION_CODE_TO_NAME,
    infer_region_code,
    parse_dt,
    to_decimal,
)

OC_STATUS_LABELS: dict[str, str] = {
    "4": "Enviada a proveedor",
    "5": "En proceso",
    "6": "Aceptada",
    "9": "Cancelada",
    "12": "Recepción conforme",
    "13": "Pendiente de recepcionar",
    "14": "Recepcionada parcialmente",
    "15": "Recepción conforme incompleta",
}

OC_PAYMENT_TERMS: dict[str, str] = {
    "1": "15 días",
    "2": "30 días",
    "39": "Otra",
    "46": "50 días",
    "47": "60 días",
}

OC_DISPATCH_TYPES: dict[str, str] = {
    "7": "Despachar a Dirección de envío",
    "9": "Despachar según programa adjuntado",
    "12": "Otra Forma de Despacho, Ver Instruc.",
    "14": "Retiramos de su bodega",
    "20": "Despacho por courier o encomienda aérea",
    "21": "Despacho por courier o encomienda terrestre",
    "22": "A convenir",
}

_OC_CANCELLED_CODES = frozenset({"9"})
_OC_PENDING_CODES = frozenset({"4", "5", "13"})
_OC_ACCEPTED_CODES = frozenset({"6", "12", "14", "15"})


@dataclass
class NormalizedPurchaseOrderItem:
    correlative: int | None
    category_code: str | None
    category_name: str | None
    product_code: str | None
    buyer_spec: str | None
    supplier_spec: str | None
    quantity: Decimal | None
    currency: str | None
    unit_price_net: Decimal | None
    total_amount: Decimal | None


@dataclass
class NormalizedPurchaseOrder:
    oc_code: str
    title: str
    status_code: str
    tender_code: str | None = None
    description: str | None = None
    oc_type: str | None = None
    status_label: str | None = None
    buyer_code: str | None = None
    buyer_unit_code: str | None = None
    buyer_unit_name: str | None = None
    buyer_name: str | None = None
    buyer_rut: str | None = None
    buyer_address: str | None = None
    region_code: int | None = None
    region_name: str | None = None
    commune: str | None = None
    supplier_code: str | None = None
    supplier_rut: str | None = None
    supplier_name: str | None = None
    supplier_activity: str | None = None
    supplier_region_name: str | None = None
    supplier_commune: str | None = None
    currency: str | None = None
    net_amount: Decimal | None = None
    tax_amount: Decimal | None = None
    discounts_amount: Decimal | None = None
    charges_amount: Decimal | None = None
    total_amount: Decimal | None = None
    total_amount_clp: Decimal | None = None
    payment_terms: str | None = None
    dispatch_type: str | None = None
    created_at_source: datetime | None = None
    sent_at: datetime | None = None
    accepted_at: datetime | None = None
    cancelled_at: datetime | None = None
    detail_fetched: bool = False
    raw_json: str = ""
    items: list[NormalizedPurchaseOrderItem] = field(default_factory=list)


def classify_oc_lifecycle(status_code: str | int | None) -> str:
    """Clasifica el ciclo de vida de una Orden de Compra."""
    if status_code is None:
        return "desconocido"
    code = str(status_code).strip()
    if code in _OC_CANCELLED_CODES:
        return "cancelada"
    if code in _OC_PENDING_CODES:
        return "pendiente"
    if code in _OC_ACCEPTED_CODES:
        return "aceptada"
    return "desconocido"


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    text = str(val).strip()
    return text or None


def _map_code_label(raw: Any, mapping: dict[str, str]) -> str | None:
    text = _clean_str(raw)
    if text is None:
        return None
    return mapping.get(text, text)


def normalize_oc_item(item: dict[str, Any], *, is_detail: bool = False) -> NormalizedPurchaseOrder:
    oc_code = _clean_str(item.get("Codigo")) or ""
    status_raw = item.get("CodigoEstado")
    status_code = _clean_str(status_raw) or "desconocido"
    status_label = _clean_str(item.get("Estado")) or OC_STATUS_LABELS.get(status_code)

    comprador = item.get("Comprador") if isinstance(item.get("Comprador"), dict) else {}
    proveedor = item.get("Proveedor") if isinstance(item.get("Proveedor"), dict) else {}
    fechas = item.get("Fechas") if isinstance(item.get("Fechas"), dict) else {}

    region_name = _clean_str(comprador.get("RegionUnidad") or comprador.get("Region"))
    region_code = infer_region_code(region_name)
    if region_name is None and region_code is not None:
        region_name = REGION_CODE_TO_NAME.get(region_code)

    currency = _clean_str(item.get("TipoMoneda") or item.get("Moneda"))
    net_amount = to_decimal(item.get("TotalNeto"))
    tax_amount = to_decimal(item.get("Impuestos"))
    discounts_amount = to_decimal(item.get("Descuentos"))
    charges_amount = to_decimal(item.get("Cargos"))
    total_amount = to_decimal(item.get("Total"))
    total_amount_clp = total_amount if (total_amount is not None and (currency or "").upper() == "CLP") else None

    raw_items_container = item.get("Items")
    if isinstance(raw_items_container, dict):
        raw_items = raw_items_container.get("Listado") or []
    elif isinstance(raw_items_container, list):
        raw_items = raw_items_container
    else:
        raw_items = []

    items: list[NormalizedPurchaseOrderItem] = []
    for idx, prod in enumerate(raw_items, start=1):
        if not isinstance(prod, dict):
            continue
        correlative_raw = prod.get("Correlativo")
        try:
            correlative = int(correlative_raw) if correlative_raw is not None else idx
        except (TypeError, ValueError):
            correlative = idx

        item_currency = _clean_str(prod.get("Moneda")) or currency
        items.append(
            NormalizedPurchaseOrderItem(
                correlative=correlative,
                category_code=_clean_str(prod.get("CodigoCategoria")),
                category_name=_clean_str(prod.get("Categoria")),
                product_code=_clean_str(prod.get("CodigoProducto")),
                buyer_spec=_clean_str(prod.get("EspecificacionComprador")),
                supplier_spec=_clean_str(prod.get("EspecificacionProveedor")),
                quantity=to_decimal(prod.get("Cantidad")),
                currency=item_currency,
                unit_price_net=to_decimal(prod.get("PrecioNeto")),
                total_amount=to_decimal(prod.get("Total")),
            )
        )

    effective_detail = bool(is_detail or items or comprador or proveedor or net_amount is not None)

    return NormalizedPurchaseOrder(
        oc_code=oc_code,
        tender_code=_clean_str(item.get("CodigoLicitacion")),
        title=_clean_str(item.get("Nombre")) or oc_code or "Orden de compra sin nombre",
        description=_clean_str(item.get("Descripcion")),
        oc_type=_clean_str(item.get("Tipo")),
        status_code=status_code,
        status_label=status_label,
        buyer_code=_clean_str(comprador.get("CodigoOrganismo")),
        buyer_unit_code=_clean_str(comprador.get("CodigoUnidad")),
        buyer_unit_name=_clean_str(comprador.get("NombreUnidad")),
        buyer_name=_clean_str(comprador.get("NombreOrganismo")),
        buyer_rut=_clean_str(comprador.get("RutUnidad")),
        buyer_address=_clean_str(comprador.get("DireccionUnidad")),
        region_code=region_code,
        region_name=region_name,
        commune=_clean_str(comprador.get("ComunaUnidad") or comprador.get("Comuna")),
        supplier_code=_clean_str(proveedor.get("Codigo") or proveedor.get("CodigoEmpresa")),
        supplier_rut=_clean_str(proveedor.get("RutSucursal") or proveedor.get("Rut")),
        supplier_name=_clean_str(proveedor.get("Nombre")),
        supplier_activity=_clean_str(proveedor.get("Actividad")),
        supplier_region_name=_clean_str(proveedor.get("Region") or proveedor.get("RegionSucursal")),
        supplier_commune=_clean_str(proveedor.get("Comuna") or proveedor.get("ComunaSucursal")),
        currency=currency,
        net_amount=net_amount,
        tax_amount=tax_amount,
        discounts_amount=discounts_amount,
        charges_amount=charges_amount,
        total_amount=total_amount,
        total_amount_clp=total_amount_clp,
        payment_terms=_map_code_label(item.get("FormaPago"), OC_PAYMENT_TERMS),
        dispatch_type=_map_code_label(item.get("TipoDespacho"), OC_DISPATCH_TYPES),
        created_at_source=parse_dt(fechas.get("FechaCreacion") or item.get("FechaCreacion")),
        sent_at=parse_dt(fechas.get("FechaEnvio") or item.get("FechaEnvio")),
        accepted_at=parse_dt(fechas.get("FechaAceptacion") or item.get("FechaAceptacion")),
        cancelled_at=parse_dt(fechas.get("FechaCancelacion") or item.get("FechaCancelacion")),
        detail_fetched=effective_detail,
        raw_json=json.dumps(item, ensure_ascii=False),
        items=items,
    )


def parse_oc_response(
    payload: dict[str, Any],
    *,
    is_detail: bool = False,
) -> list[NormalizedPurchaseOrder]:
    """Normaliza una respuesta de `ordenesdecompra.json` (listado o detalle único)."""
    if not isinstance(payload, dict):
        return []

    listado = payload.get("Listado")
    if isinstance(listado, list):
        results: list[NormalizedPurchaseOrder] = []
        for entry in listado:
            if isinstance(entry, dict) and _clean_str(entry.get("Codigo")):
                results.append(normalize_oc_item(entry, is_detail=is_detail))
        return results

    if _clean_str(payload.get("Codigo")):
        return [normalize_oc_item(payload, is_detail=is_detail)]

    return []
