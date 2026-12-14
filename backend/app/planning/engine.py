"""Rules engine for one month of workouts.

Structure is decided here, in code: which days you train, the A/B/C/D
rotation, how many exercises fit in your session, sets and reps, and the
technique that makes each week harder. Exercise choice per slot is a
rotation through the hard-filtered candidates; vector ranking and Claude
replace that step later without changing anything else.

This module has no database access, so it can be tested on its own.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Protocol

from app.models.catalog import BLOCK_SLOTS, DayTemplate, DayTemplates, ExerciseSpec, Level, Prescription
from app.models.tables import Goal

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

# Training days for each frequency. Rest days are spread out where possible.
SCHEDULES: dict[int, list[str]] = {
    6: ["mon", "tue", "wed", "thu", "fri", "sat"],
    5: ["mon", "tue", "wed", "fri", "sat"],
    4: ["mon", "tue", "thu", "fri"],
    3: ["mon", "wed", "fri"],
}

EXPERIENCE_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}

# A session may run this much over the user's time before exercises get cut.
TIME_TOLERANCE = 1.10
SETUP_SEC = 60  # moving between exercises, setting weights
REP_SET_SEC = 40  # one set of 10-15 reps


class UserLike(Protocol):
    goal: Goal
    experience: str
    days_per_week: int
    session_minutes: int
    restrictions: list[str]


@dataclass
class DraftExercise:
    block: str
    slot: str
    exercise: ExerciseSpec
    sets: int
    reps: str | None
    hold: str | None
    rest_sec: str
    technique: str | None = None
    reason: str = ""


@dataclass
class DraftWorkout:
    day_number: int
    scheduled_on: date
    week: int
    template_key: str
    name: str
    exercises: list[DraftExercise] = field(default_factory=list)


@dataclass
class DraftPlan:
    start_date: date
    summary: str
    workouts: list[DraftWorkout]
    notes: list[dict[str, str]]


# ---------------------------------------------------------------- schedule

def next_monday(today: date) -> date:
    return today + timedelta(days=(7 - today.weekday()) % 7)


def training_dates(start: date, days_per_week: int, weeks: int) -> list[date]:
    days = set(SCHEDULES[days_per_week])
    return [
        d
        for d in (start + timedelta(days=i) for i in range(weeks * 7))
        if WEEKDAYS[d.weekday()] in days
    ]


def next_training_date(on_or_after: date, days_per_week: int, skip: set[date]) -> date:
    """First training day on or after the date that isn't a leave day."""
    days = set(SCHEDULES[days_per_week])
    d = on_or_after
    while WEEKDAYS[d.weekday()] not in days or d in skip:
        d += timedelta(days=1)
    return d


def reschedule(
    start: date,
    days_per_week: int,
    count: int,
    absences: set[date],
    completed: dict[int, date] | None = None,
) -> list[date]:
    """Dates for workouts 1..count, in order, after taking leave days out.

    Every workout keeps its place in the sequence; a leave day pushes it and
    all later ones to the next training days. Completed workouts (index ->
    date) keep the date they were done on.
    """
    completed = completed or {}
    dates: list[date] = []
    cursor = start
    for i in range(count):
        d = completed.get(i) or next_training_date(cursor, days_per_week, absences)
        dates.append(d)
        cursor = d + timedelta(days=1)
    return dates


def program_week(day_number: int, days_per_week: int) -> int:
    """Program week of a workout (1-4), which stays the same when leave shifts its date."""
    return (day_number - 1) // days_per_week + 1


# ---------------------------------------------------------------- prescriptions

def prescriptions_for(goal: Goal, templates: DayTemplates) -> dict[str, Prescription]:
    """The template's prescriptions, with the main lifts adjusted to the goal."""
    p = dict(templates.prescriptions)
    if goal == Goal.strength:
        p["strength"] = p["strength"].model_copy(update={"reps": "6-8", "rest_sec": "120-180"})
    elif goal == Goal.endurance:
        p["strength"] = p["strength"].model_copy(update={"reps": "15-20", "rest_sec": "30-45"})
    return p


def _midpoint(text: str) -> float:
    nums = [float(n) for n in re.findall(r"\d+", text)]
    return sum(nums) / len(nums)


def exercise_seconds(p: Prescription, sets: int) -> float:
    work = REP_SET_SEC if p.reps else _midpoint(p.hold or "30")
    return sets * (work + _midpoint(p.rest_sec)) + SETUP_SEC


@dataclass
class FittedDay:
    blocks: list[tuple[str, str, list[str]]]  # (block, prescription key, slots)
    set_cut: int  # sets removed from every exercise
    dropped: list[str]  # "block.slot" cut to fit the time
    minutes: float


def fit_to_time(day: DayTemplate, prescriptions: dict[str, Prescription], minutes: int) -> FittedDay:
    """Cut exercises (then one set each) until the day fits the session time.

    Exercises come off the end of whichever block has the most left, and
    every block keeps at least one.
    """
    blocks = [(b.block, b.prescription, list(b.slots)) for b in day.blocks]
    budget = minutes * 60 * TIME_TOLERANCE

    def total(set_cut: int) -> float:
        return sum(
            exercise_seconds(prescriptions[pk], max(2, prescriptions[pk].sets - set_cut)) * len(slots)
            for _, pk, slots in blocks
        )

    dropped: list[str] = []
    while total(0) > budget:
        trimmable = [b for b in blocks if len(b[2]) > 1]
        if not trimmable:
            break
        block, _, slots = max(trimmable, key=lambda b: len(b[2]))
        dropped.append(f"{block}.{slots.pop()}")

    set_cut = 1 if total(0) > budget else 0
    return FittedDay(blocks, set_cut, dropped, total(set_cut) / 60)


# ---------------------------------------------------------------- progression

WEEK_FOCUS = {
    "beginner": [
        "Learn the movements at a steady pace.",
        "Slow the lowering to 3 seconds on the first lift of each muscle group.",
        "Slow lowering on every main lift.",
        "Keep the slow lowering and push for one more rep than last week, then reassess.",
    ],
    "trained": [
        "Settle into the rotation and find working weights.",
        "Slow the lowering to 3 seconds on the first lift of each muscle group.",
        "Add a drop set on the last lift of each muscle group.",
        "Superset the last two lifts of each muscle group, then reassess.",
    ],
}


def week_focus(experience: str) -> list[str]:
    return WEEK_FOCUS["beginner" if experience == "beginner" else "trained"]


def technique_for(week: int, index: int, count: int, experience: str) -> str | None:
    """Technique for exercise `index` of `count` in a strength block."""
    first, last = index == 0, index == count - 1
    if week == 2:
        return "eccentric_3s" if first else None
    if experience == "beginner":
        return "eccentric_3s" if week >= 3 else None
    if week == 3:
        return "drop_set" if last and count > 1 else ("eccentric_3s" if first else None)
    if week == 4:
        return "superset" if count > 1 and index >= count - 2 else ("eccentric_3s" if first else None)
    return None


# ---------------------------------------------------------------- exercise choice

def prefer_low_stress(cands: list[ExerciseSpec], restrictions: list[str]) -> list[ExerciseSpec]:
    """Drop exercises with moderate stress on a protected joint, if at least two remain.

    Keeps the incoming order.
    """
    protected = set(restrictions)
    easy = [e for e in cands if not any(e.stress.get(j) == Level.moderate for j in protected)]
    return easy if len(easy) >= 2 else list(cands)


def rule_order(cands: list[ExerciseSpec], experience: str) -> list[ExerciseSpec]:
    """Order used when there is no vector index: the user's own level first, then by name."""
    rank = EXPERIENCE_RANK[experience]
    return sorted(cands, key=lambda e: (abs(rank - e.difficulty.rank), e.name))


class Picker:
    """Rotates through each slot's candidates, in the order the pool gives, so
    exercises change every cycle.

    Cursors start from how often a slot was used in earlier months, so month 2
    carries on where month 1 stopped instead of starting over.
    """

    def __init__(
        self,
        pool: Callable[[str], list[ExerciseSpec]],
        user: UserLike,
        prior_uses: dict[str, int],
    ):
        self._pool = pool
        self._user = user
        self._cache: dict[str, list[ExerciseSpec]] = {}
        self.cursors: dict[str, int] = defaultdict(int, prior_uses)

    def candidates(self, key: str) -> list[ExerciseSpec]:
        if key not in self._cache:
            if key.endswith(".*"):
                block = key[:-2]
                seen: dict[str, ExerciseSpec] = {}
                for s in BLOCK_SLOTS[block]:
                    for e in self.candidates(f"{block}.{s}"):
                        seen.setdefault(e.id, e)
                self._cache[key] = list(seen.values())
            else:
                self._cache[key] = prefer_low_stress(self._pool(key), self._user.restrictions)
        return self._cache[key]

    def _next(self, key: str, used: set[str]) -> ExerciseSpec | None:
        cands = self.candidates(key)
        for k in range(len(cands)):
            e = cands[(self.cursors[key] + k) % len(cands)]
            if e.id not in used:
                self.cursors[key] += 1
                return e
        return None

    def pick(self, block: str, slot: str, used: set[str]) -> tuple[ExerciseSpec, bool] | None:
        """Next exercise for the slot, or (if none fits) for any slot in the block.

        Returns (exercise, used_fallback), or None if the whole block is empty.
        """
        e = self._next(f"{block}.{slot}", used)
        if e:
            return e, False
        e = self._next(f"{block}.*", used)
        return (e, True) if e else None


# ---------------------------------------------------------------- month

def _dose(p: Prescription, e: ExerciseSpec) -> tuple[str | None, str | None]:
    """(reps, hold) for this exercise under this prescription."""
    if e.measure == "time":
        return None, p.hold or "30s"
    if p.reps:
        return p.reps, None
    return None, p.hold  # circuits: rep exercises done for time


def slot_demand(user: UserLike, templates: DayTemplates, start: date, prior_workouts: int = 0) -> dict[str, int]:
    """How many times each "block.slot" is filled this month, after time trimming."""
    prescriptions = prescriptions_for(user.goal, templates)
    fitted = {k: fit_to_time(d, prescriptions, user.session_minutes) for k, d in templates.days.items()}
    demand: dict[str, int] = defaultdict(int)
    for i, _ in enumerate(training_dates(start, user.days_per_week, templates.weeks_per_month)):
        key = templates.rotation[(prior_workouts + i) % len(templates.rotation)]
        for block, _, slots in fitted[key].blocks:
            for slot in slots:
                demand[f"{block}.{slot}"] += 1
    return dict(demand)


def build_month(
    *,
    user: UserLike,
    templates: DayTemplates,
    pool: Callable[[str], list[ExerciseSpec]],
    start: date,
    month_index: int = 1,
    prior_workouts: int = 0,
    prior_uses: dict[str, int] | None = None,
    reasons: dict[str, dict[str, str]] | None = None,
    coach_note: str = "",
) -> DraftPlan:
    prescriptions = prescriptions_for(user.goal, templates)
    picker = Picker(pool, user, prior_uses or {})
    fitted = {k: fit_to_time(d, prescriptions, user.session_minutes) for k, d in templates.days.items()}
    notes: dict[str, dict[str, str]] = {}  # keyed to de-duplicate

    def note(kind: str, message: str) -> None:
        notes.setdefault(f"{kind}:{message}", {"kind": kind, "message": message})

    workouts: list[DraftWorkout] = []
    for i, day in enumerate(training_dates(start, user.days_per_week, templates.weeks_per_month)):
        key = templates.rotation[(prior_workouts + i) % len(templates.rotation)]
        week = program_week(i + 1, user.days_per_week)
        w = DraftWorkout(i + 1, day, week, key, templates.days[key].name)
        used: set[str] = set()
        fit = fitted[key]

        for block, pkey, slots in fit.blocks:
            p = prescriptions[pkey]
            sets = max(2, p.sets - fit.set_cut)
            picked: list[DraftExercise] = []
            for slot in slots:
                got = picker.pick(block, slot, used)
                if got is None:
                    if picked:
                        note("gap", f"Only {len(picked)} {block} exercises fit your equipment, level and joints, so Day {key} has fewer {block} exercises.")
                    else:
                        note("gap", f"No {block} exercise fits your equipment, level and joints, so Day {key} skips {block}.")
                    break
                e, fallback = got
                used.add(e.id)
                if fallback:
                    note("fallback", f"Nothing fits the {block} {slot.replace('_', ' ')} slot for you; another {block} exercise fills it.")
                reps, hold = _dose(p, e)
                why = (reasons or {}).get(f"{block}.{slot}", {}).get(e.id)
                reason = why or (f"{block.title()} · {slot.replace('_', ' ')}" + (" (substitute)" if fallback else ""))
                picked.append(DraftExercise(block, slot, e, sets, reps, hold, p.rest_sec, reason=reason))
            if pkey == "strength":
                for idx, ex in enumerate(picked):
                    ex.technique = technique_for(week, idx, len(picked), user.experience)
            w.exercises.extend(picked)
        workouts.append(w)

    for key, fit in fitted.items():
        if fit.dropped:
            note("time", f"Day {key} cut to fit {user.session_minutes} min: dropped {', '.join(s.replace('_', ' ').replace('.', ' ') for s in fit.dropped)}.")
        if fit.set_cut:
            note("time", f"Day {key} still runs long, so its exercises use one set fewer.")

    days = user.days_per_week
    summary = (
        f"Month {month_index}: {len(workouts)} workouts over 4 weeks, {days} days a week. "
        f"Days rotate {' → '.join(templates.rotation)} "
        f"({'; '.join(f'{k}: {templates.days[k].name}' for k in templates.rotation)}), "
        "and exercises change each time a day comes round."
    )
    if coach_note:
        summary = f"{summary}\n\n{coach_note}"
    return DraftPlan(start, summary, workouts, list(notes.values()))
