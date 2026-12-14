"""Validate the data files, load the exercise catalog into SQLite and build the vector index.

Usage (from the repo root):
    uv run --project backend python scripts/ingest_data.py           # validate + load
    uv run --project backend python scripts/ingest_data.py --check   # validate only
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlmodel import Session  # noqa: E402

from app.catalog import load_catalog  # noqa: E402
from app.db import engine, init_db, sync_exercises  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validate only, don't write to the database")
    args = parser.parse_args()

    try:
        catalog = load_catalog()
    except ValueError as err:  # pydantic.ValidationError is a ValueError
        print(err)
        return 1

    by_block = Counter(e.block for e in catalog.exercises.values())
    print(f"OK: {len(catalog.exercises)} exercises, {len(catalog.templates.days)} day templates")
    print("   " + ", ".join(f"{b} {n}" for b, n in sorted(by_block.items())))

    if not args.check:
        init_db()
        with Session(engine) as session:
            n = sync_exercises(session, catalog)
        print(f"Loaded {n} exercises into {engine.url}")

        from app.config import settings
        from app.rag.index import build_index

        print(f"Embedding exercises with {settings.embedding_model} (first run downloads the model)…")
        n = build_index(catalog)
        print(f"Indexed {n} exercises in {settings.chroma_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
