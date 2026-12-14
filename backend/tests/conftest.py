import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from app.catalog import get_catalog
from app.db import get_session, init_db, sync_exercises
from app.api.plans import get_ranker
from app.main import app
from app.planning.selector import get_selector


@pytest.fixture
def engine():
    """In-memory DB with the exercise catalog loaded, so tests never touch gymbuddy.db."""
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(eng)
    with Session(eng) as s:
        sync_exercises(s, get_catalog())
    return eng


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture
def client(engine):
    def session_override():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = session_override
    # No vector index or Claude in tests unless a test opts in.
    app.dependency_overrides[get_ranker] = lambda: None
    app.dependency_overrides[get_selector] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()
