from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.fts import upsert_opportunity_fts
from app.database.session import get_session_factory
from app.models.intelligence import Favorite
from app.models.opportunity import (
    Buyer,
    Opportunity,
    OpportunityDocument,
    OpportunityItem,
    OpportunityVersion,
)
from app.models.sync import SyncCheckpoint, SyncRun
from app.models.tracking import Submission
from app.services.notifications.service import create_notification_if_new
from app.services.mercado_publico.client_v1 import MercadoPublicoV1Client
from app.services.mercado_publico.client_v2 import CompraAgilV2Client
from app.services.mercado_publico.errors import MercadoPublicoAPIError, RateLimitError
from app.services.mercado_publico.normalizer import (
    NormalizedOpportunity,
    normalize_compra_agil_item,
    normalize_licitacion_item,
)
from app.services.mercado_publico.quota import QuotaManager

logger = logging.getLogger(__name__)

_SYNC_RUN_LOCK = threading.Lock()
_BATCH_COMMIT_SIZE = 250


class SyncAlreadyRunningError(RuntimeError):
    """Ya existe una sincronización activa en curso."""


def _run_post_sync_analysis(db: Session, touched_ids: list[int]) -> None:
    if not touched_ids:
        return
    try:
        from app.services.intelligence.orchestrator import analyze_opportunities
    except ImportError:
        logger.debug("Orquestador de inteligencia aún no disponible; omitiendo análisis post-sync.")
        return
    analyze_opportunities(db, opportunity_ids=touched_ids)


class SyncService:
    """Coordina la sincronización incremental y el enriquecimiento selectivo de oportunidades."""

    def __init__(
        self,
        db: Session,
        *,
        v1_client: MercadoPublicoV1Client | None = None,
        v2_client: CompraAgilV2Client | None = None,
    ) -> None:
        self.db = db
        self.quota = QuotaManager(db)
        self.v1 = v1_client or MercadoPublicoV1Client(self.quota)
        self.v2 = v2_client or CompraAgilV2Client(self.quota)

    def _upsert_buyer(self, norm: NormalizedOpportunity) -> Buyer | None:
        if not norm.buyer_name and not norm.buyer_rut and not norm.buyer_organism_code:
            return None

        buyer: Buyer | None = None
        if norm.buyer_organism_code:
            buyer = self.db.scalar(
                select(Buyer).where(Buyer.organism_code == norm.buyer_organism_code)
            )
        if buyer is None and norm.buyer_rut:
            buyer = self.db.scalar(select(Buyer).where(Buyer.rut == norm.buyer_rut))
        if buyer is None and norm.buyer_name:
            buyer = self.db.scalar(select(Buyer).where(Buyer.name == norm.buyer_name))

        if buyer is None:
            buyer = Buyer(
                organism_code=norm.buyer_organism_code,
                rut=norm.buyer_rut,
                name=norm.buyer_name or "Organismo sin nombre",
                unit_code=norm.buyer_unit_code,
                unit_name=norm.buyer_unit_name,
                region_code=norm.region_code,
                region_name=norm.region_name,
                commune=norm.commune,
                address=norm.buyer_address,
            )
            self.db.add(buyer)
            self.db.flush()
        else:
            if norm.buyer_organism_code and not buyer.organism_code:
                buyer.organism_code = norm.buyer_organism_code
            if norm.buyer_rut and not buyer.rut:
                buyer.rut = norm.buyer_rut
            if norm.buyer_unit_name and not buyer.unit_name:
                buyer.unit_name = norm.buyer_unit_name
            if norm.region_code and not buyer.region_code:
                buyer.region_code = norm.region_code
            if norm.region_name and not buyer.region_name:
                buyer.region_name = norm.region_name
            if norm.commune and not buyer.commune:
                buyer.commune = norm.commune

        return buyer

    def upsert_normalized_opportunity(self, norm: NormalizedOpportunity) -> tuple[Opportunity, bool, bool]:
        """Inserta o actualiza una oportunidad evitando duplicados y conservando historial."""
        now = datetime.now(timezone.utc)

        opp = self.db.scalar(
            select(Opportunity).where(
                Opportunity.source == norm.source,
                Opportunity.mechanism == norm.mechanism,
                Opportunity.external_code == norm.external_code,
            )
        )

        # Ruta rápida: si el contenido no cambió y no estamos subiendo de resumen a detalle,
        # solo actualizamos last_synced_at y evitamos reescribir FTS5 o hacer flush por ítem.
        if (
            opp is not None
            and opp.content_hash is not None
            and opp.content_hash == norm.content_hash
            and not (norm.detail_fetched and not opp.detail_fetched)
            and not (norm.closing_at is not None and _dt_changed(opp.closing_at, norm.closing_at))
            and opp.status_code == norm.status_code
        ):
            opp.last_synced_at = now
            return opp, False, False

        buyer = self._upsert_buyer(norm)
        created = False
        updated = False

        if opp is None:
            created = True
            opp = Opportunity(
                source=norm.source,
                mechanism=norm.mechanism,
                external_code=norm.external_code,
                process_type=norm.process_type,
                title=norm.title,
                description=norm.description,
                status_code=norm.status_code,
                status_label=norm.status_label,
                call_number=norm.call_number,
                call_label=norm.call_label,
                buyer_id=buyer.id if buyer else None,
                buyer_name=norm.buyer_name,
                buyer_rut=norm.buyer_rut,
                region_code=norm.region_code,
                region_name=norm.region_name,
                commune=norm.commune,
                delivery_address=norm.delivery_address,
                delivery_days=norm.delivery_days,
                published_at=norm.published_at,
                closing_at=norm.closing_at,
                questions_start_at=norm.questions_start_at,
                questions_end_at=norm.questions_end_at,
                answers_at=norm.answers_at,
                source_updated_at=norm.source_updated_at,
                currency=norm.currency,
                budget_type=norm.budget_type,
                budget_amount=norm.budget_amount,
                budget_amount_clp=norm.budget_amount_clp,
                budget_visible=norm.budget_visible,
                payment_terms_raw=norm.payment_terms_raw,
                offers_count=norm.offers_count,
                related_oc_id=norm.related_oc_id,
                related_oc_internal_id=norm.related_oc_internal_id,
                related_oc_code=norm.related_oc_code,
                official_url=norm.official_url,
                detail_fetched=norm.detail_fetched,
                is_fixture=False,
                raw_summary_json=None if norm.detail_fetched else norm.raw_json,
                raw_detail_json=norm.raw_json if norm.detail_fetched else None,
                content_hash=norm.content_hash,
                first_seen_at=now,
                last_synced_at=now,
            )
            self.db.add(opp)
            self.db.flush()
        else:
            changes: list[str] = []
            prev_status = opp.status_code
            prev_closing = opp.closing_at
            status_changed = opp.status_code != norm.status_code
            closing_changed = norm.closing_at is not None and _dt_changed(opp.closing_at, norm.closing_at)

            if status_changed:
                changes.append(f"Estado: {opp.status_code} -> {norm.status_code}")
            if closing_changed:
                changes.append("Modificación de fecha de cierre")
            if norm.call_number is not None and opp.call_number != norm.call_number:
                changes.append(f"Llamado: {opp.call_number} -> {norm.call_number}")
            if norm.budget_amount_clp is not None and opp.budget_amount_clp != norm.budget_amount_clp:
                changes.append("Actualización de presupuesto")

            if changes:
                self.db.add(
                    OpportunityVersion(
                        opportunity_id=opp.id,
                        change_summary="; ".join(changes),
                        previous_status=prev_status,
                        new_status=norm.status_code,
                        previous_closing_at=prev_closing,
                        new_closing_at=norm.closing_at,
                        snapshot_json=json.dumps(
                            {
                                "title": opp.title,
                                "status_code": prev_status,
                                "closing_at": prev_closing.isoformat() if prev_closing else None,
                                "call_number": opp.call_number,
                            },
                            ensure_ascii=False,
                        ),
                    )
                )

            if opp.content_hash != norm.content_hash or (norm.detail_fetched and not opp.detail_fetched):
                updated = True

            opp.process_type = norm.process_type or opp.process_type
            opp.title = norm.title or opp.title
            if norm.description is not None:
                opp.description = norm.description
            opp.status_code = norm.status_code
            opp.status_label = norm.status_label or opp.status_label
            if norm.call_number is not None:
                opp.call_number = norm.call_number
                opp.call_label = norm.call_label
            if buyer is not None:
                opp.buyer_id = buyer.id
            opp.buyer_name = norm.buyer_name or opp.buyer_name
            opp.buyer_rut = norm.buyer_rut or opp.buyer_rut
            opp.region_code = norm.region_code if norm.region_code is not None else opp.region_code
            opp.region_name = norm.region_name or opp.region_name
            opp.commune = norm.commune or opp.commune
            opp.delivery_address = norm.delivery_address or opp.delivery_address
            opp.delivery_days = norm.delivery_days if norm.delivery_days is not None else opp.delivery_days
            opp.published_at = norm.published_at or opp.published_at
            opp.closing_at = norm.closing_at or opp.closing_at
            opp.questions_start_at = norm.questions_start_at or opp.questions_start_at
            opp.questions_end_at = norm.questions_end_at or opp.questions_end_at
            opp.answers_at = norm.answers_at or opp.answers_at
            opp.source_updated_at = norm.source_updated_at or opp.source_updated_at
            opp.currency = norm.currency or opp.currency
            opp.budget_type = norm.budget_type or opp.budget_type
            if norm.budget_amount is not None:
                opp.budget_amount = norm.budget_amount
            if norm.budget_amount_clp is not None:
                opp.budget_amount_clp = norm.budget_amount_clp
            if norm.budget_visible is not None:
                opp.budget_visible = norm.budget_visible
            opp.payment_terms_raw = norm.payment_terms_raw or opp.payment_terms_raw
            if norm.offers_count is not None:
                opp.offers_count = norm.offers_count
            if norm.related_oc_id is not None:
                opp.related_oc_id = norm.related_oc_id
            if norm.related_oc_internal_id is not None:
                opp.related_oc_internal_id = norm.related_oc_internal_id
            if norm.related_oc_code is not None:
                opp.related_oc_code = norm.related_oc_code

            if norm.detail_fetched:
                opp.detail_fetched = True
                opp.raw_detail_json = norm.raw_json
            else:
                opp.raw_summary_json = norm.raw_json
            opp.content_hash = norm.content_hash
            opp.last_synced_at = now

            if closing_changed or status_changed:
                updated = True
                is_fav = (
                    self.db.scalar(select(Favorite.id).where(Favorite.opportunity_id == opp.id).limit(1))
                    is not None
                )
                is_sub = (
                    self.db.scalar(select(Submission.id).where(Submission.opportunity_id == opp.id).limit(1))
                    is not None
                )
                if is_fav or is_sub:
                    closing_iso = _iso_utc(opp.closing_at)
                    event_type = "closing_date_changed" if closing_changed else "status_changed"
                    if closing_changed and status_changed:
                        title = f"Cambio de cierre y estado: {opp.external_code}"
                    elif closing_changed:
                        title = f"Cambio en fecha de cierre: {opp.external_code}"
                    else:
                        title = f"Cambio de estado: {opp.external_code}"
                    create_notification_if_new(
                        self.db,
                        event_type=event_type,
                        dedup_key=f"opp_change:{opp.id}:{closing_iso}:{opp.status_code}",
                        severity="warning",
                        title=title,
                        message=f"'{opp.title[:140]}': {'; '.join(changes)}.",
                        opportunity_id=opp.id,
                        action_path=f"/oportunidades/{opp.id}",
                        commit=False,
                    )

        # Actualizar ítems solo cuando llegan en el payload (resumen Compra Ágil no los trae, detalle sí)
        if norm.detail_fetched or norm.items:
            opp.items.clear()
            for it in norm.items:
                opp.items.append(
                    OpportunityItem(
                        correlative=it.correlative,
                        product_code=it.product_code,
                        category_code=it.category_code,
                        category_name=it.category_name,
                        name=it.name,
                        description=it.description,
                        unit_of_measure=it.unit_of_measure,
                        quantity=it.quantity,
                    )
                )

        if norm.documents:
            existing_manual = [d for d in opp.documents if d.is_manual_upload]
            opp.documents = existing_manual
            for doc in norm.documents:
                opp.documents.append(
                    OpportunityDocument(
                        external_doc_id=doc.external_doc_id,
                        filename=doc.filename,
                        doc_type=doc.doc_type,
                        source_url=doc.source_url,
                        is_manual_upload=False,
                    )
                )

        if created or updated:
            self.db.flush()
            upsert_opportunity_fts(self.db, opp)
        return opp, created, updated

    def _execute_into_run(
        self,
        run: SyncRun,
        *,
        source: str,
        trigger: str,
        max_pages: int,
        enrich_limit: int,
        region: int | None,
    ) -> SyncRun:
        used_before = self.quota.total_requests_today()
        errors: list[str] = []
        rate_limited = False
        touched_ids: list[int] = []

        if source in ("all", "compra_agil"):
            run.stage = "compra_agil"
            run.progress_message = "Sincronizando Compra Ágil..."
            self.db.commit()
            try:
                stats = self._sync_compra_agil(
                    max_pages=max_pages,
                    enrich_limit=enrich_limit,
                    region=region,
                    is_manual=(trigger == "manual"),
                    run=run,
                    touched_ids=touched_ids,
                )
                run.records_fetched += stats["fetched"]
                run.records_created += stats["created"]
                run.records_updated += stats["updated"]
                run.details_enriched += stats["enriched"]
            except RateLimitError as exc:
                rate_limited = True
                errors.append(str(exc))
            except MercadoPublicoAPIError as exc:
                errors.append(f"Compra Ágil: {exc.message}")

        if source in ("all", "licitaciones"):
            run.stage = "licitaciones"
            run.progress_message = "Sincronizando Licitaciones activas..."
            self.db.commit()
            try:
                stats = self._sync_licitaciones(
                    enrich_limit=enrich_limit,
                    is_manual=(trigger == "manual"),
                    run=run,
                    touched_ids=touched_ids,
                )
                run.records_fetched += stats["fetched"]
                run.records_created += stats["created"]
                run.records_updated += stats["updated"]
                run.details_enriched += stats["enriched"]
            except RateLimitError as exc:
                rate_limited = True
                errors.append(str(exc))
            except MercadoPublicoAPIError as exc:
                errors.append(f"Licitaciones: {exc.message}")

        if touched_ids:
            unique_touched = list(dict.fromkeys(touched_ids))
            run.stage = "analyzing"
            run.progress_message = f"Analizando {len(unique_touched)} oportunidades..."
            self.db.commit()
            _run_post_sync_analysis(self.db, unique_touched)

        used_after = self.quota.total_requests_today()
        run.api_requests_used = max(0, used_after - used_before)
        run.finished_at = datetime.now(timezone.utc)

        if rate_limited:
            run.status = "rate_limited"
            run.stage = "rate_limited"
            run.error_message = " | ".join(errors)
            run.progress_message = "Sincronización limitada por cuota API."
            today_str = self.quota.today_local().isoformat()
            create_notification_if_new(
                self.db,
                event_type="api_rate_limited",
                dedup_key=f"rate_limit:{today_str}:{run.source}",
                severity="danger",
                title="Límite de solicitudes API alcanzado (HTTP 429)",
                message=run.error_message or "La API de Mercado Público limitó las solicitudes (429).",
                action_path="/configuracion",
                commit=False,
            )
        elif errors:
            run.status = "partial" if run.records_fetched > 0 else "error"
            run.stage = run.status
            run.error_message = " | ".join(errors)
            run.progress_message = f"Finalizada con observaciones ({run.records_fetched} leídas)."
        else:
            run.status = "success"
            run.stage = "completed"
            run.progress_message = (
                f"Completada: {run.records_created} nuevas, {run.records_updated} actualizadas."
            )

        self.db.commit()
        self.db.refresh(run)
        return run

    def run_sync(
        self,
        *,
        source: str = "all",
        trigger: str = "manual",
        max_pages: int = 3,
        enrich_limit: int = 10,
        region: int | None = None,
    ) -> SyncRun:
        if not _SYNC_RUN_LOCK.acquire(blocking=False):
            raise SyncAlreadyRunningError("Ya hay una sincronización en ejecución.")

        try:
            run = SyncRun(
                source=source,
                trigger=trigger,
                status="running",
                stage="starting",
                progress_message="Iniciando sincronización...",
            )
            self.db.add(run)
            self.db.commit()
            self.db.refresh(run)
            return self._execute_into_run(
                run,
                source=source,
                trigger=trigger,
                max_pages=max_pages,
                enrich_limit=enrich_limit,
                region=region,
            )
        finally:
            _SYNC_RUN_LOCK.release()

    def _sync_compra_agil(
        self,
        *,
        max_pages: int,
        enrich_limit: int,
        region: int | None,
        is_manual: bool,
        run: SyncRun | None = None,
        touched_ids: list[int] | None = None,
    ) -> dict[str, int]:
        now_utc = datetime.now(timezone.utc)
        checkpoint = self.db.get(SyncCheckpoint, "compra_agil")

        params: dict[str, Any] = {
            "tamano_pagina": 50,
            "ordenar_por": "FechaUltimaModificacion",
            "region": region,
            "is_manual": is_manual,
        }
        if checkpoint and checkpoint.cursor_iso:
            last_dt = datetime.fromisoformat(checkpoint.cursor_iso)
            overlap_dt = last_dt - timedelta(minutes=5)
            params["cambio_desde"] = overlap_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            params["cambio_hasta"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            since = now_utc - timedelta(days=3)
            params["publicado_desde"] = since.strftime("%Y-%m-%dT%H:%M:%SZ")
            params["publicado_hasta"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
            params["estado"] = "publicada"

        fetched = 0
        created = 0
        updated = 0
        enriched = 0
        pending_enrich_codes: list[str] = []

        page = 1
        all_pages_ok = True
        while page <= max(1, max_pages):
            data = self.v2.list_compra_agil(numero_pagina=page, **params)
            payload = data.get("payload") or {}
            items = payload.get("items") or []
            paginacion = payload.get("paginacion") or {}
            total_pages = int(paginacion.get("total_paginas") or 1)

            if run is not None:
                run.stage = "compra_agil"
                run.progress_message = f"Sincronizando Compra Ágil (página {page} de {min(total_pages, max_pages)})..."

            batch_count = 0
            for raw_item in items:
                norm = normalize_compra_agil_item(raw_item, is_detail=False)
                if not norm.external_code:
                    continue
                opp, was_created, was_updated = self.upsert_normalized_opportunity(norm)
                fetched += 1
                batch_count += 1
                if was_created:
                    created += 1
                    if touched_ids is not None:
                        touched_ids.append(opp.id)
                elif was_updated:
                    updated += 1
                    if touched_ids is not None:
                        touched_ids.append(opp.id)
                if not opp.detail_fetched and len(pending_enrich_codes) < enrich_limit:
                    pending_enrich_codes.append(opp.external_code)
                if batch_count >= _BATCH_COMMIT_SIZE:
                    self.db.commit()
                    batch_count = 0

            self.db.commit()
            if page >= total_pages or not items:
                break
            page += 1

        # Enriquecimiento selectivo controlado
        enrich_targets = pending_enrich_codes[:enrich_limit]
        for idx, code in enumerate(enrich_targets, start=1):
            try:
                if run is not None:
                    run.progress_message = f"Enriqueciendo detalles Compra Ágil ({idx}/{len(enrich_targets)})..."
                detail_data = self.v2.fetch_compra_agil_detail(code, is_manual=is_manual)
                detail_payload = detail_data.get("payload")
                if isinstance(detail_payload, dict):
                    norm_det = normalize_compra_agil_item(detail_payload, is_detail=True)
                    opp, was_created, was_updated = self.upsert_normalized_opportunity(norm_det)
                    if touched_ids is not None and (was_created or was_updated):
                        touched_ids.append(opp.id)
                    enriched += 1
                    self.db.commit()
            except RateLimitError:
                all_pages_ok = False
                raise
            except MercadoPublicoAPIError:
                # No bloquear toda la corrida si un detalle puntual falla
                continue

        # Solo avanzar el checkpoint si la corrida paginada terminó correctamente
        if all_pages_ok:
            if checkpoint is None:
                checkpoint = SyncCheckpoint(source="compra_agil")
                self.db.add(checkpoint)
            checkpoint.last_successful_at = now_utc
            checkpoint.cursor_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
            checkpoint.last_page_processed = page
            self.db.commit()

        return {
            "fetched": fetched,
            "created": created,
            "updated": updated,
            "enriched": enriched,
        }

    def _sync_licitaciones(
        self,
        *,
        enrich_limit: int,
        is_manual: bool,
        run: SyncRun | None = None,
        touched_ids: list[int] | None = None,
    ) -> dict[str, int]:
        now_utc = datetime.now(timezone.utc)
        data = self.v1.fetch_licitaciones_activas(is_manual=is_manual)
        listado = data.get("Listado") or []
        total_listado = len(listado)

        fetched = 0
        created = 0
        updated = 0
        enriched = 0
        pending_enrich_codes: list[str] = []

        for idx, raw_item in enumerate(listado, start=1):
            norm = normalize_licitacion_item(raw_item, is_detail=False)
            if not norm.external_code:
                continue
            opp, was_created, was_updated = self.upsert_normalized_opportunity(norm)
            fetched += 1
            if was_created:
                created += 1
                if touched_ids is not None:
                    touched_ids.append(opp.id)
            elif was_updated:
                updated += 1
                if touched_ids is not None:
                    touched_ids.append(opp.id)
            if not opp.detail_fetched and len(pending_enrich_codes) < enrich_limit:
                pending_enrich_codes.append(opp.external_code)

            if idx % _BATCH_COMMIT_SIZE == 0:
                if run is not None:
                    run.stage = "licitaciones"
                    run.progress_message = f"Procesando Licitaciones ({idx}/{total_listado})..."
                self.db.commit()

        self.db.commit()

        enrich_targets = pending_enrich_codes[:enrich_limit]
        for idx, code in enumerate(enrich_targets, start=1):
            try:
                if run is not None:
                    run.progress_message = f"Enriqueciendo detalles Licitaciones ({idx}/{len(enrich_targets)})..."
                det_data = self.v1.fetch_licitacion_detail(code, is_manual=is_manual)
                det_list = det_data.get("Listado") or []
                if det_list and isinstance(det_list[0], dict):
                    norm_det = normalize_licitacion_item(det_list[0], is_detail=True)
                    opp, was_created, was_updated = self.upsert_normalized_opportunity(norm_det)
                    if touched_ids is not None and (was_created or was_updated):
                        touched_ids.append(opp.id)
                    enriched += 1
                    self.db.commit()
            except RateLimitError:
                raise
            except MercadoPublicoAPIError:
                continue

        checkpoint = self.db.get(SyncCheckpoint, "licitaciones")
        if checkpoint is None:
            checkpoint = SyncCheckpoint(source="licitaciones")
            self.db.add(checkpoint)
        checkpoint.last_successful_at = now_utc
        checkpoint.cursor_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.db.commit()

        return {
            "fetched": fetched,
            "created": created,
            "updated": updated,
            "enriched": enriched,
        }

    def enrich_single_opportunity(self, opportunity: Opportunity) -> Opportunity:
        if opportunity.mechanism == "compra_agil":
            det_data = self.v2.fetch_compra_agil_detail(opportunity.external_code, is_manual=True)
            payload = det_data.get("payload")
            if not isinstance(payload, dict):
                raise MercadoPublicoAPIError("El detalle de Compra Ágil no retornó payload válido.")
            norm = normalize_compra_agil_item(payload, is_detail=True)
            opp, _, _ = self.upsert_normalized_opportunity(norm)
        else:
            det_data = self.v1.fetch_licitacion_detail(opportunity.external_code, is_manual=True)
            listado = det_data.get("Listado") or []
            if not listado or not isinstance(listado[0], dict):
                raise MercadoPublicoAPIError("La licitación no retornó detalle en API V1.")
            norm = normalize_licitacion_item(listado[0], is_detail=True)
            opp, _, _ = self.upsert_normalized_opportunity(norm)

        self.db.commit()
        self.db.refresh(opp)
        _run_post_sync_analysis(self.db, [opp.id])
        return opp


def _execute_sync_run(
    run_id: int,
    source: str,
    trigger: str,
    max_pages: int,
    enrich_limit: int,
    region: int | None,
) -> None:
    """Ejecuta una sincronización registrada en segundo plano y libera el lock al finalizar."""
    try:
        with get_session_factory()() as bg_db:
            run = bg_db.get(SyncRun, run_id)
            if run is None:
                return
            service = SyncService(bg_db)
            service._execute_into_run(
                run,
                source=source,
                trigger=trigger,
                max_pages=max_pages,
                enrich_limit=enrich_limit,
                region=region,
            )
    except Exception as exc:
        logger.exception("Error inesperado en sincronización en segundo plano run_id=%s", run_id)
        try:
            with get_session_factory()() as err_db:
                run = err_db.get(SyncRun, run_id)
                if run is not None and run.status == "running":
                    run.status = "error"
                    run.stage = "error"
                    run.error_message = str(exc)
                    run.progress_message = f"Error inesperado: {str(exc)[:180]}"
                    run.finished_at = datetime.now(timezone.utc)
                    err_db.commit()
        except Exception:
            logger.exception("No se pudo marcar SyncRun %s como error.", run_id)
    finally:
        if _SYNC_RUN_LOCK.locked():
            try:
                _SYNC_RUN_LOCK.release()
            except RuntimeError:
                pass


def start_sync_background(
    source: str = "all",
    trigger: str = "manual",
    max_pages: int = 3,
    enrich_limit: int = 10,
    region: int | None = None,
    *,
    db: Session | None = None,
) -> SyncRun:
    """Registra un SyncRun en estado running y lanza su ejecución en un hilo daemon."""
    if not _SYNC_RUN_LOCK.acquire(blocking=False):
        raise SyncAlreadyRunningError("Ya hay una sincronización en ejecución.")

    thread_started = False
    try:
        if db is not None:
            session = db
            own_session = False
        else:
            session = get_session_factory()()
            own_session = True

        try:
            existing_running = session.scalar(
                select(SyncRun).where(SyncRun.status == "running").limit(1)
            )
            if existing_running is not None:
                raise SyncAlreadyRunningError("Ya hay una sincronización en ejecución.")

            run = SyncRun(
                source=source,
                trigger=trigger,
                status="running",
                stage="starting",
                progress_message="Iniciando sincronización...",
            )
            session.add(run)
            session.commit()
            session.refresh(run)
            run_id = run.id
        finally:
            if own_session:
                session.close()

        thread = threading.Thread(
            target=_execute_sync_run,
            args=(run_id, source, trigger, max_pages, enrich_limit, region),
            daemon=True,
            name=f"sync-run-{run_id}",
        )
        thread.start()
        thread_started = True
        return run
    finally:
        if not thread_started:
            try:
                _SYNC_RUN_LOCK.release()
            except RuntimeError:
                pass


def _iso_utc(dt: datetime | None) -> str:
    if dt is None:
        return "none"
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return aware.isoformat()


def _dt_changed(a: datetime | None, b: datetime | None) -> bool:
    if a is None and b is None:
        return False
    if a is None or b is None:
        return True
    a_utc = a.replace(tzinfo=timezone.utc) if a.tzinfo is None else a.astimezone(timezone.utc)
    b_utc = b.replace(tzinfo=timezone.utc) if b.tzinfo is None else b.astimezone(timezone.utc)
    return abs((a_utc - b_utc).total_seconds()) > 60
