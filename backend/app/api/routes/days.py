from datetime import date

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from app.api.deps import AnyPrincipal, ClockDep, DbDep, MacDevice, UserPrincipal
from app.models import StudyDay, Task
from app.schemas.activity import (
    HeartbeatIn,
    HeartbeatOut,
    ScheduleStartIn,
    TaskIn,
    TaskOut,
    TaskPatch,
)
from app.schemas.status import DaySummaryOut, StatusOut
from app.services.errors import DomainError
from app.services.heartbeat import MinuteReport, ingest_minutes
from app.services.lock_state import compute_status
from app.services.study_day import cancel_start, ensure_current_day, schedule_start, start_day

router = APIRouter(tags=["study day"])


@router.get("/state", response_model=StatusOut)
def get_state(principal: AnyPrincipal, db: DbDep, clock: ClockDep) -> StatusOut:
    """Lock state + progress. Polled by the phone, the Mac agent and the dashboard."""
    status = compute_status(db, principal.user_id, clock.now())
    db.commit()  # rollover may have closed/opened days
    return StatusOut.build(status)


@router.post("/days/current/start", response_model=StatusOut)
def start_current_day(principal: UserPrincipal, db: DbDep, clock: ClockDep) -> StatusOut:
    now = clock.now()
    start_day(db, principal.user_id, now)
    status = compute_status(db, principal.user_id, now)
    db.commit()
    return StatusOut.build(status)


@router.put("/days/{study_date}/scheduled-start", response_model=StatusOut)
def set_scheduled_start(
    study_date: date, body: ScheduleStartIn, principal: UserPrincipal, db: DbDep, clock: ClockDep,
) -> StatusOut:
    """Start today or tomorrow at a set time instead of pressing Start Day. One day only."""
    now = clock.now()
    schedule_start(db, principal.user_id, now, study_date, body.time)
    status = compute_status(db, principal.user_id, now)
    db.commit()
    return StatusOut.build(status)


@router.delete("/days/{study_date}/scheduled-start", response_model=StatusOut)
def delete_scheduled_start(
    study_date: date, principal: UserPrincipal, db: DbDep, clock: ClockDep,
) -> StatusOut:
    """Cancel a start time that hasn't fired yet (Jay's choice: changeable until then)."""
    now = clock.now()
    cancel_start(db, principal.user_id, now, study_date)
    status = compute_status(db, principal.user_id, now)
    db.commit()
    return StatusOut.build(status)


@router.get("/days", response_model=list[DaySummaryOut])
def list_days(
    principal: UserPrincipal, db: DbDep, clock: ClockDep,
    limit: int = Query(default=31, ge=1, le=366),
) -> list[StudyDay]:
    ensure_current_day(db, principal.user_id, clock.now())
    db.commit()
    return list(db.scalars(
        select(StudyDay).where(StudyDay.user_id == principal.user_id)
        .order_by(StudyDay.study_date.desc()).limit(limit)
    ))


@router.post("/heartbeat", response_model=HeartbeatOut)
def heartbeat(body: HeartbeatIn, device: MacDevice, db: DbDep, clock: ClockDep) -> HeartbeatOut:
    now = clock.now()
    result = ingest_minutes(
        db, device, [MinuteReport(**m.model_dump()) for m in body.minutes], now
    )
    status = compute_status(db, device.user_id, now)
    db.commit()
    return HeartbeatOut(
        accepted=result.accepted, duplicates=result.duplicates,
        not_counted=result.not_counted, rejected=result.rejected,
        status=StatusOut.build(status),
    )


# --- optional daily checklist ---------------------------------------------------

@router.get("/days/current/tasks", response_model=list[TaskOut])
def list_tasks(principal: UserPrincipal, db: DbDep, clock: ClockDep) -> list[Task]:
    day = ensure_current_day(db, principal.user_id, clock.now())
    db.commit()
    return list(db.scalars(
        select(Task).where(Task.study_day_id == day.id).order_by(Task.position, Task.id)
    ))


@router.post("/days/current/tasks", response_model=TaskOut, status_code=201)
def add_task(body: TaskIn, principal: UserPrincipal, db: DbDep, clock: ClockDep) -> Task:
    day = ensure_current_day(db, principal.user_id, clock.now())
    task = Task(study_day_id=day.id, title=body.title, position=body.position, done=False)
    db.add(task)
    db.commit()
    return task


def _owned_task(db, task_id: int, user_id: int) -> Task:
    task = db.get(Task, task_id)
    if task is None or db.get(StudyDay, task.study_day_id).user_id != user_id:
        raise DomainError("not_found", "Task not found", 404)
    return task


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskPatch, principal: UserPrincipal, db: DbDep) -> Task:
    task = _owned_task(db, task_id, principal.user_id)
    for name, value in body.model_dump(exclude_unset=True).items():
        if value is None:
            raise DomainError("invalid_task", f"{name} cannot be null", 422)
        setattr(task, name, value)
    db.commit()
    return task


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, principal: UserPrincipal, db: DbDep) -> Response:
    db.delete(_owned_task(db, task_id, principal.user_id))
    db.commit()
    return Response(status_code=204)
