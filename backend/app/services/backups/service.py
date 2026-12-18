from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from app.core.config import PROJECT_ROOT, get_settings
from app.database.session import get_engine

_SAFE_BACKUP_FILENAME_RE = re.compile(r"^[A-Za-z0-9_.-]+\.db$")
_SQLITE_HEADER = b"SQLite format 3\x00"


def resolve_backups_dir(backups_dir: Path | None = None) -> Path:
    if backups_dir is not None:
        resolved = Path(backups_dir).resolve()
    else:
        env_dir = os.environ.get("OPORTUNIA_BACKUPS_DIR", "").strip()
        resolved = Path(env_dir).resolve() if env_dir else (PROJECT_ROOT / "backups").resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def resolve_sqlite_db_path(database_url: str | None = None) -> Path:
    url = database_url or get_settings().resolved_database_url()
    if not url.startswith("sqlite"):
        raise ValueError("El servicio de respaldos solo soporta bases de datos SQLite.")
    if url == "sqlite:///:memory:":
        raise ValueError("No es posible respaldar una base SQLite en memoria.")

    parsed = urlparse(url)
    raw_path = unquote(parsed.path or "")
    if url.startswith("sqlite:///./"):
        rel = url.removeprefix("sqlite:///./")
        return (PROJECT_ROOT / rel).resolve()
    if os.name == "nt" and raw_path.startswith("/") and len(raw_path) >= 3 and raw_path[2] == ":":
        raw_path = raw_path[1:]
    if not raw_path:
        raise ValueError(f"URL SQLite inválida: {url}")
    return Path(raw_path).resolve()


def validate_backup_filename(filename: str, backups_dir: Path | None = None) -> str:
    if not filename or "\x00" in filename:
        raise ValueError("Nombre de archivo de respaldo inválido.")
    if "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("Nombre de archivo de respaldo inválido: ruta no permitida.")
    if not _SAFE_BACKUP_FILENAME_RE.fullmatch(filename):
        raise ValueError(
            "Nombre de archivo de respaldo inválido. Debe cumplir ^[A-Za-z0-9_.-]+\\.db$."
        )
    if backups_dir is not None:
        base_dir = Path(backups_dir).resolve()
        candidate = (base_dir / filename).resolve()
        if candidate.parent != base_dir:
            raise ValueError("Ruta de respaldo fuera del directorio permitido.")
    return filename


def _compute_sha256_short(file_path: Path, length: int = 12) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(65536):
            digest.update(chunk)
    return digest.hexdigest()[:length]


def _verify_sqlite_file(file_path: Path) -> str:
    if not file_path.is_file():
        raise FileNotFoundError(f"Archivo de respaldo no encontrado: {file_path.name}")
    with file_path.open("rb") as fh:
        header = fh.read(len(_SQLITE_HEADER))
    if header != _SQLITE_HEADER:
        raise ValueError("El archivo no posee una cabecera válida 'SQLite format 3'.")

    conn = sqlite3.connect(f"file:{file_path.as_posix()}?mode=ro", uri=True, timeout=15.0)
    try:
        rows = conn.execute("PRAGMA integrity_check;").fetchall()
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Base SQLite corrupta o ilegible: {exc}") from exc
    finally:
        conn.close()

    if len(rows) != 1 or str(rows[0][0]).lower() != "ok":
        detail = "; ".join(str(r[0]) for r in rows) if rows else "sin respuesta"
        raise ValueError(f"Falló PRAGMA integrity_check: {detail}")
    return "ok"


def _build_unique_backup_path(dest_dir: Path, prefix: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    candidate = dest_dir / f"{prefix}_{stamp}.db"
    counter = 1
    while candidate.exists():
        candidate = dest_dir / f"{prefix}_{stamp}_{counter}.db"
        counter += 1
    return candidate


def _backup_metadata(file_path: Path) -> dict[str, Any]:
    stat = file_path.stat()
    return {
        "filename": file_path.name,
        "size_bytes": stat.st_size,
        "sha256_short": _compute_sha256_short(file_path),
        "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
    }


def create_backup(
    db_path: Path | None = None,
    backups_dir: Path | None = None,
    *,
    prefix: str = "oportunia_backup",
) -> dict[str, Any]:
    """Crea un respaldo SQLite atómico y compatible con modo WAL usando sqlite3.Connection.backup()."""
    source_path = Path(db_path).resolve() if db_path is not None else resolve_sqlite_db_path()
    if not source_path.is_file():
        raise FileNotFoundError(f"Base de datos origen no encontrada: {source_path}")

    dest_dir = resolve_backups_dir(backups_dir)
    dest_path = _build_unique_backup_path(dest_dir, prefix)
    tmp_path = dest_dir / f".tmp_{dest_path.name}"

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = sqlite3.connect(str(source_path), timeout=30.0)
        dst_conn = sqlite3.connect(str(tmp_path), timeout=30.0)
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    os.replace(tmp_path, dest_path)
    return _backup_metadata(dest_path)


def list_backups(backups_dir: Path | None = None) -> list[dict[str, Any]]:
    """Lista archivos .db en el directorio de respaldos ordenados del más reciente al más antiguo."""
    dest_dir = resolve_backups_dir(backups_dir)
    candidates: list[Path] = []
    for entry in dest_dir.iterdir():
        if entry.is_file() and _SAFE_BACKUP_FILENAME_RE.fullmatch(entry.name) and not entry.name.startswith("."):
            candidates.append(entry)

    candidates.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return [_backup_metadata(p) for p in candidates]


def get_backup_file_path(filename: str, backups_dir: Path | None = None) -> Path:
    dest_dir = resolve_backups_dir(backups_dir)
    safe_name = validate_backup_filename(filename, dest_dir)
    file_path = (dest_dir / safe_name).resolve()
    if not file_path.is_file():
        raise FileNotFoundError(f"Respaldo '{safe_name}' no encontrado.")
    return file_path


def restore_backup(
    filename: str,
    target_db_path: Path | None = None,
    backups_dir: Path | None = None,
) -> dict[str, Any]:
    """Restaura un respaldo SQLite validando cabecera, integridad y generando respaldo preventivo."""
    dest_dir = resolve_backups_dir(backups_dir)
    backup_path = get_backup_file_path(filename, dest_dir)
    _verify_sqlite_file(backup_path)

    target_path = Path(target_db_path).resolve() if target_db_path is not None else resolve_sqlite_db_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    pre_restore_name: str | None = None
    if target_path.is_file():
        pre_meta = create_backup(target_path, dest_dir, prefix="pre_restore")
        pre_restore_name = str(pre_meta["filename"])

    # Libera conexiones SQLAlchemy abiertas antes de sobreescribir la base activa
    try:
        active_path = resolve_sqlite_db_path()
        if target_path == active_path:
            get_engine().dispose()
    except Exception:
        get_engine().dispose()

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = sqlite3.connect(str(backup_path), timeout=30.0)
        dst_conn = sqlite3.connect(str(target_path), timeout=30.0)
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    integrity = _verify_sqlite_file(target_path)
    meta = _backup_metadata(backup_path)
    return {
        "status": "restored",
        "restored_filename": backup_path.name,
        "pre_restore_backup": pre_restore_name,
        "integrity_check": integrity,
        "size_bytes": meta["size_bytes"],
        "sha256_short": meta["sha256_short"],
        "restored_at": datetime.now(timezone.utc),
    }


def delete_backup(filename: str, backups_dir: Path | None = None) -> dict[str, Any]:
    file_path = get_backup_file_path(filename, backups_dir)
    file_path.unlink()
    return {"status": "deleted", "filename": file_path.name}
