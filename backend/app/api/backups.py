from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.schemas.hito4_proposals_backups import BackupDeleteOut, BackupOut, BackupRestoreOut
from app.services.backups.service import (
    create_backup,
    delete_backup,
    get_backup_file_path,
    list_backups,
    restore_backup,
)

router = APIRouter(prefix="/backups", tags=["backups"])


@router.get("", response_model=list[BackupOut])
def list_backups_endpoint() -> list[BackupOut]:
    return [BackupOut(**item) for item in list_backups()]


@router.post("", response_model=BackupOut)
def create_backup_endpoint() -> BackupOut:
    try:
        meta = create_backup()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return BackupOut(**meta)


@router.get("/{filename}/download")
def download_backup_endpoint(filename: str) -> FileResponse:
    try:
        file_path = get_backup_file_path(filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return FileResponse(
        path=str(file_path),
        media_type="application/octet-stream",
        filename=file_path.name,
    )


@router.post("/{filename}/restore", response_model=BackupRestoreOut)
def restore_backup_endpoint(filename: str) -> BackupRestoreOut:
    try:
        result = restore_backup(filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return BackupRestoreOut(**result)


@router.delete("/{filename}", response_model=BackupDeleteOut)
def delete_backup_endpoint(filename: str) -> BackupDeleteOut:
    try:
        result = delete_backup(filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return BackupDeleteOut(**result)
