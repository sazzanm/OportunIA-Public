from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

SANTIAGO_TZ = ZoneInfo("America/Santiago")

LICITACION_STATUS_LABELS: dict[str, str] = {
    "5": "Publicada",
    "6": "Cerrada",
    "7": "Desierta",
    "8": "Adjudicada",
    "18": "Revocada",
    "19": "Suspendida",
}

LICITACION_PAYMENT_MODALITIES: dict[str, str] = {
    "1": "Pago a 30 días",
    "2": "Pago a 30, 60 y 90 días",
    "3": "Pago al día",
    "4": "Pago Anual",
    "5": "Pago Bimensual",
    "6": "Pago Contra Entrega Conforme",
    "7": "Pagos Mensuales",
    "8": "Pago Por Estado de Avance",
    "9": "Pago Trimestral",
    "10": "Pago a 60 días",
}

REGION_NAME_TO_CODE: dict[str, int] = {
    "tarapaca": 1,
    "antofagasta": 2,
    "atacama": 3,
    "coquimbo": 4,
    "valparaiso": 5,
    "ohiggins": 6,
    "libertador": 6,
    "maule": 7,
    "biobio": 8,
    "bio bio": 8,
    "araucania": 9,
    "los lagos": 10,
    "aysen": 11,
    "aisen": 11,
    "magallanes": 12,
    "metropolitana": 13,
    "santiago": 13,
    "los rios": 14,
    "arica": 15,
    "nuble": 16,
}

REGION_CODE_TO_NAME: dict[int, str] = {
    1: "Tarapacá",
    2: "Antofagasta",
    3: "Atacama",
    4: "Coquimbo",
    5: "Valparaíso",
    6: "O'Higgins",
    7: "Maule",
    8: "Biobío",
    9: "La Araucanía",
    10: "Los Lagos",
    11: "Aysén",
    12: "Magallanes y Antártica",
    13: "Metropolitana",
    14: "Los Ríos",
    15: "Arica y Parinacota",
    16: "Ñuble",
}


@dataclass
class NormalizedItem:
    correlative: int | None
    product_code: str | None
    category_code: str | None
    category_name: str | None
    name: str
    description: str | None
    unit_of_measure: str | None
    quantity: Decimal | None


@dataclass
class NormalizedDocument:
    external_doc_id: str | None
    filename: str
    doc_type: str | None = None
    source_url: str | None = None


@dataclass
class NormalizedOpportunity:
    source: str
    mechanism: str
    external_code: str
    title: str
    status_code: str
    official_url: str
    process_type: str | None = None
    description: str | None = None
    status_label: str | None = None
    call_number: int | None = None
    call_label: str | None = None
    buyer_organism_code: str | None = None
    buyer_rut: str | None = None
    buyer_name: str | None = None
    buyer_unit_code: str | None = None
    buyer_unit_name: str | None = None
    buyer_address: str | None = None
    region_code: int | None = None
    region_name: str | None = None
    commune: str | None = None
    delivery_address: str | None = None
    delivery_days: int | None = None
    published_at: datetime | None = None
    closing_at: datetime | None = None
    questions_start_at: datetime | None = None
    questions_end_at: datetime | None = None
    answers_at: datetime | None = None
    source_updated_at: datetime | None = None
    currency: str | None = None
    budget_type: str | None = None
    budget_amount: Decimal | None = None
    budget_amount_clp: Decimal | None = None
    budget_visible: bool | None = None
    payment_terms_raw: str | None = None
    offers_count: int | None = None
    related_oc_id: int | None = None
    related_oc_internal_id: int | None = None
    related_oc_code: str | None = None
    detail_fetched: bool = False
    raw_json: str = ""
    content_hash: str = ""
    items: list[NormalizedItem] = field(default_factory=list)
    documents: list[NormalizedDocument] = field(default_factory=list)


def to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError):
        return None


def parse_dt(val: Any) -> datetime | None:
    if not val or not isinstance(val, str):
        return None
    raw = val.strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=SANTIAGO_TZ)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def infer_region_code(region_name: str | None) -> int | None:
    if not region_name:
        return None
    norm = (
        region_name.lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
        .replace("'", "")
    )
    for key, code in REGION_NAME_TO_CODE.items():
        if key in norm:
            return code
    return None


def build_official_url(mechanism: str, external_code: str) -> str:
    if mechanism == "compra_agil":
        return f"https://buscador.mercadopublico.cl/ficha?code={external_code}"
    return f"https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?idlicitacion={external_code}"


def compute_content_hash(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def normalize_compra_agil_item(item: dict[str, Any], *, is_detail: bool) -> NormalizedOpportunity:
    codigo = str(item.get("codigo") or "").strip()
    estado = item.get("estado") or {}
    conv = item.get("convocatoria") or {}
    fechas = item.get("fechas") or {}
    inst = item.get("institucion") or {}
    resumen = item.get("resumen") or {}
    entrega = item.get("entrega") or {}
    oc = item.get("orden_compra") or {}

    if is_detail:
        pres = item.get("presupuesto") or {}
        budget_amount = to_decimal(
            pres.get("monto_disponible") if pres.get("monto_disponible") is not None else pres.get("presupuesto_estimado")
        )
        budget_clp = to_decimal(pres.get("monto_disponible_clp")) or (
            budget_amount if pres.get("moneda") == "CLP" else None
        )
        currency = pres.get("moneda")
        budget_type = pres.get("tipo_presupuesto")
    else:
        montos = item.get("montos") or {}
        budget_amount = to_decimal(montos.get("monto_disponible"))
        budget_clp = to_decimal(montos.get("monto_disponible_clp")) or (
            budget_amount if montos.get("moneda") == "CLP" else None
        )
        currency = montos.get("moneda")
        budget_type = None

    call_num_raw = conv.get("estado_convocatoria")
    call_number = int(call_num_raw) if call_num_raw in (1, 2) else None
    call_label = conv.get("descripcion")

    region_code = inst.get("region")
    region_name = inst.get("nombre_region") or (REGION_CODE_TO_NAME.get(region_code) if region_code else None)
    if region_code is None and region_name:
        region_code = infer_region_code(region_name)

    items: list[NormalizedItem] = []
    for idx, prod in enumerate(item.get("productos_solicitados") or [], start=1):
        items.append(
            NormalizedItem(
                correlative=idx,
                product_code=str(prod.get("codigo_producto")) if prod.get("codigo_producto") is not None else None,
                category_code=None,
                category_name=None,
                name=str(prod.get("nombre") or "Ítem sin nombre"),
                description=prod.get("descripcion"),
                unit_of_measure=prod.get("unidad_medida"),
                quantity=to_decimal(prod.get("cantidad")),
            )
        )

    docs: list[NormalizedDocument] = []
    for doc in item.get("documentos") or []:
        if doc.get("nombre"):
            docs.append(
                NormalizedDocument(
                    external_doc_id=str(doc.get("id")) if doc.get("id") else None,
                    filename=str(doc.get("nombre")),
                    doc_type="adjunto_compra_agil",
                    source_url=None,
                )
            )

    raw_json = json.dumps(item, ensure_ascii=False)
    return NormalizedOpportunity(
        source="mercado_publico",
        mechanism="compra_agil",
        external_code=codigo,
        process_type="COT",
        title=str(item.get("nombre") or codigo),
        description=item.get("descripcion"),
        status_code=str(estado.get("codigo") or estado.get("id_estado") or "desconocido"),
        status_label=estado.get("glosa"),
        call_number=call_number,
        call_label=call_label,
        buyer_rut=inst.get("rut"),
        buyer_name=inst.get("organismo_comprador"),
        buyer_unit_name=inst.get("unidad_compra"),
        region_code=int(region_code) if region_code is not None else None,
        region_name=region_name,
        delivery_address=entrega.get("direccion_entrega"),
        delivery_days=int(entrega["plazo_entrega_dias"]) if entrega.get("plazo_entrega_dias") is not None else None,
        published_at=parse_dt(fechas.get("fecha_publicacion")),
        closing_at=parse_dt(fechas.get("fecha_cierre")),
        source_updated_at=parse_dt(fechas.get("fecha_ultimo_cambio")),
        currency=currency,
        budget_type=budget_type,
        budget_amount=budget_amount,
        budget_amount_clp=budget_clp,
        budget_visible=budget_amount is not None,
        offers_count=resumen.get("total_ofertas_recibidas"),
        related_oc_id=oc.get("id_orden_compra"),
        related_oc_internal_id=oc.get("id_oc"),
        related_oc_code=oc.get("codigo_orden_compra"),
        official_url=build_official_url("compra_agil", codigo),
        detail_fetched=is_detail,
        raw_json=raw_json,
        content_hash=compute_content_hash(item),
        items=items,
        documents=docs,
    )


def normalize_licitacion_item(item: dict[str, Any], *, is_detail: bool) -> NormalizedOpportunity:
    codigo = str(item.get("CodigoExterno") or "").strip()
    status_code_raw = item.get("CodigoEstado")
    status_code = str(status_code_raw) if status_code_raw is not None else "desconocido"
    status_label = item.get("Estado") or LICITACION_STATUS_LABELS.get(status_code)

    comprador = item.get("Comprador") or {}
    fechas = item.get("Fechas") or {}

    region_name = comprador.get("RegionUnidad")
    region_code = infer_region_code(region_name)

    closing_at = parse_dt(fechas.get("FechaCierre")) or parse_dt(item.get("FechaCierre"))
    published_at = parse_dt(fechas.get("FechaPublicacion")) or parse_dt(fechas.get("FechaCreacion"))

    visibilidad = item.get("VisibilidadMonto")
    budget_visible = bool(visibilidad == 1) if visibilidad is not None else None
    monto = to_decimal(item.get("MontoEstimado")) if budget_visible is not False else None
    currency = item.get("Moneda")
    monto_clp = monto if (monto is not None and (currency or "CLP") == "CLP") else None

    estimacion_map = {1: "Disponible", 2: "Referencial", 3: "No estimable"}
    budget_type = estimacion_map.get(item.get("Estimacion"))
    modalidad_raw = item.get("Modalidad")
    payment_terms = (
        LICITACION_PAYMENT_MODALITIES.get(str(modalidad_raw))
        if modalidad_raw is not None
        else None
    )

    items: list[NormalizedItem] = []
    raw_items = ((item.get("Items") or {}).get("Listado")) or []
    for prod in raw_items:
        items.append(
            NormalizedItem(
                correlative=prod.get("Correlativo"),
                product_code=str(prod.get("CodigoProducto")) if prod.get("CodigoProducto") is not None else None,
                category_code=str(prod.get("CodigoCategoria")) if prod.get("CodigoCategoria") is not None else None,
                category_name=prod.get("Categoria"),
                name=str(prod.get("NombreProducto") or "Ítem sin nombre"),
                description=prod.get("Descripcion"),
                unit_of_measure=prod.get("UnidadMedida"),
                quantity=to_decimal(prod.get("Cantidad")),
            )
        )

    return NormalizedOpportunity(
        source="mercado_publico",
        mechanism="licitacion",
        external_code=codigo,
        process_type=item.get("Tipo"),
        title=str(item.get("Nombre") or codigo),
        description=item.get("Descripcion"),
        status_code=status_code,
        status_label=status_label,
        call_number=None,  # Licitaciones no usan llamado 1/2 EMT de Compra Ágil
        call_label=None,
        buyer_organism_code=str(comprador.get("CodigoOrganismo")) if comprador.get("CodigoOrganismo") else None,
        buyer_rut=comprador.get("RutUnidad"),
        buyer_name=comprador.get("NombreOrganismo"),
        buyer_unit_code=str(comprador.get("CodigoUnidad")) if comprador.get("CodigoUnidad") else None,
        buyer_unit_name=comprador.get("NombreUnidad"),
        buyer_address=comprador.get("DireccionUnidad"),
        region_code=region_code,
        region_name=region_name or (REGION_CODE_TO_NAME.get(region_code) if region_code else None),
        commune=comprador.get("ComunaUnidad"),
        delivery_address=item.get("DireccionEntrega"),
        published_at=published_at,
        closing_at=closing_at,
        questions_start_at=parse_dt(fechas.get("FechaInicio")),
        questions_end_at=parse_dt(fechas.get("FechaFinal")),
        answers_at=parse_dt(fechas.get("FechaPubRespuestas")),
        currency=currency,
        budget_type=budget_type,
        budget_amount=monto,
        budget_amount_clp=monto_clp,
        budget_visible=budget_visible,
        payment_terms_raw=payment_terms,
        official_url=build_official_url("licitacion", codigo),
        detail_fetched=is_detail,
        raw_json=json.dumps(item, ensure_ascii=False),
        content_hash=compute_content_hash(item),
        items=items,
        documents=[],
    )
