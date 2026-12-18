from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.opportunity import Opportunity
from app.models.tracking import SUBMISSION_STAGES, Submission, SubmissionHistory, TaskItem
from app.schemas.hito3_tracking import (
    SubmissionCreate,
    SubmissionHistoryOut,
    SubmissionOpportunityMeta,
    SubmissionOut,
    SubmissionStageChange,
    SubmissionUpdate,
    TaskCreate,
    TaskOut,
    TaskUpdate,
    parse_checklist_json,
)

router = APIRouter(tags=["submissions"])


def _serialize_submission(sub: Submission, opp: Opportunity | None) -> SubmissionOut:
    opp_meta = SubmissionOpportunityMeta.model_validate(opp) if opp is not None else None
    history_out = [SubmissionHistoryOut.model_validate(h) for h in sub.history]
    return SubmissionOut(
        id=sub.id,
        opportunity_id=sub.opportunity_id,
        title=sub.title,
        stage=sub.stage,
        deadline_at=sub.deadline_at,
        published_budget_clp=sub.published_budget_clp,
        offered_amount_clp=sub.offered_amount_clp,
        estimated_cost_clp=sub.estimated_cost_clp,
        actual_cost_clp=sub.actual_cost_clp,
        estimated_hours=sub.estimated_hours,
        actual_hours=sub.actual_hours,
        income_received_clp=sub.income_received_clp,
        payment_status=sub.payment_status,
        expected_payment_at=sub.expected_payment_at,
        loss_reason=sub.loss_reason,
        notes=sub.notes,
        checklist=parse_checklist_json(sub.checklist_json),
        created_at=sub.created_at,
        updated_at=sub.updated_at,
        history=history_out,
        opportunity=opp_meta,
    )


def _load_opportunity_map(db: Session, opp_ids: set[int]) -> dict[int, Opportunity]:
    if not opp_ids:
        return {}
    rows = db.scalars(select(Opportunity).where(Opportunity.id.in_(opp_ids))).all()
    return {row.id: row for row in rows}


@router.get("/submissions", response_model=list[SubmissionOut])
def list_submissions(
    stage: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SubmissionOut]:
    if stage is not None and stage not in SUBMISSION_STAGES:
        raise HTTPException(
            status_code=400,
            detail=f"Etapa inválida '{stage}'. Etapas válidas: {', '.join(SUBMISSION_STAGES)}",
        )

    stmt = select(Submission).order_by(desc(Submission.updated_at), desc(Submission.id))
    if stage is not None:
        stmt = stmt.where(Submission.stage == stage)

    subs = db.scalars(stmt).all()
    opp_ids = {s.opportunity_id for s in subs if s.opportunity_id is not None}
    opp_map = _load_opportunity_map(db, opp_ids)
    return [_serialize_submission(s, opp_map.get(s.opportunity_id) if s.opportunity_id else None) for s in subs]


@router.post("/submissions", response_model=SubmissionOut)
def create_submission(
    payload: SubmissionCreate,
    db: Session = Depends(get_db),
) -> SubmissionOut:
    opp: Opportunity | None = None
    if payload.opportunity_id is not None:
        opp = db.get(Opportunity, payload.opportunity_id)
        if opp is None:
            raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
        existing = db.scalar(
            select(Submission).where(Submission.opportunity_id == payload.opportunity_id)
        )
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail="Ya existe una postulación asociada a esta oportunidad.",
            )

    clean_title = (payload.title or "").strip()
    if not clean_title:
        if opp is not None:
            clean_title = opp.title
        else:
            raise HTTPException(
                status_code=400,
                detail="Debe indicar un título o vincular una oportunidad existente.",
            )

    deadline_at = payload.deadline_at if payload.deadline_at is not None else (opp.closing_at if opp else None)
    published_budget = (
        payload.published_budget_clp
        if payload.published_budget_clp is not None
        else (opp.budget_amount_clp if opp else None)
    )

    sub = Submission(
        opportunity_id=payload.opportunity_id,
        title=clean_title[:500],
        stage=payload.stage,
        deadline_at=deadline_at,
        published_budget_clp=published_budget,
        offered_amount_clp=payload.offered_amount_clp,
        estimated_cost_clp=payload.estimated_cost_clp,
        actual_cost_clp=payload.actual_cost_clp,
        estimated_hours=payload.estimated_hours,
        actual_hours=payload.actual_hours,
        income_received_clp=payload.income_received_clp,
        payment_status=payload.payment_status,
        expected_payment_at=payload.expected_payment_at,
        loss_reason=payload.loss_reason,
        notes=payload.notes,
        checklist_json=json.dumps(payload.checklist, ensure_ascii=False),
    )
    db.add(sub)
    db.flush()

    db.add(
        SubmissionHistory(
            submission_id=sub.id,
            from_stage=None,
            to_stage=sub.stage,
            comment=payload.comment or "Postulación creada",
        )
    )
    db.commit()
    db.refresh(sub)
    return _serialize_submission(sub, opp)


@router.get("/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission(submission_id: int, db: Session = Depends(get_db)) -> SubmissionOut:
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Postulación no encontrada.")
    opp = db.get(Opportunity, sub.opportunity_id) if sub.opportunity_id else None
    return _serialize_submission(sub, opp)


@router.put("/submissions/{submission_id}", response_model=SubmissionOut)
def update_submission(
    submission_id: int,
    payload: SubmissionUpdate,
    db: Session = Depends(get_db),
) -> SubmissionOut:
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Postulación no encontrada.")

    fields = payload.model_fields_set
    old_stage = sub.stage

    if "title" in fields and payload.title is not None:
        sub.title = payload.title.strip()[:500]
    if "deadline_at" in fields:
        sub.deadline_at = payload.deadline_at
    if "published_budget_clp" in fields:
        sub.published_budget_clp = payload.published_budget_clp
    if "offered_amount_clp" in fields:
        sub.offered_amount_clp = payload.offered_amount_clp
    if "estimated_cost_clp" in fields:
        sub.estimated_cost_clp = payload.estimated_cost_clp
    if "actual_cost_clp" in fields:
        sub.actual_cost_clp = payload.actual_cost_clp
    if "estimated_hours" in fields:
        sub.estimated_hours = payload.estimated_hours
    if "actual_hours" in fields:
        sub.actual_hours = payload.actual_hours
    if "income_received_clp" in fields:
        sub.income_received_clp = payload.income_received_clp
    if "payment_status" in fields and payload.payment_status is not None:
        sub.payment_status = payload.payment_status
    if "expected_payment_at" in fields:
        sub.expected_payment_at = payload.expected_payment_at
    if "loss_reason" in fields:
        sub.loss_reason = payload.loss_reason
    if "notes" in fields:
        sub.notes = payload.notes
    if "checklist" in fields and payload.checklist is not None:
        sub.checklist_json = json.dumps(payload.checklist, ensure_ascii=False)
    if "stage" in fields and payload.stage is not None and payload.stage != old_stage:
        sub.stage = payload.stage
        db.add(
            SubmissionHistory(
                submission_id=sub.id,
                from_stage=old_stage,
                to_stage=payload.stage,
                comment=payload.comment,
            )
        )

    db.commit()
    db.refresh(sub)
    opp = db.get(Opportunity, sub.opportunity_id) if sub.opportunity_id else None
    return _serialize_submission(sub, opp)


@router.delete("/submissions/{submission_id}")
def delete_submission(submission_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Postulación no encontrada.")
    db.delete(sub)
    db.commit()
    return {"deleted": True, "id": submission_id}


@router.post("/submissions/{submission_id}/stage", response_model=SubmissionOut)
def change_submission_stage(
    submission_id: int,
    payload: SubmissionStageChange,
    db: Session = Depends(get_db),
) -> SubmissionOut:
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Postulación no encontrada.")

    old_stage = sub.stage
    sub.stage = payload.stage
    if payload.loss_reason is not None:
        sub.loss_reason = payload.loss_reason

    db.add(
        SubmissionHistory(
            submission_id=sub.id,
            from_stage=old_stage,
            to_stage=payload.stage,
            comment=payload.comment,
        )
    )
    db.commit()
    db.refresh(sub)
    opp = db.get(Opportunity, sub.opportunity_id) if sub.opportunity_id else None
    return _serialize_submission(sub, opp)


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    submission_id: int | None = Query(default=None),
    opportunity_id: int | None = Query(default=None),
    is_completed: bool | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TaskOut]:
    stmt = select(TaskItem)
    if submission_id is not None:
        stmt = stmt.where(TaskItem.submission_id == submission_id)
    if opportunity_id is not None:
        stmt = stmt.where(TaskItem.opportunity_id == opportunity_id)
    if is_completed is not None:
        stmt = stmt.where(TaskItem.is_completed.is_(is_completed))

    stmt = stmt.order_by(
        TaskItem.is_completed.asc(),
        TaskItem.due_at.is_(None),
        TaskItem.due_at.asc(),
        desc(TaskItem.id),
    )
    rows = db.scalars(stmt).all()
    return [TaskOut.model_validate(r) for r in rows]


@router.post("/tasks", response_model=TaskOut)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)) -> TaskOut:
    if payload.opportunity_id is not None and db.get(Opportunity, payload.opportunity_id) is None:
        raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
    if payload.submission_id is not None and db.get(Submission, payload.submission_id) is None:
        raise HTTPException(status_code=404, detail="Postulación no encontrada.")

    task = TaskItem(
        opportunity_id=payload.opportunity_id,
        submission_id=payload.submission_id,
        title=payload.title.strip()[:255],
        due_at=payload.due_at,
        is_completed=payload.is_completed,
        priority=payload.priority,
        notes=payload.notes,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskOut.model_validate(task)


@router.put("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    db: Session = Depends(get_db),
) -> TaskOut:
    task = db.get(TaskItem, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")

    fields = payload.model_fields_set
    if "opportunity_id" in fields:
        if payload.opportunity_id is not None and db.get(Opportunity, payload.opportunity_id) is None:
            raise HTTPException(status_code=404, detail="Oportunidad no encontrada.")
        task.opportunity_id = payload.opportunity_id
    if "submission_id" in fields:
        if payload.submission_id is not None and db.get(Submission, payload.submission_id) is None:
            raise HTTPException(status_code=404, detail="Postulación no encontrada.")
        task.submission_id = payload.submission_id
    if "title" in fields and payload.title is not None:
        task.title = payload.title.strip()[:255]
    if "due_at" in fields:
        task.due_at = payload.due_at
    if "is_completed" in fields and payload.is_completed is not None:
        task.is_completed = payload.is_completed
    if "priority" in fields and payload.priority is not None:
        task.priority = payload.priority
    if "notes" in fields:
        task.notes = payload.notes

    db.commit()
    db.refresh(task)
    return TaskOut.model_validate(task)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    task = db.get(TaskItem, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    db.delete(task)
    db.commit()
    return {"deleted": True, "id": task_id}
