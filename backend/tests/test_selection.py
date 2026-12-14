from types import SimpleNamespace

import pytest

from app.api.plans import get_ranker
from app.catalog import get_catalog
from app.main import app
from app.models.tables import Goal
from app.planning.selector import SelectionError, SlotRequest, _Pick, _Selection, _Slot, build_prompt, get_selector, validate

PROFILE = {
    "nickname": "Secret Name", "age": 41, "height_cm": 175, "goal": "six_pack",
    "restrictions": ["knee"], "measurement": {"weight_kg": 80, "waist_cm": 91},
}


def specs(*ids):
    return [get_catalog().exercises[i] for i in ids]


def test_validate_drops_ids_outside_the_slot_and_repeats():
    req = SlotRequest("back.vertical_pull_bw", 3, specs("pull_up", "negative_pull_up"))
    raw = _Selection(
        slots=[
            _Slot(slot="back.vertical_pull_bw", rotation=[
                _Pick(exercise_id="negative_pull_up", reason="build up to full pull-ups"),
                _Pick(exercise_id="lat_pulldown", reason="not a candidate here"),
                _Pick(exercise_id="negative_pull_up", reason="repeat"),
                _Pick(exercise_id="pull_up", reason="progression"),
            ]),
            _Slot(slot="made.up", rotation=[_Pick(exercise_id="pull_up", reason="x")]),
        ],
        coach_note="ok",
    )
    sel = validate(raw, [req])
    assert sel.order == {"back.vertical_pull_bw": ["negative_pull_up", "pull_up"]}
    assert sel.reasons["back.vertical_pull_bw"]["negative_pull_up"] == "build up to full pull-ups"
    assert sorted(sel.rejected) == ["back.vertical_pull_bw: lat_pulldown", "made.up: pull_up"]


def test_prompt_has_no_personal_details():
    user = SimpleNamespace(goal=Goal.six_pack, experience="beginner", days_per_week=6, session_minutes=75,
                           restrictions=["knee"], nickname="Secret Name", age=41)
    text = build_prompt(user, [SlotRequest("back.vertical_pull_bw", 2, specs("pull_up", "negative_pull_up"), ["pull_up"])])
    assert "Secret Name" not in text and "41" not in text
    assert "negative_pull_up" in text and "Joints to protect: knee" in text and "used last month" in text


class FakeClaude:
    """Reverses each slot's candidates and slips in one ID that isn't allowed."""

    def __init__(self):
        self.requests = None

    def select(self, user, requests):
        self.requests = requests
        raw = _Selection(
            slots=[
                _Slot(slot=r.key, rotation=[_Pick(exercise_id="squat_jump", reason="sneaky")]
                      + [_Pick(exercise_id=e.id, reason=f"why {e.id}") for e in reversed(r.candidates)])
                for r in requests
            ],
            coach_note="Steady month focused on form.",
        )
        return validate(raw, requests)


@pytest.fixture
def with_selector(client):
    def install(selector):
        app.dependency_overrides[get_selector] = lambda: selector
    yield install


def make_plan(client):
    uid = client.post("/api/profile", json=PROFILE).json()["id"]
    r = client.post("/api/plans", json={"user_id": uid, "start_date": "2026-12-07"})
    assert r.status_code == 201, r.text
    return r.json()


def test_plan_uses_claudes_order_and_drops_disallowed_ids(client, with_selector):
    fake = FakeClaude()
    with_selector(fake)
    plan = make_plan(client)

    # The knee-protecting user never gets the jump Claude slipped in.
    all_ids = {x["exercise_id"] for w in plan["workouts"] for x in w["exercises"]}
    assert "squat_jump" not in all_ids

    # First A day's first back exercise is the last candidate sent for that slot.
    req = next(r for r in fake.requests if r.key == "back.vertical_pull_bw")
    first = plan["workouts"][0]["exercises"][0]
    assert first["exercise_id"] == req.candidates[-1].id
    assert first["reason"] == f"why {first['exercise_id']}"
    assert "Steady month focused on form." in plan["summary"]
    assert any("Claude chose" in n["message"] and "dropped" in n["message"] for n in plan["notes"])

    # Claude only ever saw the top candidates per slot.
    assert all(len(r.candidates) <= 8 for r in fake.requests)


def test_failed_claude_call_still_builds_a_plan(client, with_selector):
    class Broken:
        def select(self, user, requests):
            raise SelectionError("couldn't reach Claude")

    with_selector(Broken())
    plan = make_plan(client)
    assert len(plan["workouts"]) == 24
    assert any("couldn't reach Claude" in n["message"] for n in plan["notes"])
    assert any("GymBuddy's rules" in n["message"] for n in plan["notes"])


def test_without_claude_the_rules_pick_and_explain(client):
    plan = make_plan(client)
    assert any("GymBuddy's rules" in n["message"] for n in plan["notes"])
    first = plan["workouts"][0]["exercises"][0]
    assert "option for" in first["reason"] or first["reason"].startswith("Works")
    assert "no exercise burns fat from your belly" in plan["summary"]
    assert "knee" in plan["summary"]


def test_real_vector_index_ranks_within_the_allowed_ids(client):
    from app.rag.index import open_ranker

    ranker = open_ranker()
    if ranker is None:
        pytest.skip("vector index not built (run scripts/ingest_data.py)")
    ids = [e.id for e in get_catalog().candidates("legs.squat_variation")][:5]
    ranked = ranker.rank("squat variation for beginners", ids)
    assert sorted(ranked) == sorted(ids)

    app.dependency_overrides[get_ranker] = lambda: ranker
    plan = make_plan(client)
    assert not any("index isn't built" in n["message"] for n in plan["notes"])
