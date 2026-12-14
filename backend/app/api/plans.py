from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, col, func, select

from app.catalog import Catalog, get_catalog
from app.db import get_session
from app.models.tables import Absence, Exercise, Plan, User, Workout, WorkoutExercise
from app.planning.engine import build_month, next_monday, program_week, reschedule, slot_demand, week_focus
from app.planning.pipeline import choose
from app.planning.selector import ClaudeSelector, get_selector
from app.rag.index import VectorRanker, open_ranker

router = APIRouter(prefix="/api/plans", tags=["plans"])

_ranker: VectorRanker | None = None


def get_ranker() -> VectorRanker | None:
    """Opened on first use; stays None until scripts/ingest_data.py has built the index."""
    global _ranker
    if _ranker is None:
        _ranker = open_ranker()
    return _ranker


class PlanCreate(BaseModel):
    user_id: int
    start_date: Optional[date] = None


class ExerciseOut(BaseModel):
    position: int
    block: str
    slot: str
    exercise_id: str
    name: str
    equipment: list[str]
    cues: list[str]
    sets: int
    reps: Optional[str]
    hold: Optional[str]
    rest_sec: str
    technique: Optional[str]
    reason: str


class WorkoutOut(BaseModel):
    id: int
    day_number: int
    week: int
    scheduled_on: date
    template_key: str
    name: str
    completed_at: Optional[datetime]
    exercises: list[ExerciseOut]


class AbsenceIn(BaseModel):
    date: date
    reason: Optional[str] = Field(default=None, max_length=200)


class AbsenceOut(BaseModel):
    date: date
    reason: Optional[str]


class PlanOut(BaseModel):
    id: int
    user_id: int
    month_index: int
    start_date: date
    summary: str
    week_focus: list[str]
    notes: list[dict]
    absences: list[AbsenceOut]
    workouts: list[WorkoutOut]


def _plan_out(session: Session, plan: Plan, user: User, catalog: Catalog) -> PlanOut:
    workouts = session.exec(select(Workout).where(Workout.plan_id == plan.id).order_by(Workout.day_number)).all()
    rows = session.exec(
        select(WorkoutExercise)
        .where(col(WorkoutExercise.workout_id).in_([w.id for w in workouts]))
        .order_by(WorkoutExercise.workout_id, WorkoutExercise.position)
    ).all()
    by_workout: dict[int, list[ExerciseOut]] = {w.id: [] for w in workouts}
    for r in rows:
        spec = catalog.exercises.get(r.exercise_id)
        by_workout[r.workout_id].append(
            ExerciseOut(
                **r.model_dump(exclude={"id", "workout_id", "source_ids"}),
                name=spec.name if spec else r.exercise_id,
                equipment=list(spec.equipment) if spec else [],
                cues=spec.cues if spec else [],
            )
        )
    absences = session.exec(select(Absence).where(Absence.plan_id == plan.id).order_by(Absence.absent_on)).all()
    return PlanOut(
        id=plan.id,
        user_id=plan.user_id,
        month_index=plan.month_index,
        start_date=plan.start_date,
        summary=plan.summary,
        week_focus=week_focus(user.experience),
        notes=plan.adjustments,
        absences=[AbsenceOut(date=a.absent_on, reason=a.reason) for a in absences],
        workouts=[
            WorkoutOut(
                **w.model_dump(exclude={"plan_id"}),
                week=program_week(w.day_number, user.days_per_week),
                exercises=by_workout[w.id],
            )
            for w in workouts
        ],
    )


def _latest_plan(session: Session, user_id: int) -> Plan | None:
    return session.exec(select(Plan).where(Plan.user_id == user_id).order_by(col(Plan.month_index).desc())).first()


@router.post("", status_code=201, response_model=PlanOut)
def create_plan(
    body: PlanCreate,
    session: Session = Depends(get_session),
    ranker: VectorRanker | None = Depends(get_ranker),
    selector: ClaudeSelector | None = Depends(get_selector),
) -> PlanOut:
    """Generate the user's next month. The first call makes month 1; each later call continues from the last."""
    user = session.get(User, body.user_id)
    if user is None:
        raise HTTPException(404, f"No profile with id {body.user_id}")
    if not session.exec(select(func.count()).select_from(Exercise)).one():
        raise HTTPException(503, "The exercise table is empty. Run scripts/ingest_data.py first.")

    catalog = get_catalog()
    last = _latest_plan(session, user.id)
    if body.start_date:
        start = body.start_date
    elif last:
        # The Monday after the last month's final workout, which leave days may have pushed back.
        last_day = session.exec(select(func.max(Workout.scheduled_on)).where(Workout.plan_id == last.id)).one()
        start = next_monday((last_day or last.start_date) + timedelta(days=1))
    else:
        start = next_monday(date.today())

    # How far earlier months got through the rotation and each slot's candidates.
    history = session.exec(
        select(Workout.id, Workout.plan_id, WorkoutExercise.block, WorkoutExercise.slot, WorkoutExercise.exercise_id)
        .join(Plan, Plan.id == Workout.plan_id)
        .join(WorkoutExercise, WorkoutExercise.workout_id == Workout.id, isouter=True)
        .where(Plan.user_id == user.id)
    ).all()
    prior_workouts = len({row[0] for row in history})
    prior_uses = Counter(f"{b}.{s}" for _, _, b, s, _ in history if b)
    last_month: dict[str, list[str]] = {}
    for _, pid, b, s, eid in history:
        if b and last and pid == last.id and eid not in last_month.setdefault(f"{b}.{s}", []):
            last_month[f"{b}.{s}"].append(eid)

    demand = slot_demand(user, catalog.templates, start, prior_workouts)
    choice = choose(session, user, catalog, demand, ranker=ranker, selector=selector, last_month=last_month)
    # A rotation Claude just chose starts from its first pick; it already avoids last month's.
    for key in choice.claude_slots:
        prior_uses.pop(key, None)

    def pool(key: str):
        if key in choice.ordered:
            return choice.ordered[key]
        # Slots outside this month's demand are only used as block fallbacks.
        extra = choose(session, user, catalog, {key: 1}, ranker=None, selector=None)
        return extra.ordered[key]

    month_index = (last.month_index + 1) if last else 1
    draft = build_month(
        user=user,
        templates=catalog.templates,
        pool=pool,
        start=start,
        month_index=month_index,
        prior_workouts=prior_workouts,
        prior_uses=prior_uses,
        reasons=choice.reasons,
        coach_note=choice.coach_note,
    )

    plan = Plan(
        user_id=user.id,
        month_index=month_index,
        start_date=draft.start_date,
        summary=draft.summary,
        adjustments=choice.notes + draft.notes,
    )
    session.add(plan)
    session.flush()
    for dw in draft.workouts:
        w = Workout(
            plan_id=plan.id, day_number=dw.day_number, scheduled_on=dw.scheduled_on,
            template_key=dw.template_key, name=dw.name,
        )
        session.add(w)
        session.flush()
        session.add_all(
            WorkoutExercise(
                workout_id=w.id, position=pos, block=x.block, slot=x.slot, exercise_id=x.exercise.id,
                sets=x.sets, reps=x.reps, hold=x.hold, rest_sec=x.rest_sec, technique=x.technique,
                reason=x.reason, source_ids=x.exercise.source_ids,
            )
            for pos, x in enumerate(dw.exercises, start=1)
        )
    session.commit()
    session.refresh(plan)
    return _plan_out(session, plan, user, catalog)


@router.get("/latest", response_model=Optional[PlanOut])
def latest_plan(user_id: int, session: Session = Depends(get_session)) -> Optional[PlanOut]:
    """The user's newest plan, or null if they haven't generated one yet."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(404, f"No profile with id {user_id}")
    plan = _latest_plan(session, user_id)
    return _plan_out(session, plan, user, get_catalog()) if plan else None


@router.get("/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: int, session: Session = Depends(get_session)) -> PlanOut:
    plan = session.get(Plan, plan_id)
    if plan is None:
        raise HTTPException(404, f"No plan with id {plan_id}")
    return _plan_out(session, plan, session.get(User, plan.user_id), get_catalog())


# ---------------------------------------------------------------- leave days

def _shift(session: Session, plan: Plan, user: User) -> None:
    """Re-date every workout in the plan from its leave days. Order never changes."""
    workouts = session.exec(select(Workout).where(Workout.plan_id == plan.id).order_by(Workout.day_number)).all()
    leave = {a.absent_on for a in session.exec(select(Absence).where(Absence.plan_id == plan.id)).all()}
    done = {i: w.scheduled_on for i, w in enumerate(workouts) if w.completed_at}
    for w, d in zip(workouts, reschedule(plan.start_date, user.days_per_week, len(workouts), leave, done)):
        w.scheduled_on = d
        session.add(w)


def _plan_and_user(session: Session, plan_id: int) -> tuple[Plan, User]:
    plan = session.get(Plan, plan_id)
    if plan is None:
        raise HTTPException(404, f"No plan with id {plan_id}")
    return plan, session.get(User, plan.user_id)


@router.post("/{plan_id}/absences", status_code=201, response_model=PlanOut)
def add_absence(plan_id: int, body: AbsenceIn, session: Session = Depends(get_session)) -> PlanOut:
    """Take a leave day: mark the date absent and move that workout and every later one forward."""
    plan, user = _plan_and_user(session, plan_id)
    if session.exec(select(Absence).where(Absence.plan_id == plan.id, Absence.absent_on == body.date)).first():
        raise HTTPException(409, f"{body.date} is already marked as leave.")
    workout = session.exec(
        select(Workout).where(Workout.plan_id == plan.id, Workout.scheduled_on == body.date)
    ).first()
    if workout is None:
        raise HTTPException(400, f"There's no workout on {body.date}, so there's nothing to move.")
    if workout.completed_at:
        raise HTTPException(409, "That workout is already done, so it can't be marked as leave.")

    session.add(Absence(plan_id=plan.id, absent_on=body.date, reason=body.reason))
    session.flush()
    _shift(session, plan, user)
    session.commit()
    return _plan_out(session, plan, user, get_catalog())


@router.delete("/{plan_id}/absences/{absent_on}", response_model=PlanOut)
def remove_absence(plan_id: int, absent_on: date, session: Session = Depends(get_session)) -> PlanOut:
    """Undo a leave day: the workouts move back."""
    plan, user = _plan_and_user(session, plan_id)
    absence = session.exec(
        select(Absence).where(Absence.plan_id == plan.id, Absence.absent_on == absent_on)
    ).first()
    if absence is None:
        raise HTTPException(404, f"No leave on {absent_on}")
    session.delete(absence)
    session.flush()
    _shift(session, plan, user)
    session.commit()
    return _plan_out(session, plan, user, get_catalog())
