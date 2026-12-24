"""P07 carry-forward of the accepted controls (P01-FIND-001/002, P03-FIND-001) and small-group disclosure.

- Coverage, skills, dependencies, workload and export are read with workforce.read FOR the offering, even when an
  organization-level grant WITHOUT a workforce capability is combined with an offering-scoped grant that has it.
  Named detail additionally needs workforce.named FOR that offering.
- Support requests are listed, read and created with workforce.request FOR the offering; supervisor transitions
  need workforce.approve FOR it. An Idempotency-Key replays only the same requester's request.
- Aggregate-only viewers (leadership) cannot infer a suppressed small group from a derived label or from the
  CSV export, which carries the same aggregate as the API.
- Workload attributes each record to the offering in its as-of observation, and counts each roster assignment's
  hours once, however many skill rows share its shift.
"""
import csv
import io
import unittest
import uuid

from sqlalchemy import text

from app.db import engine
from tests.helpers import client, get, login, post

OUTSIDE_IDENTITY = ["Elif Kaya", "Femi Adeyemi", "Gus Halvorsen", "Jade Nwosu", "Milo Duarte", "Pia Jansen", "S-DV-2", "S-NW-1"]


class P07AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.manager, cls.leader = login("admin@demo"), login("manager@demo"), login("leader@demo")
        with engine.connect() as c:
            cls.names = dict(c.execute(text("""SELECT o.key, o.name FROM offering o JOIN organization g ON g.id = o.org_id
                                                WHERE g.key = 'demo'""")).all())
            cls.requests = dict(c.execute(text("SELECT idempotency_key, id::text FROM support_request")).all())

    def member(self, *grants):
        subject = f"p07-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "P07 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            self.assertEqual(post("/api/v1/admin/grants", self.admin,
                                  {"principal_id": r.json()["id"], "role": role, "scope_key": scope}).status_code, 201)
        return login(subject)

    def export_offerings(self, who):
        rows = list(csv.reader(io.StringIO(get("/api/v1/workforce/export.csv", who).text)))
        return {r[0] for r in rows[1:]}

    def test_reads_follow_workforce_read_scope(self):
        """Organization-wide data steward (no workforce capability) + offering lead on identity."""
        who = self.member(("data_steward", None), ("offering_lead", "identity"))
        cov = get("/api/v1/workforce/coverage", who).json()
        self.assertEqual({s["offering_key"] for s in cov["shifts"]}, {"identity"})
        self.assertEqual({s["offering_key"] for s in cov["summary"]}, {"identity"})
        skills = get("/api/v1/workforce/skills", who).json()
        self.assertEqual({r["offering_key"] for r in skills["matrix"]}, {"identity"})
        self.assertEqual({r["offering"] for r in skills["by_skill"]}, {self.names["identity"]})
        self.assertEqual({d["offering_key"] for d in get("/api/v1/workforce/dependencies", who).json()["items"]}, {"identity"})
        self.assertEqual({w["offering_key"] for w in get("/api/v1/workforce/workload", who).json()["items"]}, {"identity"})
        self.assertEqual(self.export_offerings(who), {self.names["identity"]})
        for path in ("/api/v1/workforce/coverage", "/api/v1/workforce/skills", "/api/v1/workforce/dependencies",
                     "/api/v1/workforce/export.csv", "/api/v1/workforce/support-requests"):
            body = get(path, who).text
            for n in OUTSIDE_IDENTITY:
                self.assertNotIn(n, body, path)

    def test_named_detail_follows_named_scope(self):
        """Leadership (aggregate, organization-wide) + offering lead on identity: names and shift detail for identity only."""
        who = self.member(("leadership", None), ("offering_lead", "identity"))
        for path in ("/api/v1/workforce/coverage", "/api/v1/workforce/skills", "/api/v1/workforce/dependencies", "/api/v1/workforce/export.csv"):
            body = get(path, who).text
            for n in OUTSIDE_IDENTITY:
                self.assertNotIn(n, body, path)
        cov = get("/api/v1/workforce/coverage", who).json()
        self.assertEqual({s["offering_key"] for s in cov.get("shifts", [])}, {"identity"})
        self.assertIn("Alex Moreno", get("/api/v1/workforce/skills", who).text)  # named grant for identity still works

    def test_requests_follow_request_and_approve_scope(self):
        dev, net = self.requests["seed-request-dev"], self.requests["seed-request-net"]
        reader = self.member(("data_steward", None), ("offering_lead", "identity"))
        listed = get("/api/v1/workforce/support-requests", reader).json()
        self.assertEqual({i["offering_key"] for i in listed["items"]}, set())
        self.assertEqual({s["offering_key"] for s in listed["staff"]}, {"identity"})
        self.assertEqual(get(f"/api/v1/workforce/support-requests/{dev}", reader).status_code, 404)
        made = client.post("/api/v1/workforce/support-requests", headers={**reader, "Idempotency-Key": uuid.uuid4().hex},
                           json={"offering": "developer", "kind": "mentoring", "reason": "Out-of-scope request must be refused"})
        self.assertEqual(made.status_code, 404, made.text)
        reused = client.post("/api/v1/workforce/support-requests", headers={**reader, "Idempotency-Key": "seed-request-dev"},
                             json={"offering": "identity", "kind": "mentoring", "reason": "Reusing another person's request key"})
        self.assertEqual(reused.status_code, 409, reused.text)  # a key replays only the same requester's own request
        # Supervisor authority in identity + requester in network: cannot approve the network request.
        approver = self.member(("operations_manager", "identity"), ("offering_lead", "network"))
        detail = get(f"/api/v1/workforce/support-requests/{net}", approver).json()
        self.assertNotIn("approved", detail["allowed"])
        r = post(f"/api/v1/workforce/support-requests/{net}/transitions", approver,
                 {"to": "approved", "reason": "not my offering", "expected_version": detail["request"]["version"]})
        self.assertEqual(r.status_code, 403, r.text)
        after = get(f"/api/v1/workforce/support-requests/{net}", self.manager).json()["request"]
        self.assertEqual((after["status"], after["version"]), ("requested", 1))

    def test_aggregate_view_does_not_infer_small_groups(self):
        deps = get("/api/v1/workforce/dependencies", self.leader).json()
        for d in deps["items"]:
            if d["valid_specialists"]["suppressed"]:
                self.assertNotIn(d["risk"], ("critical", "elevated", "resilient"), d)
        rows = list(csv.reader(io.StringIO(get("/api/v1/workforce/export.csv", self.leader).text)))
        api = get("/api/v1/workforce/coverage", self.leader).json()
        self.assertNotIn("shift_start", rows[0])
        self.assertEqual(len(rows) - 1, len(api["daily"]))  # the export carries the same aggregate as the API

    def test_workload_attribution_and_rostered_hours(self):
        def load():
            return {w["offering_key"]: w for w in get("/api/v1/workforce/workload", self.manager).json()["items"]}
        before = load()
        window = get("/api/v1/workforce/workload", self.manager).json()["window"]
        with engine.begin() as c:
            rec, original = c.execute(text("""
                SELECT r.id, r.offering_id FROM source_record r JOIN offering o ON o.id = r.offering_id
                JOIN record_observation ob ON ob.record_id = r.id AND ob.disposition = 'accepted'
                WHERE o.key = 'developer' AND CAST(ob.payload->>'opened_at' AS timestamptz) >= :a
                  AND CAST(ob.payload->>'opened_at' AS timestamptz) < :b LIMIT 1"""), {"a": window["start"], "b": window["end"]}).one()
            identity = c.execute(text("SELECT id FROM offering WHERE key = 'identity' AND org_id = (SELECT org_id FROM source_record WHERE id = :r)"),
                                 {"r": rec}).scalar_one()
            c.execute(text("UPDATE source_record SET offering_id = :i WHERE id = :r"), {"i": identity, "r": rec})
            dup = c.execute(text("""INSERT INTO coverage_shift(id, org_id, offering_id, skill_id, shift, required, declared_available, source_id)
                SELECT gen_random_uuid(), c.org_id, c.offering_id, (SELECT id FROM skill WHERE org_id = c.org_id AND key = 'network-specialist'),
                       c.shift, 1, NULL, c.source_id
                FROM coverage_shift c JOIN offering o ON o.id = c.offering_id
                WHERE o.key = 'developer' AND EXISTS (SELECT 1 FROM roster_assignment x WHERE x.offering_id = c.offering_id AND x.shift = c.shift)
                LIMIT 1 RETURNING id""")).scalar_one()
        try:
            after = load()
            self.assertEqual(after["developer"]["opened"], before["developer"]["opened"])  # as-of attribution
            self.assertEqual(after["identity"]["opened"], before["identity"]["opened"])
            self.assertEqual(after["developer"]["rostered_hours"], before["developer"]["rostered_hours"])  # counted once
        finally:
            with engine.begin() as c:
                c.execute(text("UPDATE source_record SET offering_id = :o WHERE id = :r"), {"o": original, "r": rec})
                c.execute(text("DELETE FROM coverage_shift WHERE id = :d"), {"d": dup})


if __name__ == "__main__":
    unittest.main()
