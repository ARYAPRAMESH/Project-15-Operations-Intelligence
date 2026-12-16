"""P07 acceptance checks: P07-F01, P07-F02, P07-S01, P07-I01, P07-U01."""
import unittest
import uuid

from sqlalchemy import text

from app.db import engine
from tests.helpers import client, get, login, post, put

DAY = {"start": "2026-11-27T00:00:00Z", "end": "2026-11-28T00:00:00Z"}
NAMES = ["Alex Moreno", "Elif Kaya", "Femi Adeyemi", "Gus Halvorsen", "Jade Nwosu"]


def shift(rows, offering, hour="08:00"):
    return next(s for s in rows if s["offering_key"] == offering and s["start"][11:16] == hour)


class P07Workforce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager, cls.dev_lead, cls.id_lead = login("manager@demo"), login("lead.developer@demo"), login("lead.identity@demo")
        cls.leader, cls.admin, cls.auditor, cls.other = login("leader@demo"), login("admin@demo"), login("auditor@demo"), login("manager@other", "other")

    def test_f01_staffed_and_uncovered_windows(self):
        rows = get("/api/v1/workforce/coverage", self.manager, **DAY).json()["shifts"]
        ok, gap = shift(rows, "identity"), shift(rows, "developer")
        self.assertEqual((ok["required"], ok["available"], ok["gap"], ok["status"], ok["provenance"]), (1, 1, 0, "covered", "supplied_fixture"))
        self.assertEqual((gap["required"], gap["available"], gap["gap"], gap["status"], gap["provenance"]), (1, 0, 1, "gap", "supplied_fixture"))
        self.assertFalse(ok["declared_mismatch"] or gap["declared_mismatch"])  # derived evidence agrees with the supplied fixture
        self.assertEqual(gap["staff"], [{"name": "Femi Adeyemi", "ref": "S-DV-2", "counts": False, "excluded_reason": "skill expired 2026-11-20"}])
        erp_eve = shift(rows, "erp", "16:00")
        self.assertEqual((erp_eve["required"], erp_eve["available"], erp_eve["status"]), (2, 1, "gap"))

    def test_f02_missing_roster_and_expired_skill(self):
        weekend = get("/api/v1/workforce/coverage", self.manager, offering="network", start="2026-11-28T00:00:00Z", end="2026-11-30T00:00:00Z").json()["shifts"]
        self.assertTrue(weekend and all((s["status"], s["available"], s["gap"]) == ("unknown", None, None) for s in weekend))
        self.assertIn("Network Connectivity", [w["offering"] for w in get("/api/v1/workforce/workload", self.manager).json()["items"] if w["unrostered_shifts"]])
        # Expire Elif's skill mid-week: shifts she covers after that adjust to the valid evidence.
        before = get("/api/v1/workforce/coverage", self.manager, offering="developer").json()["summary"][0]
        with engine.begin() as conn:
            conn.execute(text("""UPDATE member_skill SET valid = tstzrange(lower(valid), '2026-11-25T00:00:00Z', '[)')
                                 WHERE staff_id = (SELECT id FROM staff_member WHERE ref = 'S-DV-1')"""))
        try:
            after = get("/api/v1/workforce/coverage", self.manager, offering="developer").json()
            self.assertGreater(after["summary"][0]["gap"], before["gap"])
            late = [s for s in after["shifts"] if s["start"] >= "2026-11-25"]
            self.assertTrue(all(s["available"] == 0 for s in late))
            dep = next(d for d in get("/api/v1/workforce/dependencies", self.manager).json()["items"] if d["offering_key"] == "developer")
            self.assertEqual((dep["risk"], dep["valid_specialists"]["value"]), ("critical", 0))
        finally:
            with engine.begin() as conn:
                conn.execute(text("UPDATE member_skill SET valid = tstzrange(lower(valid), NULL, '[)') WHERE staff_id = (SELECT id FROM staff_member WHERE ref = 'S-DV-1')"))

    def test_s01_no_names_for_leadership_or_indirect_export(self):
        for path in ("/api/v1/workforce/coverage", "/api/v1/workforce/skills", "/api/v1/workforce/dependencies", "/api/v1/workforce/workload",
                     "/api/v1/workforce/export.csv"):
            body = get(path, self.leader)
            self.assertEqual(body.status_code, 200, path)
            for n in NAMES + ["S-DV-2", "S-ID-1"]:
                self.assertNotIn(n, body.text, path)
        cov = get("/api/v1/workforce/coverage", self.leader).json()
        self.assertEqual(cov["level"], "aggregate")
        self.assertNotIn("shifts", cov)
        skills = get("/api/v1/workforce/skills", self.leader).json()
        self.assertNotIn("matrix", skills)
        dev = next(s for s in skills["by_skill"] if s["offering"] == "Developer Platforms")
        self.assertEqual((dev["valid"]["value"], dev["valid"]["suppressed"]), (None, True))  # small group: no inference of 1 person
        dep = next(d for d in get("/api/v1/workforce/dependencies", self.leader).json()["items"] if d["offering_key"] == "developer")
        self.assertNotIn("specialists", dep)
        self.assertTrue(dep["valid_specialists"]["suppressed"])
        self.assertEqual(get("/api/v1/workforce/support-requests", self.leader).status_code, 403)
        self.assertIn("Femi Adeyemi", get("/api/v1/workforce/export.csv", self.manager).text)  # named grant
        self.assertEqual(get("/api/v1/workforce/coverage", self.auditor).status_code, 403)
        lead_view = get("/api/v1/workforce/coverage", self.id_lead).json()
        self.assertEqual({s["offering_key"] for s in lead_view["shifts"]}, {"identity"})
        self.assertNotIn("Femi Adeyemi", get("/api/v1/workforce/export.csv", self.id_lead).text)
        self.assertEqual(get("/api/v1/workforce/coverage", self.other).json()["shifts"], [])

    def create(self, headers, **body):
        return client.post("/api/v1/workforce/support-requests", headers={**headers, "Idempotency-Key": uuid.uuid4().hex}, json=body)

    def test_u01_pairing_request_owner_status_audit(self):
        r = self.create(self.dev_lead, offering="developer", kind="temporary_pairing", skill="platform-specialist", staff_ref="S-DV-1",
                        reason="Pair Elif with a desk analyst on pipeline incidents for two weeks.", window_start="2026-12-07T09:00:00Z", window_end="2026-12-18T17:00:00Z")
        self.assertEqual(r.status_code, 201, r.text)
        rid = r.json()["id"]
        d = get(f"/api/v1/workforce/support-requests/{rid}", self.dev_lead).json()
        q = d["request"]
        self.assertEqual((q["status"], q["owner_team"], q["requested_by_name"], q["staff_name"], q["kind_label"]),
                         ("requested", "Developer Platform Engineering", "Noah Fischer", "Elif Kaya", "Temporary pairing"))
        self.assertEqual(d["allowed"], ["cancelled"])
        self.assertEqual(post(f"/api/v1/workforce/support-requests/{rid}/transitions", self.dev_lead, {"to": "approved", "reason": "self approve", "expected_version": 1}).status_code, 403)
        self.assertEqual(post(f"/api/v1/workforce/support-requests/{rid}/transitions", self.manager, {"to": "approved", "reason": "Pairing approved", "expected_version": 1}).json()["status"], "approved")
        self.assertEqual(post(f"/api/v1/workforce/support-requests/{rid}/transitions", self.manager, {"to": "completed", "reason": "Pairing finished", "expected_version": 2}).json()["status"], "completed")
        self.assertEqual(post(f"/api/v1/workforce/support-requests/{rid}/transitions", self.manager, {"to": "cancelled", "reason": "after the fact", "expected_version": 3}).json()["error"]["code"], "TERMINAL_STATE")
        trail = get(f"/api/v1/workforce/support-requests/{rid}", self.manager).json()["transitions"]
        self.assertEqual([(t["to_status"], t["actor"]) for t in trail], [("completed", "Morgan Lee"), ("approved", "Morgan Lee"), ("requested", "Noah Fischer")])
        with engine.connect() as conn:
            acts = set(conn.execute(text("SELECT action FROM audit_event WHERE target_id = :r"), {"r": rid}).scalars())
        self.assertEqual(acts, {"workforce.request.create", "workforce.request.approved", "workforce.request.completed"})
        self.assertEqual(self.create(self.id_lead, offering="developer", kind="backup", reason="Out of scope request attempt").status_code, 404)
        self.assertEqual(self.create(self.leader, offering="developer", kind="backup", reason="Leadership cannot request this").status_code, 403)

    def test_i01_transition_retry_after_role_change(self):
        subject = f"wf-{uuid.uuid4().hex[:6]}@demo"
        post("/api/v1/admin/memberships", self.admin, {"subject": subject, "display_name": "Temp Lead", "role": "offering_lead", "scope_key": "developer"})
        temp = login(subject)
        rid = self.create(temp, offering="developer", kind="mentoring", reason="Mentoring for a new platform analyst.").json()["id"]
        self.assertEqual(post(f"/api/v1/workforce/support-requests/{rid}/transitions", self.manager, {"to": "approved", "reason": "Approved now", "expected_version": 1}).status_code, 200)
        stale = post(f"/api/v1/workforce/support-requests/{rid}/transitions", temp, {"to": "cancelled", "reason": "Retry with old version", "expected_version": 1})
        self.assertEqual(stale.json()["error"]["code"], "STALE_VERSION")
        grant = next(g for m in get("/api/v1/admin/memberships", self.admin).json()["items"] if m["subject"] == subject for g in m["grants"])
        put(f"/api/v1/admin/grants/{grant['id']}", self.admin, {"action": "revoke", "expected_version": grant["version"]})
        retry = post(f"/api/v1/workforce/support-requests/{rid}/transitions", temp, {"to": "cancelled", "reason": "Retry after role change", "expected_version": 2})
        self.assertIn(retry.status_code, (401, 403, 404))
        self.assertEqual(get(f"/api/v1/workforce/support-requests/{rid}", self.manager).json()["request"]["status"], "approved")


if __name__ == "__main__":
    unittest.main()
