"""Claude picks each slot's exercise rotation from the candidates code allowed.

One request per month: for every slot, Claude orders a rotation from that
slot's candidates and gives a short reason for each pick. Code then checks
every ID against the slot's candidate list and drops anything else, so
Claude can shape the plan but can't put an unsafe or unavailable exercise
in it.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import anthropic
from pydantic import BaseModel, Field, ValidationError

from app.config import settings
from app.models.catalog import ExerciseSpec

log = logging.getLogger(__name__)

GOAL_TEXT = {
    "six_pack": "build visible abs (core strength plus full-body training; abs also depend on body fat)",
    "fat_loss": "lose fat while keeping muscle",
    "muscle_gain": "gain muscle",
    "strength": "get stronger on compound lifts",
    "endurance": "improve endurance",
    "general": "general fitness",
}

SYSTEM = """You are the exercise-selection step of GymBuddy, a workout planner.

Code has already fixed the month's structure (days, slots, sets, reps) and has
already removed every exercise that is unsafe for this person or needs
equipment they lack. Your job: for each slot, choose and order the exercises
the slot will rotate through this month. Each time a day comes round, the
slot uses the next exercise in your rotation.

Rules:
- Use only exercise IDs listed under that slot. Never invent or alter an ID.
- Return exactly `picks` exercises per slot, all different, unless the slot
  has fewer candidates; then return all of them.
- Order the rotation so consecutive cycles differ in equipment or angle, and
  so the month goes from simpler or more stable movements to harder ones,
  especially for beginners.
- Prefer exercises that serve the person's goal and spare the joints they
  protect, even among the allowed ones.
- Each reason is one short phrase (under 12 words) a lifter would find useful.
- coach_note: two or three plain sentences about how this month's selection
  serves their goal. No medical claims, no promises of spot reduction or fast
  results."""

SCHEMA = {
    "type": "object",
    "properties": {
        "slots": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "slot": {"type": "string"},
                    "rotation": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "exercise_id": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                            "required": ["exercise_id", "reason"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["slot", "rotation"],
                "additionalProperties": False,
            },
        },
        "coach_note": {"type": "string"},
    },
    "required": ["slots", "coach_note"],
    "additionalProperties": False,
}


class _Pick(BaseModel):
    exercise_id: str
    reason: str = Field(max_length=300)


class _Slot(BaseModel):
    slot: str
    rotation: list[_Pick]


class _Selection(BaseModel):
    slots: list[_Slot]
    coach_note: str = Field(max_length=1500)


@dataclass
class SlotRequest:
    key: str  # "block.slot"
    picks: int  # how many distinct exercises the month can use
    candidates: list[ExerciseSpec]  # already filtered and vector-ranked
    recent: list[str] = field(default_factory=list)  # IDs this slot used last month


@dataclass
class Selection:
    order: dict[str, list[str]]  # slot key -> validated rotation of IDs
    reasons: dict[str, dict[str, str]]  # slot key -> exercise id -> reason
    coach_note: str
    rejected: list[str] = field(default_factory=list)  # "slot: id" Claude proposed that weren't allowed


class SelectionError(Exception):
    pass


def validate(raw: _Selection, requests: list[SlotRequest]) -> Selection:
    """Keep only IDs that are candidates for their slot, without repeats."""
    allowed = {r.key: {e.id for e in r.candidates} for r in requests}
    order: dict[str, list[str]] = {}
    reasons: dict[str, dict[str, str]] = {}
    rejected: list[str] = []
    for s in raw.slots:
        if s.slot not in allowed:
            rejected.extend(f"{s.slot}: {p.exercise_id}" for p in s.rotation)
            continue
        ids = order.setdefault(s.slot, [])
        for p in s.rotation:
            if p.exercise_id not in allowed[s.slot]:
                rejected.append(f"{s.slot}: {p.exercise_id}")
            elif p.exercise_id not in ids:
                ids.append(p.exercise_id)
                reasons.setdefault(s.slot, {})[p.exercise_id] = p.reason.strip()
    return Selection(order, reasons, raw.coach_note.strip(), rejected)


def _candidate_line(e: ExerciseSpec) -> str:
    stress = ", ".join(f"{j} {lvl.value}" for j, lvl in e.stress.items()) or "none"
    return (
        f"  - {e.id} | {e.name} | {e.difficulty.value} | primary: {', '.join(e.primary)} "
        f"| equipment: {', '.join(e.equipment)} | joint stress: {stress}"
    )


def build_prompt(user, requests: list[SlotRequest]) -> str:
    # Only what the choice needs: no name, age or measurements leave the server.
    protect = ", ".join(user.restrictions) or "none"
    lines = [
        f"Goal: {GOAL_TEXT.get(getattr(user.goal, 'value', user.goal), user.goal)}",
        f"Experience: {user.experience}",
        f"Training: {user.days_per_week} days a week, about {user.session_minutes} minutes",
        f"Joints to protect: {protect}",
        "",
        "Slots:",
    ]
    for r in requests:
        lines.append(f"{r.key} (picks: {min(r.picks, len(r.candidates))})")
        if r.recent:
            lines.append(f"  used last month (prefer others if there's a good choice): {', '.join(r.recent)}")
        lines.extend(_candidate_line(e) for e in r.candidates)
    return "\n".join(lines)


class ClaudeSelector:
    def __init__(self, client: anthropic.Anthropic):
        self._client = client

    def select(self, user, requests: list[SlotRequest]) -> Selection:
        requests = [r for r in requests if r.candidates]
        try:
            with self._client.beta.messages.stream(
                model=settings.model,
                max_tokens=32000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={
                    "effort": settings.effort,
                    "format": {"type": "json_schema", "schema": SCHEMA},
                },
                system=SYSTEM,
                messages=[{"role": "user", "content": build_prompt(user, requests)}],
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as err:
            raise SelectionError("Claude rejected the API key") from err
        except anthropic.RateLimitError as err:
            raise SelectionError("Claude is rate limited right now") from err
        except anthropic.APIStatusError as err:
            raise SelectionError(f"Claude returned an error ({err.status_code})") from err
        except anthropic.APIConnectionError as err:
            raise SelectionError("couldn't reach Claude") from err

        log.info("exercise selection: request %s, model %s, usage %s", msg._request_id, msg.model, msg.usage)
        if msg.stop_reason == "refusal":
            raise SelectionError("Claude declined the request")
        if msg.stop_reason == "max_tokens":
            raise SelectionError("Claude's answer was cut off")

        text = next((b.text for b in msg.content if b.type == "text"), "")
        try:
            raw = _Selection.model_validate(json.loads(text))
        except (json.JSONDecodeError, ValidationError) as err:
            raise SelectionError("Claude's answer didn't match the expected format") from err
        return validate(raw, requests)


def get_selector() -> ClaudeSelector | None:
    """The Claude selector, or None when it's turned off or there are no credentials."""
    if not settings.use_claude:
        return None
    try:
        # An explicit key from .env wins; otherwise the SDK's own lookup
        # (ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / `ant auth login` profile).
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key else anthropic.Anthropic()
    except anthropic.AnthropicError:
        return None
    if client.api_key is None and client.auth_token is None and getattr(client, "credentials", None) is None:
        return None  # the SDK only complains at request time
    return ClaudeSelector(client)
