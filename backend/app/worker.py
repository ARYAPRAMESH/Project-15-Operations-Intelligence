import argparse
import json
import logging
from time import sleep

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import jobs
from app.db import engine

jobs.load_handlers()

logging.basicConfig(level=logging.INFO, format="%(message)s")


def tick():
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO p00_worker_heartbeat(worker_key, last_seen) VALUES ('main', now()) "
            "ON CONFLICT (worker_key) DO UPDATE SET last_seen=EXCLUDED.last_seen"
        ))
        # The P00 probe has no network calls. Claim and result commit together.
        job = connection.execute(text(
            "SELECT id FROM p00_job WHERE status='queued' AND kind='probe' "
            "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
        )).scalar_one_or_none()
        if job is not None:
            connection.execute(text(
                "UPDATE p00_job SET status='succeeded', completed_at=now() WHERE id=:id"
            ), {"id": job})
    if job:
        logging.info(json.dumps({"event": "probe_completed", "job_id": job}))
    # P02+: durable business jobs (intake commits, investigations, syncs) with lease/fence.
    jobs.drain(limit=20)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        try:
            tick()
        except SQLAlchemyError:
            logging.error(json.dumps({"event": "worker_database_unavailable"}))
            if args.once:
                return 1
        if args.once:
            return 0
        sleep(5)


if __name__ == "__main__":
    raise SystemExit(main())
