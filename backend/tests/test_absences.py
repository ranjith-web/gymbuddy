from datetime import date, timedelta

from app.planning.engine import program_week, reschedule, training_dates

MONDAY = date(2026, 12, 7)
PROFILE = {"nickname": "Test", "age": 30, "height_cm": 175, "goal": "six_pack", "measurement": {"weight_kg": 80}}


# ---------------------------------------------------------------- engine

def test_no_leave_matches_the_original_schedule():
    assert reschedule(MONDAY, 6, 24, set()) == training_dates(MONDAY, 6, 4)


def test_leave_pushes_that_workout_and_all_later_ones():
    original = training_dates(MONDAY, 6, 4)
    tuesday = date(2026, 12, 8)
    moved = reschedule(MONDAY, 6, 24, {tuesday})
    assert moved[0] == original[0]  # Monday untouched
    assert moved[1] == date(2026, 12, 9)  # Tuesday's workout now on Wednesday
    assert moved[1:-1] == original[2:]  # everything after slides one training day
    assert moved[-1] == date(2027, 1, 4)  # last one skips Sunday 3 Jan to Monday
    assert tuesday not in moved
    assert all(d.weekday() != 6 for d in moved)  # Sundays stay rest days


def test_completed_workouts_keep_their_date():
    moved = reschedule(MONDAY, 6, 5, {MONDAY}, completed={0: MONDAY})
    assert moved[0] == MONDAY


def test_program_week_follows_the_workout_not_the_calendar():
    assert [program_week(n, 6) for n in (1, 6, 7, 24)] == [1, 1, 2, 4]
    assert [program_week(n, 3) for n in (1, 3, 4, 12)] == [1, 1, 2, 4]


# ---------------------------------------------------------------- API

def make_plan(client, **profile):
    uid = client.post("/api/profile", json={**PROFILE, **profile}).json()["id"]
    return client.post("/api/plans", json={"user_id": uid, "start_date": MONDAY.isoformat()}).json()


def dates(plan):
    return [w["scheduled_on"] for w in plan["workouts"]]


def test_take_and_undo_leave(client):
    plan = make_plan(client)
    before = dates(plan)
    w2 = plan["workouts"][1]

    r = client.post(f"/api/plans/{plan['id']}/absences", json={"date": "2026-12-08", "reason": "travel"})
    assert r.status_code == 201, r.text
    after = r.json()
    assert after["absences"] == [{"date": "2026-12-08", "reason": "travel"}]
    assert "2026-12-08" not in dates(after)
    moved = after["workouts"][1]
    assert moved["id"] == w2["id"] and moved["template_key"] == w2["template_key"]
    assert moved["scheduled_on"] == "2026-12-09"
    assert moved["week"] == 1  # still program week 1
    assert [w["exercises"] for w in after["workouts"]] == [w["exercises"] for w in plan["workouts"]]

    undone = client.delete(f"/api/plans/{plan['id']}/absences/2026-12-08").json()
    assert undone["absences"] == [] and dates(undone) == before


def test_leave_rules(client):
    plan = make_plan(client)
    pid = plan["id"]
    sunday = "2026-12-13"
    assert client.post(f"/api/plans/{pid}/absences", json={"date": sunday}).status_code == 400
    assert client.post(f"/api/plans/{pid}/absences", json={"date": "2026-12-08"}).status_code == 201
    assert client.post(f"/api/plans/{pid}/absences", json={"date": "2026-12-08"}).status_code == 409
    assert client.post("/api/plans/999/absences", json={"date": "2026-12-08"}).status_code == 404
    assert client.delete(f"/api/plans/{pid}/absences/2026-12-10").status_code == 404


def test_next_month_starts_after_the_shifted_one(client):
    plan = make_plan(client)
    pid = plan["id"]
    # Two leave days push month 1's last workout into the week of 4 Jan.
    client.post(f"/api/plans/{pid}/absences", json={"date": "2026-12-08"})
    shifted = client.post(f"/api/plans/{pid}/absences", json={"date": "2026-12-09"}).json()
    last = date.fromisoformat(dates(shifted)[-1])
    assert last == date(2027, 1, 5)

    m2 = client.post("/api/plans", json={"user_id": plan["user_id"]}).json()
    start = date.fromisoformat(m2["start_date"])
    assert start == date(2027, 1, 11)  # the Monday after
    assert start > last and start.weekday() == 0
    assert m2["workouts"][0]["scheduled_on"] == "2027-01-11"
    assert start - last < timedelta(days=7)
