"""Request and response schemas for the profile API.

The SQLModel tables in tables.py don't validate on construction, so every
bound on user input lives here.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional, get_args

from pydantic import BaseModel, Field, field_validator

from app.models.catalog import Equipment, Joint
from app.models.tables import Goal

Experience = Literal["beginner", "intermediate", "advanced"]
Sex = Literal["male", "female", "other"]

# Body measurements in cm, all optional. Weight is required and handled separately.
CIRCUMFERENCES = (
    "chest_cm", "waist_cm", "hip_cm", "neck_cm",
    "biceps_cm", "thighs_cm", "calves_cm",
)

GOAL_INFO: dict[Goal, tuple[str, str]] = {
    Goal.six_pack: ("Build six-pack abs", "Core strength plus full-body training. Visible abs also depend on overall body fat; no exercise spot-reduces belly fat."),
    Goal.fat_loss: ("Lose fat", "Strength training to keep muscle, plus cardio and calorie awareness."),
    Goal.muscle_gain: ("Gain muscle", "Progressive overload on compound movements, with enough recovery."),
    Goal.strength: ("Improve strength", "Compound lifts with gradual progression."),
    Goal.endurance: ("Improve endurance", "Cardio, circuits and higher-rep work."),
    Goal.general: ("General fitness", "Balanced strength, mobility and cardio."),
}

# Groups for the equipment picker. A test checks this covers every Equipment value.
EQUIPMENT_GROUPS: dict[str, list[str]] = {
    "Free weights": ["dumbbell", "barbell", "ez_bar", "plate"],
    "Benches and racks": [
        "bench", "incline_bench", "decline_bench", "preacher_bench", "hyperextension_bench",
        "squat_rack", "smith_machine", "landmine", "pull_up_bar", "dip_bars",
    ],
    "Machines": [
        "cable", "lat_pulldown_machine", "assisted_pull_up_machine", "leg_press_machine",
        "hack_squat_machine", "leg_extension_machine", "leg_curl_machine", "shoulder_press_machine",
        "rear_delt_machine", "pec_deck_machine", "calf_raise_machine",
    ],
    "Cardio": ["treadmill", "stationary_bike", "stair_stepper", "jump_rope"],
    "Other": ["bodyweight", "stability_ball"],
}


def _label(value: str) -> str:
    return value.replace("_", " ").capitalize()


def profile_options() -> dict:
    return {
        "goals": [{"value": g.value, "label": label, "note": note} for g, (label, note) in GOAL_INFO.items()],
        "experience": list(get_args(Experience)),
        "sex": list(get_args(Sex)),
        "joints": [{"value": j, "label": _label(j)} for j in get_args(Joint)],
        "equipment_groups": [
            {"name": name, "items": [{"value": e, "label": _label(e)} for e in items]}
            for name, items in EQUIPMENT_GROUPS.items()
        ],
        "measurements": [{"value": m, "label": _label(m.removesuffix("_cm"))} for m in CIRCUMFERENCES],
    }


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


class MeasurementIn(BaseModel):
    weight_kg: float = Field(ge=25, le=350)
    chest_cm: Optional[float] = Field(default=None, gt=0, le=300)
    waist_cm: Optional[float] = Field(default=None, gt=0, le=300)
    hip_cm: Optional[float] = Field(default=None, gt=0, le=300)
    neck_cm: Optional[float] = Field(default=None, gt=0, le=100)
    biceps_cm: Optional[float] = Field(default=None, gt=0, le=100)
    thighs_cm: Optional[float] = Field(default=None, gt=0, le=150)
    calves_cm: Optional[float] = Field(default=None, gt=0, le=100)
    body_fat_pct: Optional[float] = Field(default=None, ge=2, le=70)


class MeasurementOut(MeasurementIn):
    id: int
    taken_on: date


class ProfileFields(BaseModel):
    nickname: str = Field(min_length=1, max_length=40)
    age: int = Field(ge=13, le=100)
    sex: Optional[Sex] = None
    height_cm: float = Field(ge=100, le=250)
    goal: Goal
    experience: Experience = "beginner"
    days_per_week: int = Field(default=6, ge=3, le=6)
    session_minutes: int = Field(default=75, ge=20, le=150)
    # The floor keeps the app from endorsing an extreme deficit.
    calorie_target: Optional[int] = Field(default=None, ge=1200, le=6000)
    restrictions: list[Joint] = []
    # None means a full commercial gym.
    equipment: Optional[list[Equipment]] = None

    @field_validator("nickname")
    @classmethod
    def strip_nickname(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("nickname can't be blank")
        return v

    @field_validator("restrictions")
    @classmethod
    def dedupe_restrictions(cls, v: list[str]) -> list[str]:
        return _dedupe(v)

    @field_validator("equipment")
    @classmethod
    def always_bodyweight(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        # Everyone can do bodyweight work, so a custom list always includes it.
        if v is None:
            return None
        return _dedupe(["bodyweight", *v])


class ProfileIn(ProfileFields):
    measurement: MeasurementIn


class ProfileOut(ProfileFields):
    id: int
    created_at: datetime
    latest_measurement: Optional[MeasurementOut] = None
