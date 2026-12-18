from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.profile import AppSetting
from app.models.sync import ApiUsage
from app.services.mercado_publico.errors import QuotaExhaustedError, RateLimitError


class QuotaManager:
    """Control centralizado y persistente de cuota diaria y suspensiones 429."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.tz = ZoneInfo(self.settings.app_timezone)

    def today_local(self) -> date:
        return datetime.now(self.tz).date()

    def _get_int_setting(self, key: str, default: int) -> int:
        row = self.db.get(AppSetting, key)
        if row is None:
            return default
        try:
            return int(json.loads(row.value_json))
        except (ValueError, TypeError):
            return default

    @property
    def daily_budget(self) -> int:
        return self._get_int_setting("daily_request_budget", self.settings.daily_request_budget)

    @property
    def manual_reserve(self) -> int:
        return self._get_int_setting("manual_request_reserve", self.settings.manual_request_reserve)

    def _get_or_create_usage(self, api_name: str, usage_date: date | None = None) -> ApiUsage:
        target_date = usage_date or self.today_local()
        row = self.db.scalar(
            select(ApiUsage).where(
                ApiUsage.usage_date == target_date,
                ApiUsage.api_name == api_name,
            )
        )
        if row is None:
            row = ApiUsage(
                usage_date=target_date,
                api_name=api_name,
                requests_count=0,
                retries_count=0,
                errors_count=0,
                is_suspended=False,
            )
            self.db.add(row)
            self.db.flush()
        return row

    def total_requests_today(self) -> int:
        today = self.today_local()
        rows = self.db.scalars(select(ApiUsage).where(ApiUsage.usage_date == today)).all()
        return sum(r.requests_count for r in rows)

    def check_can_request(self, api_name: str, *, is_manual: bool = False) -> None:
        now = datetime.now(timezone.utc)
        usage = self._get_or_create_usage(api_name)
        if usage.is_suspended:
            until = usage.rate_limited_until
            if until is not None:
                until_aware = until if until.tzinfo else until.replace(tzinfo=timezone.utc)
                if now < until_aware:
                    raise RateLimitError(
                        f"Consultas suspendidas para {api_name} por límite 429 hasta {until_aware.astimezone(self.tz).strftime('%d-%m-%Y %H:%M')}."
                    )
                usage.is_suspended = False
                usage.rate_limited_until = None
                self.db.commit()
            else:
                raise RateLimitError(f"Consultas suspendidas para {api_name} por límite 429.")

        used = self.total_requests_today()
        limit = self.daily_budget if is_manual else max(0, self.daily_budget - self.manual_reserve)
        if used >= limit:
            scope = "presupuesto diario total" if is_manual else "límite automático (conservando reserva manual)"
            raise QuotaExhaustedError(
                f"Se alcanzó el {scope}: {used}/{self.daily_budget} solicitudes hoy."
            )

    def record_request(self, api_name: str, *, is_retry: bool = False, is_error: bool = False) -> None:
        usage = self._get_or_create_usage(api_name)
        usage.requests_count += 1
        if is_retry:
            usage.retries_count += 1
        if is_error:
            usage.errors_count += 1
        self.db.commit()

    def mark_rate_limited(self, api_name: str, retry_after_seconds: int | None = None) -> datetime:
        usage = self._get_or_create_usage(api_name)
        now_local = datetime.now(self.tz)
        if retry_after_seconds and retry_after_seconds > 0:
            until_utc = datetime.now(timezone.utc) + timedelta(seconds=retry_after_seconds)
        else:
            next_day_local = (now_local + timedelta(days=1)).replace(hour=0, minute=1, second=0, microsecond=0)
            until_utc = next_day_local.astimezone(timezone.utc)
        usage.is_suspended = True
        usage.rate_limited_until = until_utc
        usage.errors_count += 1
        self.db.commit()
        return until_utc

    def get_summary(self) -> dict[str, object]:
        today = self.today_local()
        rows = self.db.scalars(select(ApiUsage).where(ApiUsage.usage_date == today)).all()
        used = sum(r.requests_count for r in rows)
        retries = sum(r.retries_count for r in rows)
        errors = sum(r.errors_count for r in rows)
        budget = self.daily_budget
        reserve = self.manual_reserve
        suspended_apis = [
            {
                "api_name": r.api_name,
                "rate_limited_until": r.rate_limited_until.isoformat() if r.rate_limited_until else None,
            }
            for r in rows
            if r.is_suspended
        ]
        return {
            "usage_date": today.isoformat(),
            "daily_budget": budget,
            "manual_reserve": reserve,
            "requests_used": used,
            "requests_remaining": max(0, budget - used),
            "retries_count": retries,
            "errors_count": errors,
            "is_any_suspended": len(suspended_apis) > 0,
            "suspended_apis": suspended_apis,
            "by_api": [
                {
                    "api_name": r.api_name,
                    "requests_count": r.requests_count,
                    "retries_count": r.retries_count,
                    "errors_count": r.errors_count,
                    "is_suspended": r.is_suspended,
                    "rate_limited_until": r.rate_limited_until.isoformat() if r.rate_limited_until else None,
                }
                for r in rows
            ],
        }
