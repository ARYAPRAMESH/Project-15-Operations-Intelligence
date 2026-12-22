"""Durable PostgreSQL job queue with leases and a monotonic fence (ADR-05).

claim() takes one runnable job with FOR UPDATE SKIP LOCKED, sets a lease and bumps
the fence. The handler runs and completion happens in the SAME transaction guarded
by `fence = :fence`; if the lease expired and another worker re-claimed the job, the
stale owner's completion updates zero rows and its whole transaction rolls back.
"""
import json
import logging
import os
import socket
import traceback
import uuid

from sqlalchemy import text

from app.db import engine

LEASE_SECONDS = int(os.getenv("JOB_LEASE_SECONDS", "60"))
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
HANDLERS = {}
log = logging.getLogger("operations.jobs")


class StaleFence(Exception):
    pass


def handler(kind):
    def register(fn):
        HANDLERS[kind] = fn
        return fn
    return register


def enqueue(conn, org_id, kind, input_ref, created_by=None, max_attempts=3):
    job_id = str(uuid.uuid4())
    conn.execute(text("""INSERT INTO job(id, org_id, kind, input_ref, created_by, max_attempts)
                         VALUES (:id, :o, :k, CAST(:i AS jsonb), :by, :m)"""),
                 {"id": job_id, "o": org_id, "k": kind, "i": json.dumps(input_ref), "by": created_by, "m": max_attempts})
    return job_id


def claim(conn, kinds=None, owner=None, lease_seconds=None):
    row = conn.execute(text("""
        SELECT id FROM job
        WHERE ((state = 'queued' AND not_before <= now()) OR (state = 'running' AND lease_until < now()))
          AND attempt < max_attempts AND (CAST(:kinds AS text[]) IS NULL OR kind = ANY(CAST(:kinds AS text[])))
        ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
    """), {"kinds": kinds}).scalar_one_or_none()
    if row is None:
        return None
    return conn.execute(text("""
        UPDATE job SET state = 'running', lease_owner = :owner, fence = fence + 1, attempt = attempt + 1,
               lease_until = now() + make_interval(secs => :lease)
        WHERE id = :id RETURNING id, org_id, kind, input_ref, fence, attempt, max_attempts, created_by
    """), {"id": row, "owner": owner or WORKER_ID, "lease": lease_seconds or LEASE_SECONDS}).mappings().one()


def complete(conn, job_id, fence, outcome):
    done = conn.execute(text("""UPDATE job SET state = 'succeeded', outcome = CAST(:o AS jsonb), finished_at = now(),
                                lease_until = NULL WHERE id = :id AND fence = :f AND state = 'running'"""),
                        {"id": job_id, "f": fence, "o": json.dumps(outcome, default=str)})
    if done.rowcount != 1:
        raise StaleFence(f"job {job_id} fence {fence} is no longer current")


def fail(job_id, fence, error, attempt, max_attempts):
    with engine.begin() as conn:
        conn.execute(text("""UPDATE job SET state = CASE WHEN :a >= max_attempts THEN 'failed' ELSE 'queued' END,
                             not_before = now() + make_interval(secs => 5 * :a), error = :e, lease_until = NULL,
                             finished_at = CASE WHEN :a >= max_attempts THEN now() END
                             WHERE id = :id AND fence = :f"""),
                     {"id": job_id, "f": fence, "e": error[:500], "a": attempt})


def run_one(kinds=None, owner=None):
    """Claim and execute one job. Returns the job id processed, or None."""
    with engine.begin() as conn:
        job = claim(conn, kinds, owner)
    if job is None:
        return None
    fn = HANDLERS.get(job["kind"])
    try:
        if fn is None:
            raise RuntimeError(f"no handler for {job['kind']}")
        with engine.begin() as conn:
            outcome = fn(conn, job)
            complete(conn, job["id"], job["fence"], outcome)
        log.info(json.dumps({"event": "job_succeeded", "job_id": str(job["id"]), "kind": job["kind"]}))
    except StaleFence:
        log.warning(json.dumps({"event": "job_stale_fence", "job_id": str(job["id"])}))
    except Exception as exc:  # recorded with redacted message; retried within policy
        log.error(json.dumps({"event": "job_failed", "job_id": str(job["id"]), "kind": job["kind"],
                              "error": type(exc).__name__}))
        fail(job["id"], job["fence"], f"{type(exc).__name__}: {exc}"[:500] if os.getenv("JOB_DEBUG") else type(exc).__name__,
             job["attempt"], job["max_attempts"])
        if os.getenv("JOB_DEBUG"):
            traceback.print_exc()
    return str(job["id"])


def drain(kinds=None, limit=50):
    """Process runnable jobs (used by tests and the worker loop)."""
    done = []
    for _ in range(limit):
        job = run_one(kinds)
        if job is None:
            break
        done.append(job)
    return done


def load_handlers():
    # Importing the modules registers their @handler functions.
    import app.modules  # noqa: F401
