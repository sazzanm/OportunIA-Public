from __future__ import annotations

from fastapi import APIRouter

from app.schemas.hito3_tracking import SchedulerStatusOut
from app.tasks.scheduler import get_scheduler

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


@router.get("/status", response_model=SchedulerStatusOut)
def scheduler_status() -> SchedulerStatusOut:
    return SchedulerStatusOut(**get_scheduler().get_status())


@router.post("/pause", response_model=SchedulerStatusOut)
def pause_scheduler() -> SchedulerStatusOut:
    scheduler = get_scheduler()
    scheduler.pause()
    return SchedulerStatusOut(**scheduler.get_status())


@router.post("/resume", response_model=SchedulerStatusOut)
def resume_scheduler() -> SchedulerStatusOut:
    scheduler = get_scheduler()
    scheduler.resume()
    return SchedulerStatusOut(**scheduler.get_status())
