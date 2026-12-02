from collections.abc import Iterator

from sqlmodel import Session, SQLModel, create_engine, delete

from app.catalog import Catalog
from app.config import settings
from app.models import tables  # noqa: F401  (registers tables on SQLModel.metadata)
from app.models.tables import Exercise, ExerciseEquipment, ExerciseSlot, ExerciseStress

engine = create_engine(settings.db_url, connect_args={"check_same_thread": False})


def init_db(eng=engine) -> None:
    SQLModel.metadata.create_all(eng)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def sync_exercises(session: Session, catalog: Catalog) -> int:
    """Replace the exercise tables with the current catalog. Returns the row count."""
    for model in (ExerciseSlot, ExerciseEquipment, ExerciseStress):
        session.exec(delete(model))
    # Keep Exercise rows that workouts reference; upsert by primary key.
    for spec in catalog.exercises.values():
        session.merge(
            Exercise(
                id=spec.id,
                name=spec.name,
                block=spec.block,
                difficulty_rank=spec.difficulty.rank,
                impact_rank=spec.impact.rank,
                measure=spec.measure,
                spec=spec.model_dump(mode="json"),
            )
        )
        session.add_all(ExerciseSlot(exercise_id=spec.id, slot=s) for s in spec.slots)
        session.add_all(ExerciseEquipment(exercise_id=spec.id, equipment=eq) for eq in spec.equipment)
        session.add_all(
            ExerciseStress(exercise_id=spec.id, joint=j, level_rank=lvl.rank) for j, lvl in spec.stress.items()
        )
    session.commit()
    return len(catalog.exercises)
