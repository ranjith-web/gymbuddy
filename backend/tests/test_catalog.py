import pytest
from sqlmodel import Session, create_engine, select

from app.catalog import MIN_CANDIDATES_PER_SLOT, load_catalog
from app.db import init_db, sync_exercises
from app.models.catalog import ExerciseSpec
from app.models.tables import Exercise, ExerciseEquipment, ExerciseSlot, ExerciseStress


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


def test_catalog_loads(catalog):
    assert len(catalog.exercises) >= 150
    assert catalog.templates.rotation == ["A", "B", "C", "D"]


def test_month_is_24_training_days(catalog):
    t = catalog.templates
    assert len(t.training_weekdays) * t.weeks_per_month == 24
    assert "sun" not in t.training_weekdays


def test_default_strength_prescription_is_4x10_12(catalog):
    p = catalog.templates.prescriptions["strength"]
    assert (p.sets, p.reps) == (4, "10-12")


def test_every_template_slot_has_rotation_room(catalog):
    for day in catalog.templates.days.values():
        for block in day.blocks:
            for slot in block.slots:
                assert len(catalog.candidates(f"{block.block}.{slot}")) >= MIN_CANDIDATES_PER_SLOT


def test_high_stress_marks_contraindication(catalog):
    assert "lower_back" in catalog.exercises["deadlift"].contraindicated_for()
    assert catalog.exercises["goblet_squat"].contraindicated_for() == set()


def test_unknown_slot_is_rejected():
    with pytest.raises(ValueError, match="unknown slots"):
        ExerciseSpec(
            id="x", name="X", block="back", slots=["back.nope"], pattern="p", primary=["lats"],
            equipment=["bodyweight"], difficulty="beginner", cues=["c"], source_ids=["s"],
        )


def test_slot_must_include_own_block():
    with pytest.raises(ValueError, match="own block"):
        ExerciseSpec(
            id="x", name="X", block="back", slots=["legs.hinge"], pattern="p", primary=["lats"],
            equipment=["bodyweight"], difficulty="beginner", cues=["c"], source_ids=["s"],
        )


def test_sync_supports_sql_hard_filter(catalog):
    """The Day 2 hard filter as SQL: a slot, equipment the user has, level and joint limits."""
    engine = create_engine("sqlite://")
    init_db(engine)
    with Session(engine) as s:
        assert sync_exercises(s, catalog) == len(catalog.exercises)
        assert s.exec(select(ExerciseSlot)).first() is not None

        available = {"dumbbell", "bench", "bodyweight"}
        has_missing_equipment = (
            select(ExerciseEquipment.exercise_id)
            .where(ExerciseEquipment.equipment.not_in(available))
        )
        knee_high = (
            select(ExerciseStress.exercise_id)
            .where(ExerciseStress.joint == "knee", ExerciseStress.level_rank >= 2)
        )
        rows = s.exec(
            select(Exercise.id)
            .join(ExerciseSlot, ExerciseSlot.exercise_id == Exercise.id)
            .where(
                ExerciseSlot.slot == "legs.squat_variation",
                Exercise.difficulty_rank <= 0,
                Exercise.id.not_in(has_missing_equipment),
                Exercise.id.not_in(knee_high),
            )
        ).all()
    assert "db_sumo_squat" in rows
    assert "smith_sumo_squat" not in rows  # needs a Smith machine
    assert "bulgarian_split_squat" not in rows  # intermediate
