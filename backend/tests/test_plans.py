from datetime import date
from types import SimpleNamespace

import pytest

from app.catalog import get_catalog
from app.filters.hard import eligible_ids
from app.models.catalog import Level
from app.models.tables import Goal
from app.planning.engine import build_month, fit_to_time, next_monday, prescriptions_for

MONDAY = date(2026, 12, 7)


def make_user(**kw):
    base = dict(
        goal=Goal.six_pack, experience="beginner", days_per_week=6, session_minutes=75,
        restrictions=[], equipment=None,
    )
    return SimpleNamespace(**{**base, **kw})


def month(session, user, **kw):
    catalog = get_catalog()

    def pool(slot):
        ids = eligible_ids(
            session, slot, experience=user.experience, equipment=user.equipment, restrictions=user.restrictions
        )
        return [catalog.exercises[i] for i in ids]

    return build_month(user=user, templates=catalog.templates, pool=pool, start=MONDAY, **kw)


# ---------------------------------------------------------------- hard filter

def test_filter_respects_equipment_level_and_joints(session):
    user = make_user(equipment=["bodyweight", "dumbbell", "bench"], restrictions=["knee"])
    catalog = get_catalog()
    for slot in ["legs.squat_main", "legs.squat_variation", "cardio.conditioning", "chest.fly"]:
        for eid in eligible_ids(session, slot, experience="beginner", equipment=user.equipment, restrictions=["knee"]):
            e = catalog.exercises[eid]
            assert set(e.equipment) <= set(user.equipment), eid
            assert e.difficulty.value == "beginner", eid
            assert e.stress.get("knee") != Level.high, eid
            assert e.impact != Level.high, eid


# ---------------------------------------------------------------- schedule

def test_six_days_gives_24_workouts_in_rotation(session):
    plan = month(session, make_user())
    assert len(plan.workouts) == 24
    assert [w.template_key for w in plan.workouts[:8]] == list("ABCDABCD")
    assert all(w.scheduled_on.weekday() != 6 for w in plan.workouts)  # Sunday rest
    assert plan.workouts[-1].scheduled_on < date(2027, 1, 4)
    assert [w.week for w in plan.workouts[::6]] == [1, 2, 3, 4]


def test_three_days_is_mon_wed_fri(session):
    plan = month(session, make_user(days_per_week=3))
    assert len(plan.workouts) == 12
    assert {w.scheduled_on.weekday() for w in plan.workouts} == {0, 2, 4}


def test_rotation_continues_from_previous_month(session):
    plan = month(session, make_user(days_per_week=5), prior_workouts=20 + 1)
    assert plan.workouts[0].template_key == "B"


def test_next_monday():
    assert next_monday(date(2026, 12, 2)) == MONDAY  # Wednesday
    assert next_monday(MONDAY) == MONDAY


# ---------------------------------------------------------------- exercise choice

def test_no_repeats_within_a_workout(session):
    for w in month(session, make_user()).workouts:
        ids = [x.exercise.id for x in w.exercises]
        assert len(ids) == len(set(ids)), (w.day_number, ids)


def test_exercises_rotate_between_cycles(session):
    plan = month(session, make_user())
    a_days = [w for w in plan.workouts if w.template_key == "A"]
    first_row = [x.exercise.id for x in a_days[0].exercises if x.slot == "horizontal_row"]
    second_row = [x.exercise.id for x in a_days[1].exercises if x.slot == "horizontal_row"]
    assert first_row != second_row


def test_every_pick_passed_the_hard_filter(session):
    user = make_user(equipment=["bodyweight", "dumbbell", "bench", "cable"], restrictions=["shoulder", "knee"])
    for w in month(session, user).workouts:
        for x in w.exercises:
            assert set(x.exercise.equipment) <= set(user.equipment)
            assert not {"shoulder", "knee"} & x.exercise.contraindicated_for()


def test_bodyweight_only_reports_gaps_instead_of_failing(session):
    plan = month(session, make_user(equipment=["bodyweight"]))
    assert len(plan.workouts) == 24
    assert any(n["kind"] == "gap" for n in plan.notes)
    # Abs and cardio days still get filled.
    b_day = next(w for w in plan.workouts if w.template_key == "B")
    assert {x.block for x in b_day.exercises} >= {"abs", "cardio"}


# ---------------------------------------------------------------- dose and time

def test_default_day_fits_75_minutes_untouched():
    t = get_catalog().templates
    for key, day in t.days.items():
        fit = fit_to_time(day, prescriptions_for(Goal.six_pack, t), 75)
        assert fit.dropped == [] and fit.set_cut == 0, key


def test_short_session_trims_and_keeps_every_block(session):
    plan = month(session, make_user(session_minutes=30))
    a_day = plan.workouts[0]
    assert {x.block for x in a_day.exercises} == {"back", "biceps", "calves"}
    assert len(a_day.exercises) < 9
    assert any(n["kind"] == "time" for n in plan.notes)


def test_strength_goal_uses_heavier_reps(session):
    plan = month(session, make_user(goal=Goal.strength, session_minutes=120))
    back = next(x for x in plan.workouts[0].exercises if x.block == "back")
    assert back.reps == "6-8"


@pytest.mark.parametrize(("experience", "week3"), [("beginner", "eccentric_3s"), ("intermediate", "drop_set")])
def test_techniques_progress_by_week(session, experience, week3):
    plan = month(session, make_user(experience=experience))
    by_week = {w.week: w for w in reversed(plan.workouts) if w.template_key == "A"}
    assert all(x.technique is None for x in by_week[1].exercises)
    back3 = [x for x in by_week[3].exercises if x.block == "back"]
    assert back3[-1].technique == week3


# ---------------------------------------------------------------- API

PROFILE = {
    "nickname": "Test", "age": 30, "height_cm": 175, "goal": "six_pack",
    "measurement": {"weight_kg": 80},
}


def test_create_then_fetch_plan(client):
    uid = client.post("/api/profile", json=PROFILE).json()["id"]
    none_yet = client.get("/api/plans/latest", params={"user_id": uid})
    assert none_yet.status_code == 200 and none_yet.json() is None
    assert client.get("/api/plans/latest", params={"user_id": 999}).status_code == 404

    r = client.post("/api/plans", json={"user_id": uid, "start_date": "2026-12-07"})
    assert r.status_code == 201, r.text
    plan = r.json()
    assert plan["month_index"] == 1
    assert len(plan["workouts"]) == 24
    first = plan["workouts"][0]["exercises"][0]
    assert first["name"] and first["cues"] and first["sets"] == 4

    assert client.get("/api/plans/latest", params={"user_id": uid}).json() == plan
    assert client.get(f"/api/plans/{plan['id']}").json() == plan


def test_second_month_follows_the_first(client):
    uid = client.post("/api/profile", json={**PROFILE, "days_per_week": 5}).json()["id"]
    m1 = client.post("/api/plans", json={"user_id": uid, "start_date": "2026-12-07"}).json()
    m2 = client.post("/api/plans", json={"user_id": uid}).json()
    assert m2["month_index"] == 2
    assert m2["start_date"] == "2027-01-04"
    assert m2["workouts"][0]["template_key"] == "A"  # 20 workouts = 5 full cycles
    a1 = [x["exercise_id"] for x in m1["workouts"][0]["exercises"]]
    a2 = [x["exercise_id"] for x in m2["workouts"][0]["exercises"]]
    assert a1 != a2


def test_plan_for_unknown_user_is_404(client):
    assert client.post("/api/plans", json={"user_id": 999}).status_code == 404
