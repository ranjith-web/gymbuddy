"""Hard filter: the safety and feasibility rules, as plain SQL.

Nothing downstream (rotation, vector ranking, Claude) can see an exercise
this filter removed.
"""

from __future__ import annotations

from sqlmodel import Session, select

from app.models.tables import Exercise, ExerciseEquipment, ExerciseSlot, ExerciseStress

EXPERIENCE_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}
HIGH = 2


def eligible_ids(
    session: Session,
    slot: str,
    *,
    experience: str,
    equipment: list[str] | None,
    restrictions: list[str],
) -> list[str]:
    """IDs of exercises that fill `slot` ("block.slot") and that this user can safely do.

    - difficulty at or below the user's experience
    - every piece of equipment the exercise needs is available (None = full gym)
    - no high stress on a joint the user protects
    - no high-impact work (jumping) when the user protects their knees
    """
    q = (
        select(Exercise.id)
        .join(ExerciseSlot, ExerciseSlot.exercise_id == Exercise.id)
        .where(ExerciseSlot.slot == slot, Exercise.difficulty_rank <= EXPERIENCE_RANK[experience])
    )
    if equipment is not None:
        lacking = select(ExerciseEquipment.exercise_id).where(ExerciseEquipment.equipment.not_in(equipment))
        q = q.where(Exercise.id.not_in(lacking))
    if restrictions:
        unsafe = select(ExerciseStress.exercise_id).where(
            ExerciseStress.joint.in_(restrictions), ExerciseStress.level_rank >= HIGH
        )
        q = q.where(Exercise.id.not_in(unsafe))
        if "knee" in restrictions:
            q = q.where(Exercise.impact_rank < HIGH)
    return list(session.exec(q.order_by(Exercise.id)))
