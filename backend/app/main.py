from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.api import plans, profile
from app.catalog import get_catalog
from app.db import init_db

DISCLAIMER = (
    "GymBuddy provides general fitness information for educational purposes. It does not provide "
    "medical advice or diagnose health conditions. Consult a qualified healthcare or fitness "
    "professional before beginning a new exercise program, especially if you have pain, an injury, "
    "or a medical condition."
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    get_catalog()  # fail fast on bad data files
    yield


app = FastAPI(title="GymBuddy API", version="0.1.0", lifespan=lifespan)
app.include_router(profile.router)
app.include_router(plans.router)


@app.get("/api/health")
def health() -> dict:
    catalog = get_catalog()
    return {"status": "ok", "exercises": len(catalog.exercises), "disclaimer": DISCLAIMER}


@app.get("/api/templates")
def templates():
    return get_catalog().templates


@app.get("/api/exercises")
def list_exercises(block: str | None = None, slot: str | None = None):
    items = get_catalog().exercises.values()
    if block:
        items = [e for e in items if e.block == block]
    if slot:
        items = [e for e in items if slot in e.slots]
    return list(items)


@app.get("/api/exercises/{exercise_id}")
def get_exercise(exercise_id: str):
    ex = get_catalog().exercises.get(exercise_id)
    if ex is None:
        raise HTTPException(404, f"No exercise with id '{exercise_id}'")
    return ex
