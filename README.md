# Project 15 Operations Intelligence · P00 baseline v0.2.0

Next.js and TypeScript frontend, FastAPI API, PostgreSQL, SQLAlchemy and Alembic migrations, and a separate durable synthetic worker. This foundation is for local synthetic rehearsal. The PostgreSQL service has no exposed host port. API and Web bind to loopback in Compose. Do not use workplace tickets, live provider credentials or the demo database password outside this runtime.

## Run from the extracted archive

```sh
sha256sum -c SOURCE_MANIFEST.sha256
docker compose config --quiet
docker compose up --build -d
docker compose ps -a
python3 scripts/smoke.py
docker compose exec api python -m unittest discover -s tests -v
```

Open http://127.0.0.1:3000. The workspace fetches from FastAPI server-side. PostgreSQL has two example offerings and four synthetic work items; three are open. The database-backed probe completes exactly once and the worker heartbeat updates every five seconds. Migration and seed are completed by the migrate service before API and worker start. The HTTP health endpoints are http://127.0.0.1:8000/health/live and http://127.0.0.1:8000/health/ready.

Run the unittest command only on the local synthetic database. For a stop that preserves the local database, use docker compose down without deleting volumes. To rehearse a fresh start safely, use a distinct Compose project name and ensure host ports are available. Docker CLI and an engine are required for this path.

## Native development option

Use a dedicated PostgreSQL 17 database. Set PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD and OPS_MODE=local-synthetic explicitly. In backend create a Python 3.12 virtual environment, install requirements.lock.txt, run alembic upgrade head and python -m app.seed. Run python -m app.worker and uvicorn app.main:app on separate terminals. In web use Node 24, npm ci, npm run typecheck, npm run build and npm run start. Set OPS_API_ORIGIN to the local API URL for the server-side frontend.

## Handoff

The v2.0.0 documentation is the phase implementation authority after lead approval. P01 introduces organization and identity; P04 owns the agent; P09 owns read-only integration. P00 has no production deployment, live ticket upload or provider. See docs/BASELINE_VERIFICATION.md for the actual verification record and Set 04 for the acceptance evidence Arya must attach from the assigned repository.
