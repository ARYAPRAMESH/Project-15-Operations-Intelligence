"""Run against an isolated, migrated, local synthetic PostgreSQL database."""
import unittest
from datetime import UTC, datetime

from sqlalchemy import text

from app.core import EXPECTED_REVISION
from app.db import engine
from app.main import ready, summary
from app.seed import seed
from app.worker import tick


class FoundationTest(unittest.TestCase):
    def test_migration_is_ready_and_seed_replays(self):
        self.assertEqual(ready()["schema_revision"], EXPECTED_REVISION)
        seed()
        seed()
        data = summary()
        self.assertEqual(len(data["offerings"]), 2)
        self.assertEqual(sum(x["total"] for x in data["offerings"]), 4)
        self.assertEqual(sum(x["open"] for x in data["offerings"]), 3)

    def test_probe_completes_once_and_remains_completed(self):
        seed()
        tick()
        with engine.connect() as connection:
            original = connection.execute(text(
                "SELECT completed_at FROM p00_job WHERE id='p00-probe'"
            )).scalar_one()
        tick()
        seed()
        data = summary()
        self.assertEqual(data["jobs"], {"succeeded": 1})
        self.assertEqual(data["worker"]["state"], "active")
        self.assertLess((datetime.now(UTC) - datetime.fromisoformat(data["worker"]["last_seen"])).total_seconds(), 30)
        with engine.connect() as connection:
            self.assertEqual(original, connection.execute(text(
                "SELECT completed_at FROM p00_job WHERE id='p00-probe'"
            )).scalar_one())
