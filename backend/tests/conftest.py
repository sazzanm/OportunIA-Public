from __future__ import annotations

import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import reload_settings
from app.database.seed import seed_initial_data
from app.database.session import get_session_factory, reset_db_engine
from app.main import create_app

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
BACKEND_DIR = Path(__file__).resolve().parents[1]


def load_fixture(filename: str) -> dict:
    return json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Crea una base SQLite temporal con migraciones Alembic aplicadas y datos semilla."""
    db_file = tmp_path / "test_oportunia.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MERCADO_PUBLICO_TICKET", "SECRET-TEST-TICKET-9988")
    reload_settings()
    reset_db_engine()

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(alembic_cfg, "head")

    with get_session_factory()() as db:
        seed_initial_data(db)

    yield db_url

    reset_db_engine()
    reload_settings()


@pytest.fixture()
def api_client(isolated_db):
    app = create_app()
    with TestClient(app) as client:
        yield client
