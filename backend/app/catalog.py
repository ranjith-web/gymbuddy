"""Load and cross-check the data files in /data."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import TypeAdapter

from app.config import settings
from app.models.catalog import DayTemplates, Difficulty, ExerciseSpec, Source

# Each template slot needs at least this many candidates so the plan engine
# can rotate exercises between cycles, as the trainer's program does.
MIN_CANDIDATES_PER_SLOT = 3
MIN_BEGINNER_CANDIDATES_PER_SLOT = 2


@dataclass(frozen=True)
class Catalog:
    exercises: dict[str, ExerciseSpec]
    sources: dict[str, Source]
    templates: DayTemplates

    def candidates(self, slot: str) -> list[ExerciseSpec]:
        return [e for e in self.exercises.values() if slot in e.slots]


def _read(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_catalog(data_dir: Path | None = None) -> Catalog:
    data_dir = data_dir or settings.data_dir
    exercises = TypeAdapter(list[ExerciseSpec]).validate_python(_read(data_dir / "exercises.json"))
    sources = TypeAdapter(list[Source]).validate_python(_read(data_dir / "sources.json"))
    templates = DayTemplates.model_validate(_read(data_dir / "day_templates.json"))

    catalog = Catalog(
        exercises={e.id: e for e in exercises},
        sources={s.id: s for s in sources},
        templates=templates,
    )
    problems = check_catalog(catalog, raw_ids=[e.id for e in exercises])
    if problems:
        raise ValueError("Catalog check failed:\n  - " + "\n  - ".join(problems))
    return catalog


def check_catalog(catalog: Catalog, raw_ids: list[str]) -> list[str]:
    """Cross-file checks that a single Pydantic model can't express."""
    problems: list[str] = []

    seen: set[str] = set()
    for eid in raw_ids:
        if eid in seen:
            problems.append(f"duplicate exercise id '{eid}'")
        seen.add(eid)

    for e in catalog.exercises.values():
        for sid in e.source_ids:
            if sid not in catalog.sources:
                problems.append(f"{e.id}: unknown source '{sid}'")

    used_slots = {
        f"{b.block}.{slot}" for day in catalog.templates.days.values() for b in day.blocks for slot in b.slots
    }
    for slot in sorted(used_slots):
        cands = catalog.candidates(slot)
        beginners = [c for c in cands if c.difficulty == Difficulty.beginner]
        if len(cands) < MIN_CANDIDATES_PER_SLOT:
            problems.append(f"slot {slot}: {len(cands)} candidates, need {MIN_CANDIDATES_PER_SLOT}")
        if len(beginners) < MIN_BEGINNER_CANDIDATES_PER_SLOT:
            problems.append(
                f"slot {slot}: {len(beginners)} beginner candidates, need {MIN_BEGINNER_CANDIDATES_PER_SLOT}"
            )

    # A cardio block asks for the same slot several times; it needs enough
    # distinct exercises to fill it without repeats.
    for key, day in catalog.templates.days.items():
        for b in day.blocks:
            counts: dict[str, int] = defaultdict(int)
            for slot in b.slots:
                counts[slot] += 1
            for slot, n in counts.items():
                have = len(catalog.candidates(f"{b.block}.{slot}"))
                if have < n * 2:
                    problems.append(f"day {key}: {b.block}.{slot} used {n}x but only {have} candidates")

    return problems


@lru_cache
def get_catalog() -> Catalog:
    return load_catalog()
