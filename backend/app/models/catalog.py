"""Schema for the exercise catalog and day templates in /data.

These Pydantic models are the contract for everything downstream: the hard
filters, the retrieval index and the plan engine all assume data that
passed this validation.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Slots each block can fill. A day template asks for "block.slot" and the
# plan engine picks one exercise that lists that slot.
BLOCK_SLOTS: dict[str, list[str]] = {
    "back": ["vertical_pull_bw", "vertical_pull_machine", "horizontal_row", "unilateral_row", "hinge"],
    "biceps": ["curl", "hammer", "isolation"],
    "calves": ["calf_raise"],
    "shoulders": ["press", "lateral", "front", "rear", "traps", "warmup"],
    "abs": ["lower", "upper", "obliques", "stability"],
    "cardio": ["conditioning", "machine"],
    "chest": ["bodyweight_push", "flat_press", "incline_press", "press_variation", "fly"],
    "triceps": ["pushdown", "overhead", "extension"],
    "legs": ["squat_bodyweight", "squat_main", "squat_variation", "quad_isolation", "hinge"],
    "forearms": ["flexion", "extension"],
}
ALL_SLOTS: set[str] = {f"{b}.{s}" for b, slots in BLOCK_SLOTS.items() for s in slots}

Block = Literal["back", "biceps", "calves", "shoulders", "abs", "cardio", "chest", "triceps", "legs", "forearms"]

Muscle = Literal[
    "lats", "upper_back", "traps", "rear_delts", "front_delts", "side_delts", "rotator_cuff",
    "chest", "upper_chest", "lower_chest", "triceps", "biceps", "brachialis", "forearms",
    "abs", "lower_abs", "obliques", "lower_back", "hip_flexors",
    "glutes", "quadriceps", "hamstrings", "adductors", "calves", "full_body",
]

Equipment = Literal[
    "bodyweight", "pull_up_bar", "dip_bars", "dumbbell", "barbell", "ez_bar", "plate",
    "bench", "incline_bench", "decline_bench", "preacher_bench", "hyperextension_bench",
    "cable", "lat_pulldown_machine", "assisted_pull_up_machine", "smith_machine", "squat_rack", "landmine",
    "leg_press_machine", "hack_squat_machine", "leg_extension_machine", "leg_curl_machine",
    "shoulder_press_machine", "rear_delt_machine", "pec_deck_machine", "calf_raise_machine",
    "stability_ball", "jump_rope", "treadmill", "stationary_bike", "stair_stepper",
]

Joint = Literal["knee", "lower_back", "shoulder", "wrist", "elbow"]


class Difficulty(str, Enum):
    beginner = "beginner"
    intermediate = "intermediate"
    advanced = "advanced"

    @property
    def rank(self) -> int:
        return ["beginner", "intermediate", "advanced"].index(self.value)


class Level(str, Enum):
    """Ordered level used for impact and joint stress. A missing joint means low."""

    low = "low"
    moderate = "moderate"
    high = "high"

    @property
    def rank(self) -> int:
        return ["low", "moderate", "high"].index(self.value)


class ExerciseSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str
    block: Block
    slots: list[str] = Field(min_length=1)
    pattern: str
    primary: list[Muscle] = Field(min_length=1)
    secondary: list[Muscle] = []
    equipment: list[Equipment] = Field(min_length=1)
    difficulty: Difficulty
    impact: Level = Level.low
    stress: dict[Joint, Level] = {}
    measure: Literal["reps", "time"] = "reps"
    cues: list[str] = Field(min_length=1)
    aliases: list[str] = []
    source_ids: list[str] = Field(min_length=1)

    @field_validator("slots")
    @classmethod
    def slots_exist(cls, v: list[str]) -> list[str]:
        unknown = [s for s in v if s not in ALL_SLOTS]
        if unknown:
            raise ValueError(f"unknown slots {unknown}")
        return v

    @model_validator(mode="after")
    def own_block_slot(self) -> "ExerciseSpec":
        if not any(s.startswith(f"{self.block}.") for s in self.slots):
            raise ValueError(f"{self.id}: needs at least one slot in its own block '{self.block}'")
        return self

    def contraindicated_for(self) -> set[str]:
        """Joints this exercise should be avoided for when the user has a restriction there."""
        return {joint for joint, level in self.stress.items() if level == Level.high}

    def embedding_text(self) -> str:
        """Text indexed in the vector store (Day 2)."""
        return (
            f"{self.name}. {self.block} exercise, {self.pattern.replace('_', ' ')} pattern. "
            f"Primary: {', '.join(self.primary)}. Secondary: {', '.join(self.secondary) or 'none'}. "
            f"Equipment: {', '.join(self.equipment)}. Difficulty: {self.difficulty.value}. "
            f"Cues: {' '.join(self.cues)}"
        )


class Source(BaseModel):
    id: str
    title: str
    url: str | None = None
    license: str | None = None
    notes: str = ""


class Prescription(BaseModel):
    sets: int
    reps: str | None = None
    hold: str | None = None
    rest_sec: str


class BlockSpec(BaseModel):
    block: Block
    slots: list[str]
    prescription: str  # key into DayTemplates.prescriptions

    @model_validator(mode="after")
    def slots_belong_to_block(self) -> "BlockSpec":
        bad = [s for s in self.slots if s not in BLOCK_SLOTS[self.block]]
        if bad:
            raise ValueError(f"{self.block}: unknown slots {bad}")
        return self


class DayTemplate(BaseModel):
    name: str
    blocks: list[BlockSpec]


class DayTemplates(BaseModel):
    rotation: list[str]
    training_weekdays: list[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]]
    weeks_per_month: int
    prescriptions: dict[str, Prescription]
    days: dict[str, DayTemplate]

    @model_validator(mode="after")
    def references_resolve(self) -> "DayTemplates":
        missing_days = [d for d in self.rotation if d not in self.days]
        if missing_days:
            raise ValueError(f"rotation references unknown days {missing_days}")
        for key, day in self.days.items():
            for b in day.blocks:
                if b.prescription not in self.prescriptions:
                    raise ValueError(f"day {key}: unknown prescription '{b.prescription}'")
        return self
