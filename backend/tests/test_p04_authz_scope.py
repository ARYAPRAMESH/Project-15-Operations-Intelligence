"""P04 carry-forward of the accepted controls (P01-FIND-001/002, P02-FIND-002/003, P03-FIND-001).

- Starting, reading and reviewing investigations follow the scope of the capability involved (investigations.run,
  findings.read, findings.review), even when an organization-level grant without those capabilities is combined.
- The worker re-checks that the requester still holds investigations.run FOR THE RUN'S OFFERING before publishing.
- AI provider status is organization-wide configuration: it needs organization-level ai.status.
- Citations and run evidence are grounded and shown as of the investigation cut-off: a record that later moves to
  another offering stays a valid citation, shown with its state at the cut-off to readers of the finding's offering.
"""
import unittest
import uuid

from sqlalchemy import text

from app import jobs
from app.db import engine
from app.modules import investigation
from tests.helpers import get, login, post, put


class P04AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.manager = login("admin@demo"), login("manager@demo")

    def member(self, *grants):
        subject = f"p04-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "P04 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            self.assertEqual(post("/api/v1/admin/grants", self.admin,
                                  {"principal_id": r.json()["id"], "role": role, "scope_key": scope}).status_code, 201)
        return login(subject), subject

    def start_run(self, offering, headers=None):
        r = post("/api/v1/investigations", headers or self.manager, {"offering": offering, "question": "Authorization check"})
        self.assertEqual(r.status_code, 202, r.text)
        jobs.drain(["investigation"])
        return get(f"/api/v1/investigations/{r.json()['id']}", self.manager).json()

    def test_start_read_and_review_follow_capability_scope(self):
        """Org-wide leadership (no investigation capabilities) + operations manager on identity."""
        who, _ = self.member(("leadership", None), ("operations_manager", "identity"))
        developer = self.start_run("developer")
        fid = developer["finding"]["id"]
        self.assertEqual(post("/api/v1/investigations", who, {"offering": "developer"}).status_code, 404)
        self.assertNotIn(developer["run"]["id"], [i["id"] for i in get("/api/v1/investigations/queue", who).json()["items"]])
        self.assertNotIn(fid, [i["id"] for i in get("/api/v1/findings", who).json()["items"]])
        self.assertEqual(get(f"/api/v1/investigations/{developer['run']['id']}", who).status_code, 404)
        self.assertEqual(get(f"/api/v1/findings/{fid}", who).status_code, 404)
        r = post(f"/api/v1/findings/{fid}/review", who, {"decision": "dismiss", "reason": "Out of scope attempt", "expected_revision": 1})
        self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(get(f"/api/v1/findings/{fid}", self.manager).json()["finding"]["status"], "draft")
        # Within its own offering the same principal can start, read and review.
        self.assertEqual(post("/api/v1/investigations", who, {"offering": "identity"}).status_code, 202)
        self.assertIn("identity", get("/api/v1/investigations/queue", who).json()["start_offerings"])

    def test_worker_requires_investigations_run_for_the_runs_offering(self):
        """Requester keeps org-wide leadership and investigations.run on identity, loses it on developer."""
        who, subject = self.member(("leadership", None), ("operations_manager", "identity"), ("operations_manager", "developer"))
        r = post("/api/v1/investigations", who, {"offering": "developer", "question": "Revocation check"})
        self.assertEqual(r.status_code, 202, r.text)
        grant = next(g for m in get("/api/v1/admin/memberships", self.admin).json()["items"] if m["subject"] == subject
                     for g in m["grants"] if g["role"] == "operations_manager" and g["scope_key"] == "developer")
        self.assertEqual(put(f"/api/v1/admin/grants/{grant['id']}", self.admin,
                             {"action": "revoke", "expected_version": grant["version"]}).status_code, 200)
        jobs.drain(["investigation"])
        d = get(f"/api/v1/investigations/{r.json()['id']}", self.manager).json()
        self.assertEqual((d["run"]["state"], d["run"]["failure_code"], d["finding"]), ("blocked", "AUTHORIZATION_REVOKED", None))

    def test_provider_status_needs_organization_level_ai_status(self):
        scoped, _ = self.member(("operations_manager", "identity"))
        r = get("/api/v1/ai/provider-status", scoped)
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual(r.json()["error"].get("scope"), "organization")
        self.assertEqual(get("/api/v1/ai/provider-status", self.manager).status_code, 200)

    def test_citations_and_evidence_stay_as_of_the_cutoff(self):
        d = self.start_run("developer")
        fid, run_id = d["finding"]["id"], d["run"]["id"]
        content = get(f"/api/v1/findings/{fid}", self.manager).json()["revisions"][0]["content"]
        cited = content["hypotheses"][0]["supporting"][0]
        dev_lead, _ = self.member(("offering_lead", "developer"))
        with engine.begin() as c:
            before = c.execute(text("SELECT offering_id, status FROM source_record WHERE id = :r"), {"r": cited}).mappings().one()
            run = dict(c.execute(text("SELECT * FROM investigation_run WHERE id = :r"), {"r": run_id}).mappings().one())
            ident = c.execute(text("SELECT id FROM offering WHERE key = 'identity' AND org_id = :o"), {"o": run["org_id"]}).scalar_one()
            # The record later moves to identity and changes status (simulated in the current projection).
            c.execute(text("UPDATE source_record SET offering_id = :i, status = 'on_hold' WHERE id = :r"), {"i": ident, "r": cited})
        try:
            body = get(f"/api/v1/findings/{fid}", dev_lead).json()
            self.assertNotIn("restricted", body["citations"][cited])
            self.assertNotEqual(body["citations"][cited]["status"], "on_hold")  # state at the cut-off, not today
            ev = {i["record_id"]: i for i in get(f"/api/v1/investigations/{run_id}/evidence", dev_lead).json()["items"]}
            self.assertEqual(ev[cited]["status"], body["citations"][cited]["status"])
            # A draft citing the moved record is still grounded: it was retrieved for this offering at the cut-off.
            with engine.begin() as c:
                kept = investigation.validate_draft(c, run, {"title": "t", "summary": "s", "recommendation": "r", "uncertainty": "u",
                                                             "hypotheses": [{"statement": "x", "supporting": [cited]}]}, {})
            self.assertEqual(kept["hypotheses"][0]["supporting"], [cited])
        finally:
            with engine.begin() as c:
                c.execute(text("UPDATE source_record SET offering_id = :f, status = :s WHERE id = :r"),
                          {"f": before["offering_id"], "s": before["status"], "r": cited})


if __name__ == "__main__":
    unittest.main()
