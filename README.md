# GymBuddy

A RAG-based personal trainer. Enter your goal and body measurements, and GymBuddy builds a month of workouts, then adjusts the next month based on your progress.

> GymBuddy provides general fitness information for educational purposes. It does not provide medical advice.

## How it works

- **Rules decide structure.** A 4-day rotation (Back + Biceps, Shoulders + Abs, Chest + Triceps, Legs + Abs), 6 days a week, with 4×10–12 as the default.
- **RAG picks exercises.** Each slot is filtered in SQL (equipment, level, joint limits) and ranked by vector search (Chroma + bge-small, all local).
- **Rules order the rotation (free, default).** Equipment alternates between cycles, easier variations come first, last month's picks go last, and each pick gets a reason written from its data.
- **Claude is optional (paid).** With `GYMBUDDY_USE_CLAUDE=true` and an API key, Claude orders the rotation instead (one request per month), and code drops any ID outside the slot's candidate list. If the call fails, the rules take over.

See [docs/architecture.html](docs/architecture.html) for the diagrams.

## Run locally

Needs [uv](https://docs.astral.sh/uv/) and Node 24 (`nvm use`).

```bash
# Backend: validate data, load SQLite, build the vector index, start the API on :8000
cp .env.example .env   # Claude is off by default; an API key is optional
uv run --project backend python scripts/ingest_data.py
cd backend && uv run uvicorn app.main:app --reload

# Frontend: on :5173, proxies /api to the backend
cd frontend && npm install && npm run dev
```

Tests: `cd backend && uv run pytest`

## Browse the database

All app data lives in `gymbuddy.db` (SQLite) in the repo root. To look through it in the browser, run this from the repo root:

```bash
uvx datasette gymbuddy.db --port 8001
```

Then open http://localhost:8001. It lists every table with its row count; click one to filter, sort or run SQL. `uvx` runs Datasette without installing it permanently. Stop it with `Ctrl+C`.

| Table | What it holds |
|---|---|
| `user`, `measurement` | Profiles and body measurements |
| `plan`, `workout`, `workoutexercise` | Generated months, their days, and each day's exercises |
| `exercise`, `exerciseslot`, `exerciseequipment`, `exercisestress` | The catalog, rebuilt by `scripts/ingest_data.py` |

## Data

| File | What it holds |
|---|---|
| `data/exercises.json` | Exercise catalog: slots, muscles, equipment, difficulty, joint stress, cues |
| `data/day_templates.json` | A/B/C/D day templates, training weekdays, sets and reps |
| `data/sources.json` | Sources that exercises cite |

`scripts/ingest_data.py --check` validates all three without touching the database.
