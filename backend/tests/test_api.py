from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_includes_disclaimer():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "not provide medical advice" in body["disclaimer"]


def test_filter_exercises_by_slot():
    r = client.get("/api/exercises", params={"slot": "back.vertical_pull_bw"})
    ids = {e["id"] for e in r.json()}
    assert {"pull_up", "negative_pull_up"} <= ids
    assert "lat_pulldown" not in ids


def test_unknown_exercise_is_404():
    assert client.get("/api/exercises/not_real").status_code == 404


def test_templates_endpoint():
    days = client.get("/api/templates").json()["days"]
    assert days["A"]["name"] == "Back + Biceps + Calves"
