"""Exercise selection: hard filter (SQL) → vector rank → rules (or Claude) → code check.

Each step can only narrow or reorder what the step before it allowed. If the
vector index or Claude is unavailable, the step is skipped and the plan says
so; the plan is still built from safe exercises.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlmodel import Session

from app.catalog import Catalog
from app.config import settings
from app.filters.hard import eligible_ids
from app.models.catalog import ExerciseSpec
from app.planning.engine import prefer_low_stress, rule_order
from app.planning.rules_selector import RuleSelector
from app.planning.selector import GOAL_TEXT, ClaudeSelector, SelectionError, SlotRequest
from app.rag.index import VectorRanker


@dataclass
class Choice:
    ordered: dict[str, list[ExerciseSpec]]  # slot key -> candidates in rotation order
    reasons: dict[str, dict[str, str]] = field(default_factory=dict)
    coach_note: str = ""
    claude_slots: set[str] = field(default_factory=set)  # slots with a freshly chosen rotation
    notes: list[dict[str, str]] = field(default_factory=list)


def _query(user, key: str) -> str:
    block, slot = key.split(".")
    goal = GOAL_TEXT.get(getattr(user.goal, "value", user.goal), str(user.goal))
    return f"{slot.replace('_', ' ')} {block} exercise. Goal: {goal}. Level: {user.experience}."


def choose(
    session: Session,
    user,
    catalog: Catalog,
    demand: dict[str, int],
    *,
    ranker: VectorRanker | None,
    selector: ClaudeSelector | None,
    last_month: dict[str, list[str]] | None = None,
) -> Choice:
    def filtered(key: str) -> list[ExerciseSpec]:
        ids = eligible_ids(
            session, key, experience=user.experience, equipment=user.equipment, restrictions=user.restrictions
        )
        return prefer_low_stress([catalog.exercises[i] for i in ids if i in catalog.exercises], user.restrictions)

    # 1-2. Hard filter, then rank by similarity to the slot and the user's goal.
    ordered: dict[str, list[ExerciseSpec]] = {}
    for key in demand:
        cands = filtered(key)
        if ranker and len(cands) > 1:
            by_id = {e.id: e for e in cands}
            cands = [by_id[i] for i in ranker.rank(_query(user, key), list(by_id))]
        else:
            cands = rule_order(cands, user.experience)
        ordered[key] = cands

    choice = Choice(ordered)
    if ranker is None:
        choice.notes.append({"kind": "ai", "message": "The exercise search index isn't built, so exercises were ordered by simple rules. Run scripts/ingest_data.py to build it."})

    # 3. Order each slot's rotation: Claude if switched on, otherwise free local rules.
    rules_msg = "Exercises picked by GymBuddy's rules: equipment alternates between cycles and harder variations come later in the month."
    sel = None
    if selector is not None:
        requests = [
            SlotRequest(key, n, ordered[key][: settings.candidates_per_slot], (last_month or {}).get(key, []))
            for key, n in demand.items()
        ]
        try:
            sel = selector.select(user, requests)
            msg = "Claude chose and ordered the exercises from the safe candidates."
            if sel.rejected:
                msg += f" {len(sel.rejected)} suggestion(s) outside the allowed list were dropped."
            choice.notes.append({"kind": "ai", "message": msg})
        except SelectionError as err:
            choice.notes.append({"kind": "ai", "message": f"Claude wasn't used ({err})."})
    if sel is None:
        requests = [SlotRequest(key, n, ordered[key], (last_month or {}).get(key, [])) for key, n in demand.items()]
        sel = RuleSelector().select(user, requests)
        choice.notes.append({"kind": "ai", "message": rules_msg})

    # 4. Code check (Claude's IDs were validated inside select()); put the chosen
    #    rotation first and keep the other safe candidates after it as spares.
    for key, ids in sel.order.items():
        if not ids:
            continue
        by_id = {e.id: e for e in ordered[key]}
        ordered[key] = [by_id[i] for i in ids if i in by_id] + [e for e in ordered[key] if e.id not in ids]
        choice.claude_slots.add(key)
    choice.reasons = sel.reasons
    choice.coach_note = sel.coach_note
    return choice
