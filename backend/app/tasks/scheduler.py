from __future__ import annotations

import json
import logging
import threading
from typing import Any

from apscheduler.schedulers.base import STATE_PAUSED, STATE_RUNNING
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.models.profile import AppSetting
from app.services.mercado_publico.errors import QuotaExhaustedError, RateLimitError
from app.services.notifications.service import scan_and_emit_notifications
from app.services.synchronization.sync_service import SyncAlreadyRunningError, start_sync_background

logger = logging.getLogger(__name__)

_DEFAULT_COMPRA_AGIL_MINUTES = 15
_DEFAULT_LICITACIONES_MINUTES = 30
_DEFAULT_SCAN_NOTIFICATIONS_MINUTES = 15


def _read_interval_setting(key: str, default: int) -> int:
    try:
        with get_session_factory()() as db:
            row = db.get(AppSetting, key)
            if row is None:
                return default
            val = int(json.loads(row.value_json))
            return max(1, val)
    except Exception:
        return default


class LocalSchedulerManager:
    """Gestor local de tareas programadas (sync incremental y escaneo de notificaciones)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._scheduler: BackgroundScheduler | None = None
        self._paused: bool = False
        self._intervals: dict[str, int] = {
            "sync_compra_agil": _DEFAULT_COMPRA_AGIL_MINUTES,
            "sync_licitaciones": _DEFAULT_LICITACIONES_MINUTES,
            "scan_notifications": _DEFAULT_SCAN_NOTIFICATIONS_MINUTES,
        }
        self._job_names: dict[str, str] = {
            "sync_compra_agil": "Sincronización Compra Ágil",
            "sync_licitaciones": "Sincronización Licitaciones",
            "scan_notifications": "Escaneo de notificaciones",
        }

    def _build_scheduler(self) -> BackgroundScheduler:
        settings = get_settings()
        return BackgroundScheduler(
            timezone=settings.app_timezone,
            job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 120},
        )

    def _job_sync_compra_agil(self) -> None:
        if not get_settings().sync_enabled:
            return
        try:
            start_sync_background(
                source="compra_agil",
                trigger="scheduled",
                max_pages=2,
                enrich_limit=5,
            )
        except (SyncAlreadyRunningError, RateLimitError, QuotaExhaustedError) as exc:
            logger.info("Job sync_compra_agil omitido: %s", exc)
        except Exception:
            logger.exception("Error inesperado en job sync_compra_agil")

    def _job_sync_licitaciones(self) -> None:
        if not get_settings().sync_enabled:
            return
        try:
            start_sync_background(
                source="licitaciones",
                trigger="scheduled",
                max_pages=1,
                enrich_limit=5,
            )
        except (SyncAlreadyRunningError, RateLimitError, QuotaExhaustedError) as exc:
            logger.info("Job sync_licitaciones omitido: %s", exc)
        except Exception:
            logger.exception("Error inesperado en job sync_licitaciones")

    def _job_scan_notifications(self) -> None:
        try:
            with get_session_factory()() as db:
                scan_and_emit_notifications(db)
        except Exception:
            logger.exception("Error inesperado en job scan_notifications")

    def _register_jobs(self, scheduler: BackgroundScheduler) -> None:
        scheduler.add_job(
            self._job_sync_compra_agil,
            trigger=IntervalTrigger(minutes=self._intervals["sync_compra_agil"]),
            id="sync_compra_agil",
            name=self._job_names["sync_compra_agil"],
            replace_existing=True,
        )
        scheduler.add_job(
            self._job_sync_licitaciones,
            trigger=IntervalTrigger(minutes=self._intervals["sync_licitaciones"]),
            id="sync_licitaciones",
            name=self._job_names["sync_licitaciones"],
            replace_existing=True,
        )
        scheduler.add_job(
            self._job_scan_notifications,
            trigger=IntervalTrigger(minutes=self._intervals["scan_notifications"]),
            id="scan_notifications",
            name=self._job_names["scan_notifications"],
            replace_existing=True,
        )

    def start(self) -> None:
        with self._lock:
            self._intervals["sync_compra_agil"] = _read_interval_setting(
                "sync_compra_agil_minutes", _DEFAULT_COMPRA_AGIL_MINUTES
            )
            self._intervals["sync_licitaciones"] = _read_interval_setting(
                "sync_licitaciones_minutes", _DEFAULT_LICITACIONES_MINUTES
            )
            self._intervals["scan_notifications"] = _DEFAULT_SCAN_NOTIFICATIONS_MINUTES

            if self._scheduler is None:
                self._scheduler = self._build_scheduler()

            self._register_jobs(self._scheduler)
            if not self._scheduler.running:
                self._scheduler.start(paused=self._paused)

    def shutdown(self, wait: bool = False) -> None:
        with self._lock:
            if self._scheduler is not None:
                if self._scheduler.running:
                    self._scheduler.shutdown(wait=wait)
                self._scheduler = None
            self._paused = False

    def pause(self) -> None:
        with self._lock:
            self._paused = True
            if self._scheduler is not None and self._scheduler.running:
                self._scheduler.pause()

    def resume(self) -> None:
        with self._lock:
            self._paused = False
            if self._scheduler is not None and self._scheduler.running:
                self._scheduler.resume()

    def reschedule(
        self,
        *,
        sync_compra_agil_minutes: int | None = None,
        sync_licitaciones_minutes: int | None = None,
        scan_notifications_minutes: int | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if sync_compra_agil_minutes is not None:
                self._intervals["sync_compra_agil"] = max(1, int(sync_compra_agil_minutes))
            else:
                self._intervals["sync_compra_agil"] = _read_interval_setting(
                    "sync_compra_agil_minutes", self._intervals["sync_compra_agil"]
                )

            if sync_licitaciones_minutes is not None:
                self._intervals["sync_licitaciones"] = max(1, int(sync_licitaciones_minutes))
            else:
                self._intervals["sync_licitaciones"] = _read_interval_setting(
                    "sync_licitaciones_minutes", self._intervals["sync_licitaciones"]
                )

            if scan_notifications_minutes is not None:
                self._intervals["scan_notifications"] = max(1, int(scan_notifications_minutes))

            if self._scheduler is not None and self._scheduler.running:
                self._scheduler.reschedule_job(
                    "sync_compra_agil",
                    trigger=IntervalTrigger(minutes=self._intervals["sync_compra_agil"]),
                )
                self._scheduler.reschedule_job(
                    "sync_licitaciones",
                    trigger=IntervalTrigger(minutes=self._intervals["sync_licitaciones"]),
                )
                self._scheduler.reschedule_job(
                    "scan_notifications",
                    trigger=IntervalTrigger(minutes=self._intervals["scan_notifications"]),
                )
            return self.get_status()

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            settings = get_settings()
            scheduler = self._scheduler
            running = bool(scheduler is not None and scheduler.running)
            paused = self._paused
            if scheduler is not None and scheduler.running:
                paused = scheduler.state == STATE_PAUSED or self._paused
                if scheduler.state == STATE_RUNNING:
                    paused = False

            jobs_out: list[dict[str, Any]] = []
            if scheduler is not None:
                for job in scheduler.get_jobs():
                    interval_min = self._intervals.get(job.id, 15)
                    trigger_interval = getattr(job.trigger, "interval", None)
                    if trigger_interval is not None:
                        interval_min = max(1, int(trigger_interval.total_seconds() // 60))
                    jobs_out.append(
                        {
                            "id": job.id,
                            "name": job.name or self._job_names.get(job.id, job.id),
                            "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                            "interval_minutes": interval_min,
                        }
                    )
            else:
                for job_id, name in self._job_names.items():
                    jobs_out.append(
                        {
                            "id": job_id,
                            "name": name,
                            "next_run_time": None,
                            "interval_minutes": self._intervals.get(job_id, 15),
                        }
                    )

            return {
                "running": running,
                "paused": paused,
                "timezone": settings.app_timezone,
                "jobs": jobs_out,
            }


_SCHEDULER_LOCK = threading.Lock()
_SCHEDULER_INSTANCE: LocalSchedulerManager | None = None


def get_scheduler() -> LocalSchedulerManager:
    global _SCHEDULER_INSTANCE
    if _SCHEDULER_INSTANCE is None:
        with _SCHEDULER_LOCK:
            if _SCHEDULER_INSTANCE is None:
                _SCHEDULER_INSTANCE = LocalSchedulerManager()
    return _SCHEDULER_INSTANCE
