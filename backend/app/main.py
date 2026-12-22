import json
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core import EXPECTED_REVISION, ApiError, error_response
from app.db import engine
from app.modules import ROUTERS

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("operations")
app = FastAPI(title="Operations Intelligence", version="1.0.0")
app.add_exception_handler(ApiError, error_response)
for _router in ROUTERS:
    app.include_router(_router)


@app.exception_handler(SQLAlchemyError)
def database_error(request, exc):
    log.error(json.dumps({"event": "database_error", "correlation_id": getattr(request.state, "correlation_id", None),
                          "type": type(exc).__name__}))
    return JSONResponse({"error": {"code": "DATABASE_UNAVAILABLE", "message": "The database is unavailable.",
                                   "correlation_id": getattr(request.state, "correlation_id", None)}},
                        status_code=503)


@app.middleware("http")
async def correlation(request, call_next):
    identifier = str(uuid4())
    request.state.correlation_id = identifier
    started = perf_counter()
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = identifier
    response.headers["Cache-Control"] = "no-store"
    route = request.scope.get("route")
    log.info(json.dumps({"event": "http_request", "correlation_id": identifier,
                         "route": getattr(route, "path", "unmatched"),
                         "status": response.status_code,
                         "elapsed_ms": round((perf_counter() - started) * 1000)}))
    return response


@app.get("/health/live")
def live():
    return {"status": "alive"}


@app.get("/health/ready")
def ready():
    try:
        with engine.connect() as connection:
            revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
        if revision == EXPECTED_REVISION:
            return {"status": "ready", "schema_revision": revision}
    except SQLAlchemyError:
        pass
    return JSONResponse({"status": "unavailable", "code": "SCHEMA_OR_DATABASE_UNAVAILABLE"}, status_code=503)


@app.get("/api/v1/foundation/summary")
def summary():
    try:
        with engine.connect() as connection:
            offerings = connection.execute(text(
                "SELECT o.name, count(w.id)::int AS total, "
                "count(w.id) FILTER (WHERE w.state='open')::int AS open "
                "FROM p00_offering o LEFT JOIN p00_work_item w ON w.offering_id=o.id "
                "GROUP BY o.id, o.name ORDER BY o.name"
            )).mappings()
            rows = [dict(row) for row in offerings]
            worker = connection.execute(text(
                "SELECT last_seen, (now() - last_seen) < interval '30 seconds' AS recent "
                "FROM p00_worker_heartbeat WHERE worker_key='main'"
            )).mappings().one_or_none()
            jobs = connection.execute(text(
                "SELECT status, count(*)::int AS count FROM p00_job GROUP BY status"
            )).mappings()
            return {"mode": "local-synthetic", "offerings": rows,
                    "worker": {"state": "waiting" if worker is None else ("active" if worker["recent"] else "stale"),
                               "last_seen": worker["last_seen"].isoformat() if worker else None},
                    "jobs": {row["status"]: row["count"] for row in jobs}}
    except SQLAlchemyError:
        return JSONResponse({"error": {"code": "DATABASE_UNAVAILABLE"}}, status_code=503)
