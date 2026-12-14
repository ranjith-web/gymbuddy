"""Free, local exercise selection: the default when Claude is off.

Gives the same output as the Claude selector (a rotation per slot, a reason
per pick, a coach note), from the exercise data alone:

- Equipment alternates between cycles: candidates are grouped by equipment
  family and taken round-robin.
- The month gets harder: within a family, easier exercises come first; for
  beginners, the more stable families (machines, cables) lead.
- Exercises used last month go to the back of the queue.
- Reasons and the coach note are written from templates.
"""

from __future__ import annotations

from collections import OrderedDict

from app.catalog import get_catalog
from app.models.catalog import ExerciseSpec, Level
from app.planning.selector import Selection, SlotRequest

FAMILY_LABEL = {
    "machine": "Machine",
    "smith": "Smith machine",
    "cable": "Cable",
    "dumbbell": "Dumbbell",
    "bodyweight": "Bodyweight",
    "plate": "Plate",
    "ez_bar": "EZ-bar",
    "landmine": "Landmine",
    "barbell": "Barbell",
    "other": "Alternative",
}
# Most stable first: where beginners start.
STABILITY = list(FAMILY_LABEL)

BODYWEIGHT_KIT = {"bodyweight", "pull_up_bar", "dip_bars", "bench", "incline_bench", "decline_bench"}

MUSCLE_LABEL = {
    "upper_back": "upper back", "rear_delts": "rear delts", "front_delts": "front delts",
    "side_delts": "side delts", "rotator_cuff": "rotator cuff", "upper_chest": "upper chest",
    "lower_chest": "lower chest", "lower_abs": "lower abs", "lower_back": "lower back",
    "hip_flexors": "hip flexors", "full_body": "full body", "quadriceps": "quads",
}

JOINT_LABEL = {"lower_back": "lower back"}


def family(e: ExerciseSpec) -> str:
    eq = set(e.equipment)
    if "smith_machine" in eq:
        return "smith"
    if any(x.endswith("_machine") for x in eq):
        return "machine"
    for fam in ("cable", "landmine", "barbell", "ez_bar", "dumbbell", "plate"):
        if fam in eq:
            return fam
    if eq <= BODYWEIGHT_KIT:
        return "bodyweight"
    return "other"


def rotation(cands: list[ExerciseSpec], experience: str, recent: list[str]) -> list[ExerciseSpec]:
    """Round-robin across equipment families, easier first within each family.

    `cands` arrive in relevance order (vector ranking); that order breaks ties.
    """
    relevance = {e.id: i for i, e in enumerate(cands)}
    groups: OrderedDict[str, list[ExerciseSpec]] = OrderedDict()
    for e in cands:
        groups.setdefault(family(e), []).append(e)
    for members in groups.values():
        members.sort(key=lambda e: (e.id in recent, e.difficulty.rank, relevance[e.id]))

    if experience == "beginner":
        order = sorted(groups, key=STABILITY.index)
    else:
        order = sorted(groups, key=lambda f: relevance[groups[f][0].id])  # most relevant family first

    out: list[ExerciseSpec] = []
    while any(groups[f] for f in order):
        for f in order:
            if groups[f]:
                out.append(groups[f].pop(0))
    # Last month's picks go last, so a new month brings new exercises when it can.
    return [e for e in out if e.id not in recent] + [e for e in out if e.id in recent]


def _muscles(e: ExerciseSpec) -> str:
    names = [MUSCLE_LABEL.get(m, m.replace("_", " ")) for m in e.primary[:2]]
    return " and ".join(names)


def reason(e: ExerciseSpec, prev: ExerciseSpec | None, restrictions: list[str], slot_loads: set[str] | None = None) -> str:
    """One-line reason. Joints are only mentioned where the slot has exercises
    that load them (`slot_loads`), i.e. where the choice actually protected them."""
    fam = family(e)
    text = f"{FAMILY_LABEL[fam]} option for {_muscles(e)}" if fam != "other" else f"Works {_muscles(e)}"
    joints = []
    for j in restrictions:
        if slot_loads is not None and j not in slot_loads:
            continue
        level = e.stress.get(j)
        label = JOINT_LABEL.get(j, j)
        if level == Level.moderate:
            joints.append(f"some {label} load, keep it controlled")
        elif level is None:
            joints.append(f"easy on your {label}")
    if joints:
        text += "; " + joints[0]
    elif prev is not None and e.difficulty.rank > prev.difficulty.rank:
        text += f"; a step up from {prev.name}"
    elif prev is None and fam in ("machine", "smith", "cable"):
        text += "; a stable place to start"
    return text + "."


COACH_NOTES = {
    "six_pack": (
        "This month trains your whole body with core work on two days of every four. "
        "Visible abs depend on both stronger abdominals and lower overall body fat, so steady eating and sleep "
        "matter as much as the crunches; no exercise burns fat from your belly specifically."
    ),
    "fat_loss": (
        "Strength work keeps your muscle while the cardio finishers add to what you burn. "
        "Results come from consistency over weeks, with a modest calorie deficit rather than a crash diet."
    ),
    "muscle_gain": (
        "Every muscle group is trained once per rotation with 10-12 rep sets close to failure. "
        "Add weight once you hit the top of the rep range with good form, and eat enough protein to grow."
    ),
    "strength": (
        "The main lifts use heavier sets of 6-8 with longer rests. "
        "Add a little weight each time a day comes round if every rep was clean."
    ),
    "endurance": (
        "Higher reps, short rests and cardio finishers build work capacity. "
        "Aim to keep the same pace across all sets before making them harder."
    ),
    "general": (
        "A balanced month of strength, core and conditioning across the whole body. "
        "Focus on good form and showing up; the plan gets harder week by week."
    ),
}


def coach_note(user) -> str:
    goal = getattr(user.goal, "value", user.goal)
    note = COACH_NOTES.get(goal, COACH_NOTES["general"])
    if user.experience == "beginner":
        note += " As a beginner, start light enough that the last two reps are hard but clean."
    if user.restrictions:
        joints = ", ".join(JOINT_LABEL.get(j, j) for j in user.restrictions)
        note += f" Exercises that load your {joints} heavily were left out; stop any movement that causes pain."
    return note


class RuleSelector:
    def select(self, user, requests: list[SlotRequest]) -> Selection:
        order: dict[str, list[str]] = {}
        reasons: dict[str, dict[str, str]] = {}
        for r in requests:
            if not r.candidates:
                continue
            seq = rotation(r.candidates, user.experience, r.recent)
            # Joints that some exercise in this slot loads, before the user's filter.
            loads = {j for e in get_catalog().candidates(r.key) for j in e.stress}
            order[r.key] = [e.id for e in seq]
            reasons[r.key] = {
                e.id: reason(e, seq[i - 1] if i else None, user.restrictions, loads) for i, e in enumerate(seq)
            }
        return Selection(order, reasons, coach_note(user))
