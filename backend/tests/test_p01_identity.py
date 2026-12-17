"""P01 acceptance checks: P01-F01, P01-S01, P01-S02, P01-I01 (+ session/RBAC regressions)."""
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import engine
from tests.helpers import get, login, post, put


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class P01Identity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin = login("admin@demo")
        cls.other_admin = login("admin@other", "other")
        cls.lead = login("lead.identity@demo")
        # A fresh offering per run keeps the test independent of other runs.
        cls.key = f"p01-{uuid.uuid4().hex[:8]}"
        r = post("/api/v1/offerings", cls.admin, {"key": cls.key, "name": "P01 Test Offering", "owner_team": "service-desk",
                                                  "criticality": "high", "effective_at": "2026-01-01T00:00:00Z"})
        assert r.status_code == 201, r.text

    def test_session_is_server_derived(self):
        s = get("/api/v1/session", self.admin).json()
        self.assertEqual(s["organization"]["key"], "demo")
        self.assertIn("admin.manage", s["capabilities"])
        self.assertEqual(get("/api/v1/session").status_code, 401)
        self.assertEqual(get("/api/v1/session", {"Authorization": "Bearer forged"}).status_code, 401)

    def test_f01_future_dated_transfer_resolves_correct_owner(self):
        """P01-F01: earlier and current queries resolve the correct effective owner."""
        future = datetime.now(timezone.utc) + timedelta(days=30)
        version = get(f"/api/v1/offerings/{self.key}", self.admin).json()["offering"]["ownership_version"]
        r = put(f"/api/v1/offerings/{self.key}/ownership", self.admin,
                {"owner_team": "identity", "effective_at": iso(future), "expected_version": version})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["correlation_id"])
        now_owner = get(f"/api/v1/offerings/{self.key}", self.admin).json()["owner"]["owner_team"]
        later_owner = get(f"/api/v1/offerings/{self.key}", self.admin,
                          as_of=iso(future + timedelta(days=1))).json()["owner"]["owner_team"]
        earlier_owner = get(f"/api/v1/offerings/{self.key}", self.admin, as_of="2026-02-01T00:00:00Z").json()["owner"]["owner_team"]
        self.assertEqual((earlier_owner, now_owner, later_owner), ("service-desk", "service-desk", "identity"))
        history = get(f"/api/v1/offerings/{self.key}/history", self.admin).json()["ownership"]
        self.assertEqual(len(history), 2)
        # Stale version and overlap are refused with 409.
        stale = put(f"/api/v1/offerings/{self.key}/ownership", self.admin,
                    {"owner_team": "developer", "effective_at": iso(future + timedelta(days=5)), "expected_version": version})
        self.assertEqual(stale.status_code, 409)
        overlap = put(f"/api/v1/offerings/{self.key}/ownership", self.admin,
                      {"owner_team": "developer", "effective_at": iso(future - timedelta(days=5)),
                       "expected_version": version + 1})
        self.assertEqual(overlap.status_code, 409)
        self.assertEqual(overlap.json()["error"]["code"], "OVERLAPPING_PERIOD")
        events = get("/api/v1/audit/events", self.admin, action="offering.ownership").json()["items"]
        self.assertTrue(any(e["correlation_id"] == r.json()["correlation_id"] for e in events))

    def test_s01_no_cross_org_leak(self):
        """P01-S01: another organization's offering, grant and audit are not disclosed."""
        demo_offering = get("/api/v1/offerings/developer", self.admin).json()["offering"]["id"]
        demo_grants = get("/api/v1/admin/memberships", self.admin).json()["items"][0]["grants"]
        self.assertEqual(get("/api/v1/offerings/developer", self.other_admin).status_code, 404)
        foreign_ids = [o["key"] for o in get("/api/v1/offerings", self.other_admin).json()["items"]]
        self.assertEqual(foreign_ids, ["identity"])  # their own identity offering only
        self.assertNotEqual(get("/api/v1/offerings/identity", self.other_admin).json()["offering"]["id"],
                            get("/api/v1/offerings/identity", self.admin).json()["offering"]["id"])
        r = put(f"/api/v1/admin/grants/{demo_grants[0]['id']}", self.other_admin, {"action": "revoke", "expected_version": 1})
        self.assertEqual(r.status_code, 404)
        audit = get("/api/v1/audit/events", self.other_admin, limit="200").json()["items"]
        self.assertFalse(any(e["target_id"] == demo_offering for e in audit))
        denied = get("/api/v1/audit/events", self.other_admin, action="offering.read").json()["items"]
        self.assertTrue(any(e["result"].startswith("denied") for e in denied))

    def test_s02_revoked_grant_denies_next_request(self):
        """P01-S02: revoke before refresh -> next server request denied even with a stale UI."""
        subject = f"temp-{uuid.uuid4().hex[:6]}@demo"
        created = post("/api/v1/admin/memberships", self.admin,
                       {"subject": subject, "display_name": "Temporary Analyst", "role": "offering_lead", "scope_key": "developer"})
        self.assertEqual(created.status_code, 201, created.text)
        temp = login(subject)
        self.assertEqual(get("/api/v1/offerings/developer", temp).status_code, 200)
        self.assertEqual(get("/api/v1/offerings/identity", temp).status_code, 404)  # outside grant scope
        grant = next(g for m in get("/api/v1/admin/memberships", self.admin).json()["items"] if m["subject"] == subject
                     for g in m["grants"])
        revoke = put(f"/api/v1/admin/grants/{grant['id']}", self.admin, {"action": "revoke", "expected_version": grant["version"]})
        self.assertEqual(revoke.status_code, 200, revoke.text)
        self.assertEqual(get("/api/v1/offerings/developer", temp).status_code, 403)  # no grant -> no capability
        again = put(f"/api/v1/admin/grants/{grant['id']}", self.admin, {"action": "revoke", "expected_version": grant["version"]})
        self.assertEqual(again.status_code, 409)

    def test_rbac_lead_cannot_manage_registry(self):
        self.assertEqual(post("/api/v1/teams", self.lead, {"key": "x", "name": "x", "kind": "resolver"}).status_code, 403)
        self.assertEqual(get("/api/v1/admin/memberships", self.lead).status_code, 403)
        visible = [o["key"] for o in get("/api/v1/offerings", self.lead).json()["items"]]
        self.assertEqual(visible, ["identity"])

    def test_contract_owner_team_id(self):
        """Contract (Set 02 API examples): ownership accepts owner_team_id; a foreign team id is rejected with no write."""
        r = post("/api/v1/offerings", self.admin, {"key": "contract-check", "name": "Contract Check", "owner_team": "identity",
                                                    "criticality": "low", "effective_at": "2026-01-01T00:00:00Z"})
        self.assertEqual(r.status_code, 201, r.text)
        with engine.connect() as conn:
            own, foreign, org = conn.execute(text("""SELECT (SELECT t.id FROM team t JOIN organization o ON o.id=t.org_id WHERE o.key='demo' AND t.key='developer'),
                (SELECT t.id FROM team t JOIN organization o ON o.id=t.org_id WHERE o.key='other' LIMIT 1),
                (SELECT id FROM organization WHERE key='demo')""")).one()
            versions = lambda: conn.execute(text("SELECT count(*) FROM offering_version v JOIN offering f ON f.id=v.offering_id "  # noqa: E731
                                                 "WHERE f.key='contract-check' AND f.org_id=:o"), {"o": org}).scalar_one()
            before = versions()
        ver = get("/api/v1/offerings/contract-check", self.admin).json()["offering"]["ownership_version"]
        bad = put("/api/v1/offerings/contract-check/ownership", self.admin,
                  {"owner_team_id": str(foreign), "effective_at": "2026-06-01T00:00:00Z", "expected_version": ver})
        self.assertEqual((bad.status_code, bad.json()["error"]["code"]), (422, "UNKNOWN_TEAM"))
        ok = put("/api/v1/offerings/contract-check/ownership", self.admin,
                 {"owner_team_id": str(own), "effective_at": "2026-06-01T00:00:00Z", "expected_version": ver})
        self.assertEqual(ok.status_code, 200, ok.text)
        with engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT count(*) FROM offering_version v JOIN offering f ON f.id=v.offering_id "
                                               "WHERE f.key='contract-check' AND f.org_id=:o"), {"o": org}).scalar_one(), before + 1)
        owner = get("/api/v1/offerings/contract-check", self.admin, as_of="2026-07-01T00:00:00Z").json()["owner"]["owner_team"]
        earlier = get("/api/v1/offerings/contract-check", self.admin, as_of="2026-03-01T00:00:00Z").json()["owner"]["owner_team"]
        self.assertEqual((earlier, owner), ("identity", "developer"))

    def test_i01_constraints_reject_overlap_and_cross_org(self):
        """P01-I01: overlapping ownership or a cross-org resolver edge is rejected with no partial write."""
        with engine.connect() as conn:
            ids = conn.execute(text("""
                SELECT o.id AS offering, o.org_id, (SELECT id FROM team WHERE org_id <> o.org_id LIMIT 1) AS foreign_team,
                       (SELECT id FROM team WHERE org_id = o.org_id LIMIT 1) AS own_team,
                       (SELECT count(*) FROM resolver_relation) AS rr, (SELECT count(*) FROM offering_version) AS ov
                FROM offering o WHERE o.key = :k"""), {"k": self.key}).mappings().one()
        with self.assertRaises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO resolver_relation(id, org_id, offering_id, resolver_team_id, valid) "
                                  "VALUES (gen_random_uuid(), :o, :f, :t, tstzrange(now(), NULL))"),
                             {"o": ids["org_id"], "f": ids["offering"], "t": ids["foreign_team"]})
        with self.assertRaises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO offering_version(id, org_id, offering_id, owner_team_id, criticality, valid) "
                                  "VALUES (gen_random_uuid(), :o, :f, :t, 'low', tstzrange('2026-03-01', '2026-04-01'))"),
                             {"o": ids["org_id"], "f": ids["offering"], "t": ids["own_team"]})
        api = post(f"/api/v1/offerings/{self.key}/resolver-relations", self.admin, {"resolver_team": "other-resolver"})
        self.assertEqual(api.status_code, 422)  # foreign team key is unknown inside this organization
        first = post(f"/api/v1/offerings/{self.key}/resolver-relations", self.admin,
                     {"resolver_team": "shared", "effective_from": "2026-02-01T00:00:00Z"})
        dup = post(f"/api/v1/offerings/{self.key}/resolver-relations", self.admin,
                   {"resolver_team": "shared", "effective_from": "2026-03-01T00:00:00Z"})
        self.assertEqual((first.status_code, dup.status_code), (201, 409))
        with engine.connect() as conn:
            after = conn.execute(text("SELECT (SELECT count(*) FROM resolver_relation) AS rr, "
                                      "(SELECT count(*) FROM offering_version) AS ov")).mappings().one()
        self.assertEqual((after["rr"], after["ov"]), (ids["rr"] + 1, ids["ov"]))  # only the valid relation persisted

    def test_audit_is_append_only(self):
        with self.assertRaises(Exception):
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM audit_event"))


if __name__ == "__main__":
    unittest.main()
