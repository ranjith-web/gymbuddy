from typing import get_args

import pytest

from app.models.catalog import Equipment
from app.models.profile import EQUIPMENT_GROUPS

VALID = {
    "nickname": "  Ranj  ",
    "age": 28,
    "height_cm": 175,
    "goal": "six_pack",
    "experience": "beginner",
    "restrictions": ["knee", "knee"],
    "equipment": ["dumbbell", "bench"],
    "measurement": {"weight_kg": 78.5, "waist_cm": 86},
}


def test_create_and_read_profile(client):
    r = client.post("/api/profile", json=VALID)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["nickname"] == "Ranj"
    assert body["restrictions"] == ["knee"]
    assert body["equipment"] == ["bodyweight", "dumbbell", "bench"]
    assert body["days_per_week"] == 6
    assert body["latest_measurement"]["weight_kg"] == 78.5
    assert body["latest_measurement"]["waist_cm"] == 86

    again = client.get(f"/api/profile/{body['id']}").json()
    assert again == body


def test_full_gym_is_null_equipment(client):
    body = client.post("/api/profile", json={**VALID, "equipment": None}).json()
    assert body["equipment"] is None


@pytest.mark.parametrize(
    "patch",
    [
        {"age": 12},
        {"nickname": "   "},
        {"goal": "get_huge"},
        {"restrictions": ["neck"]},
        {"equipment": ["rowing_machine"]},
        {"calorie_target": 800},
        {"measurement": {"waist_cm": 80}},  # weight missing
    ],
)
def test_rejects_bad_input(client, patch):
    assert client.post("/api/profile", json={**VALID, **patch}).status_code == 422


def test_unknown_profile_is_404(client):
    assert client.get("/api/profile/999").status_code == 404


def test_options_cover_all_equipment(client):
    grouped = [e for items in EQUIPMENT_GROUPS.values() for e in items]
    assert sorted(grouped) == sorted(get_args(Equipment))

    opts = client.get("/api/profile/options").json()
    assert {g["value"] for g in opts["goals"]} >= {"six_pack", "fat_loss"}
    assert "knee" in {j["value"] for j in opts["joints"]}
