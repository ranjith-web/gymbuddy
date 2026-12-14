"""SQLite tables (SQLModel)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Goal(str, Enum):
    six_pack = "six_pack"
    fat_loss = "fat_loss"
    muscle_gain = "muscle_gain"
    strength = "strength"
    endurance = "endurance"
    general = "general"


# ---------------------------------------------------------------- users

class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    nickname: str
    age: int = Field(ge=13, le=100)
    sex: Optional[str] = None
    height_cm: float = Field(gt=0)
    goal: Goal
    experience: str = "beginner"  # beginner | intermediate | advanced
    days_per_week: int = Field(default=6, ge=3, le=6)
    session_minutes: int = Field(default=75, ge=20, le=150)
    calorie_target: Optional[int] = Field(default=None, ge=1200, le=6000)
    # Joints to protect: knee, lower_back, shoulder, wrist, elbow
    restrictions: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    # None means a full commercial gym
    equipment: Optional[list[str]] = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=_now)


class Measurement(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    taken_on: date
    weight_kg: float = Field(gt=0)
    chest_cm: Optional[float] = None
    waist_cm: Optional[float] = None
    hip_cm: Optional[float] = None
    neck_cm: Optional[float] = None
    biceps_cm: Optional[float] = None
    thighs_cm: Optional[float] = None
    calves_cm: Optional[float] = None
    body_fat_pct: Optional[float] = Field(default=None, ge=2, le=70)


# ---------------------------------------------------------------- plans

class Plan(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    month_index: int = 1
    start_date: date
    summary: str = ""
    adjustments: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=_now)


class Workout(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    plan_id: int = Field(foreign_key="plan.id", index=True)
    day_number: int  # 1..24 within the month
    scheduled_on: date
    template_key: str  # A | B | C | D
    name: str
    completed_at: Optional[datetime] = None


class Absence(SQLModel, table=True):
    """A leave day: no training on this date, so later workouts move forward."""

    __table_args__ = (UniqueConstraint("plan_id", "absent_on"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    plan_id: int = Field(foreign_key="plan.id", index=True)
    absent_on: date
    reason: Optional[str] = None
    created_at: datetime = Field(default_factory=_now)


class WorkoutExercise(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    workout_id: int = Field(foreign_key="workout.id", index=True)
    position: int
    block: str
    slot: str
    exercise_id: str = Field(foreign_key="exercise.id")
    sets: int
    reps: Optional[str] = None
    hold: Optional[str] = None
    rest_sec: str
    technique: Optional[str] = None  # eccentric_3s, drop_set, superset, ...
    reason: str = ""
    source_ids: list[str] = Field(default_factory=list, sa_column=Column(JSON))


# ---------------------------------------------------------------- exercise catalog
# Loaded from data/exercises.json by scripts/ingest_data.py. Slots, equipment
# and joint stress get their own rows so the hard filter is plain SQL.

class Exercise(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str
    block: str = Field(index=True)
    difficulty_rank: int  # 0 beginner, 1 intermediate, 2 advanced
    impact_rank: int  # 0 low, 1 moderate, 2 high
    measure: str
    spec: dict[str, Any] = Field(sa_column=Column(JSON))


class ExerciseSlot(SQLModel, table=True):
    exercise_id: str = Field(foreign_key="exercise.id", primary_key=True)
    slot: str = Field(primary_key=True, index=True)


class ExerciseEquipment(SQLModel, table=True):
    exercise_id: str = Field(foreign_key="exercise.id", primary_key=True)
    equipment: str = Field(primary_key=True)


class ExerciseStress(SQLModel, table=True):
    exercise_id: str = Field(foreign_key="exercise.id", primary_key=True)
    joint: str = Field(primary_key=True)
    level_rank: int  # 1 moderate, 2 high
