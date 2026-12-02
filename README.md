# GymBuddy

A RAG-based personal trainer. Enter your goal and body measurements, and GymBuddy builds a month of workouts, then adjusts the next month based on your progress.

> GymBuddy provides general fitness information for educational purposes. It does not provide medical advice.

## How it works

- **Rules decide structure.** A 4-day rotation (Back + Biceps, Shoulders + Abs, Chest + Triceps, Legs + Abs), 6 days a week, with 4×10–12 as the default.
- **RAG picks exercises.** Each slot in a day is filtered in SQL (equipment, level, joint limits), ranked by vector search, then chosen by Claude.
- **Code checks Claude.** Any exercise ID outside the candidate list is rejected.

See [docs/architecture.html](docs/architecture.html) for the diagrams.

## Run locally

Needs [uv](https://docs.astral.sh/uv/) and Node 24 (`nvm use`).

```bash
# Backend: validate data, load SQLite, start the API on :8000
uv run --project backend python scripts/ingest_data.py
cd backend && uv run uvicorn app.main:app --reload

# Frontend: on :5173, proxies /api to the backend
cd frontend && npm install && npm run dev
```

Tests: `cd backend && uv run pytest`

## Data

| File | What it holds |
|---|---|
| `data/exercises.json` | Exercise catalog: slots, muscles, equipment, difficulty, joint stress, cues |
| `data/day_templates.json` | A/B/C/D day templates, training weekdays, sets and reps |
| `data/sources.json` | Sources that exercises cite |

`scripts/ingest_data.py --check` validates all three without touching the database.
