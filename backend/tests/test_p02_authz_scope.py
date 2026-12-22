"""P02 carry-forward of the accepted P01 authorization foundation (P01-FIND-001 / P01-FIND-002).

- Intake profiles and batches are organization-level: an offering-scoped data steward is refused.
- Record explorers and work-item history honour the scope of the records.read grant, even when another
  organization-level grant (without records.read) is combined with it.
- Data-quality aggregates for an offering-scoped reader cover only that reader's offerings; organization-wide
  batch, orphan and coverage aggregates need organization-level quality.read.
- The background commit worker re-checks the requester's organization-level authority when it runs.
"""
import io
import unittest
import uuid

from sqlalchemy import text

from app import jobs
from app.db import engine
from tests.helpers import client, get, login, post, put

HEADER = "organization,instance,record_type,source_id,offering,opened_at,source_updated_at,status,resolver,priority,title\n"


class P02AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin = login("admin@demo")
        cls.steward = login("steward@demo")
        cls.profile = next(p["id"] for p in get("/api/v1/intake/profiles", cls.steward).json()["items"]
                           if p["record_type"] == "work_item")

    def member(self, *grants):
        subject = f"p02-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "P02 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            self.assertEqual(post("/api/v1/admin/grants", self.admin,
                                  {"principal_id": r.json()["id"], "role": role, "scope_key": scope}).status_code, 201)
        return login(subject), subject, r.json()["id"]

    def upload(self, headers, source_id):
        row = f"demo,synthetic,incident,{source_id},identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,identity,P2,Authz\n"
        return client.post("/api/v1/intake/batches", headers=headers, data={"profile_id": self.profile,
                           "cutoff": "2026-12-15T23:00:00Z"}, files={"file": ("authz.csv", io.BytesIO((HEADER + row).encode()), "text/csv")})

    def test_offering_scoped_steward_cannot_use_organization_intake(self):
        who, _, _ = self.member(("data_steward", "identity"))
        self.assertEqual(get("/api/v1/intake/profiles", who).status_code, 403)
        self.assertEqual(get("/api/v1/intake/batches", who).status_code, 403)
        self.assertEqual(self.upload(who, f"AZ{uuid.uuid4().hex[:6]}").status_code, 403)
        self.assertNotIn("intake.manage", get("/api/v1/session", who).json()["org_capabilities"])
        # The organization-level steward keeps intake.
        self.assertEqual(get("/api/v1/intake/profiles", self.steward).status_code, 200)

    def test_records_follow_records_read_scope_when_grants_combine(self):
        """Org-wide leadership (no records.read) + offering lead on identity: records only for identity."""
        who, _, _ = self.member(("leadership", None), ("offering_lead", "identity"))
        mine_page = get("/api/v1/incidents", who, limit="200").json()
        items = mine_page["items"]
        self.assertTrue(items)
        self.assertEqual({i["offering_key"] for i in items}, {"identity"})
        all_page = get("/api/v1/incidents", self.steward, limit="200").json()
        with engine.connect() as c:
            ident = str(c.execute(text("SELECT id FROM offering WHERE key='identity' AND org_id=(SELECT id FROM organization WHERE key='demo')")).scalar_one())
            foreign = c.execute(text("SELECT id FROM source_record WHERE org_id=(SELECT id FROM organization WHERE key='demo') "
                                     "AND offering_id <> :i LIMIT 1"), {"i": ident}).scalar_one()
            mine = c.execute(text("SELECT id FROM source_record WHERE offering_id = :i LIMIT 1"), {"i": ident}).scalar_one()
        self.assertGreater(all_page["total"], mine_page["total"])
        self.assertEqual(get(f"/api/v1/work-items/{foreign}/history", who).status_code, 404)
        self.assertEqual(get(f"/api/v1/work-items/{mine}/history", who).status_code, 200)

    def test_quality_aggregates_follow_quality_read_scope(self):
        who, _, _ = self.member(("operations_manager", "identity"))
        scoped = get("/api/v1/intake/reconciliation", who).json()
        org = get("/api/v1/intake/reconciliation", self.steward).json()
        self.assertEqual((scoped["scope"], org["scope"]), ("offering", "organization"))
        self.assertEqual((scoped["batches"], scoped["event_coverage"], scoped["quality"]["orphan_events"]), ([], [], None))
        self.assertTrue(org["batches"])
        with engine.connect() as c:
            n = c.execute(text("SELECT count(*) FROM source_record r JOIN offering f ON f.id = r.offering_id "
                               "WHERE f.key = 'identity' AND f.org_id = (SELECT id FROM organization WHERE key='demo')")).scalar_one()
        self.assertEqual(scoped["quality"]["records"], n)
        self.assertGreater(org["quality"]["records"], n)
        self.assertTrue(all(cf["offering"] in (None, "Identity Access") for cf in scoped["conflicts"]))

    def test_worker_rechecks_requester_authority(self):
        """A grant revoked after the commit was queued stops the background commit."""
        who, subject, pid = self.member(("data_steward", None))
        staged = self.upload(who, f"AZ{uuid.uuid4().hex[:6]}")
        self.assertEqual(staged.status_code, 201, staged.text)
        bid = staged.json()["id"]
        queued = client.post(f"/api/v1/intake/batches/{bid}/commit", json={"preview_version": 1},
                             headers={**who, "Idempotency-Key": str(uuid.uuid4())})
        self.assertEqual(queued.status_code, 202, queued.text)
        grant = next(g for m in get("/api/v1/admin/memberships", self.admin).json()["items"] if m["subject"] == subject
                     for g in m["grants"])
        self.assertEqual(put(f"/api/v1/admin/grants/{grant['id']}", self.admin,
                             {"action": "revoke", "expected_version": grant["version"]}).status_code, 200)
        jobs.drain(["intake_commit"])
        self.assertEqual(get(f"/api/v1/intake/batches/{bid}", self.steward).json()["batch"]["state"], "staged")
        with engine.connect() as c:
            job = c.execute(text("SELECT state, error FROM job WHERE input_ref->>'batch_id' = :b"), {"b": bid}).mappings().one()
            denied = c.execute(text("SELECT count(*) FROM audit_event WHERE target_id = :b AND action = 'intake.batch.commit' "
                                    "AND result = 'denied'"), {"b": bid}).scalar_one()
        self.assertEqual(job["state"], "failed")  # not retried: the denial is not transient
        self.assertIn("CommitNotAuthorized", job["error"])
        self.assertGreaterEqual(denied, 1)
        # An authorized requester's commit still succeeds.
        ok = self.upload(self.steward, f"AZ{uuid.uuid4().hex[:6]}")
        self.assertEqual(client.post(f"/api/v1/intake/batches/{ok.json()['id']}/commit", json={"preview_version": 1},
                                     headers={**self.steward, "Idempotency-Key": str(uuid.uuid4())}).status_code, 202)
        jobs.drain(["intake_commit"])
        self.assertEqual(get(f"/api/v1/intake/batches/{ok.json()['id']}", self.steward).json()["batch"]["state"], "committed")


if __name__ == "__main__":
    unittest.main()
