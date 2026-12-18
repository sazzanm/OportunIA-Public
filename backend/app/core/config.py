from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# c:\...\OportunIA\backend\app\core\config.py -> raíz del proyecto
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE_PATH = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Configuración centralizada de OportunIA leída desde .env y variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    mercado_publico_ticket: SecretStr | None = Field(default=None)
    database_url: str = Field(default="sqlite:///./data/oportunia.db")
    app_timezone: str = Field(default="America/Santiago")
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="")
    ai_enabled: bool = Field(default=False)
    sync_enabled: bool = Field(default=True)
    daily_request_budget: int = Field(default=8000, ge=100, le=50000)
    manual_request_reserve: int = Field(default=500, ge=0, le=10000)
    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000)

    mp_v1_base_url: str = Field(
        default="https://api.mercadopublico.cl/servicios/v1/publico"
    )
    mp_v2_base_url: str = Field(default="https://api2.mercadopublico.cl")

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)

    def get_ticket_value(self) -> str | None:
        if self.mercado_publico_ticket is None:
            return None
        raw = self.mercado_publico_ticket.get_secret_value().strip()
        return raw if raw else None

    def get_ticket_status(self) -> dict[str, object]:
        """Devuelve estado seguro del ticket sin exponer su valor."""
        raw = self.get_ticket_value()
        if not raw:
            return {"configured": False, "masked_hint": None}
        hint = f"***{raw[-4:]}" if len(raw) >= 4 else "***"
        return {"configured": True, "masked_hint": hint}

    def resolved_database_url(self) -> str:
        """Resuelve rutas SQLite relativas respecto a la raíz del proyecto."""
        if self.database_url.startswith("sqlite:///./"):
            rel_path = self.database_url.removeprefix("sqlite:///./")
            abs_path = (PROJECT_ROOT / rel_path).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_path.as_posix()}"
        return self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
