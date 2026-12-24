"""P06 carry-forward of the accepted controls (P01-FIND-001/002, P03-FIND-001, P05 capability-scoped decisions).

- Recurrences, improvements, comparisons and outcomes are read with improvement.read FOR the offering, even when an
  organization-level grant WITHOUT that capability is combined with an offering-scoped grant that has it.
- Creating improvements, knowledge gaps and outcomes needs improvement.manage FOR the offering; approving an outcome
  needs outcomes.approve FOR it; refreshing recurrences (organization-wide derived data) needs an organization-level grant.
- Recurrence membership is attributed to the offering recorded in each record's as-of observation, not today's offering.
"""
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app import jobs
from app.db import engine
from app.modules.improvement import refresh_recurrences
from tests.helpers import client, get, login, post


class P06AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.manager, cls.manager2 = login("admin@demo"), login("manager@demo"), login("manager2@demo")

    def member(self, *grants):
        subject = f"p06-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "P06 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            self.assertEqual(post("/api/v1/admin/grants", self.admin,
                                  {"principal_id": r.json()["id"], "role": role, "scope_key": scope}).status_code, 201)
        return login(subject), subject

    def completed_intervention(self):
        r = post("/api/v1/investigations", self.manager, {"offering": "developer", "question": "P06 authorization check"})
        jobs.drain(["investigation"])
        fid = get(f"/api/v1/investigations/{r.json()['id']}", self.manager).json()["finding"]["id"]
        post(f"/api/v1/findings/{fid}/review", self.manager, {"decision": "accept", "reason": "checked evidence", "expected_revision": 1})
        due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        iv = client.post(f"/api/v1/findings/{fid}/decisions", headers={**self.manager, "Idempotency-Key": uuid.uuid4().hex},
                         json={"kind": "approve", "reason": "approve for p06", "expected_revision": 2,
                               "intervention": {"title": "P06 authorization intervention", "owner_team": "developer", "due_at": due, "review_at": due}}
                         ).json()["intervention_id"]
        return iv

    def finish(self, iv):
        post(f"/api/v1/interventions/{iv}/transitions", self.manager, {"to": "in_progress", "reason": "started work", "expected_version": 1})
        post(f"/api/v1/interventions/{iv}/transitions", self.manager, {"to": "completed", "reason": "finished work", "expected_version": 2})

    def outcome(self, iv, headers, body=None):
        return client.post(f"/api/v1/interventions/{iv}/outcomes", headers={**headers, "Idempotency-Key": uuid.uuid4().hex}, json=body or {})

    def test_reads_follow_improvement_read_scope(self):
        """Org-wide data steward (no improvement capability) + offering lead on identity."""
        who, _ = self.member(("data_steward", None), ("offering_lead", "identity"))
        iv = self.completed_intervention()
        iid = post("/api/v1/improvements", self.manager, {"intervention_id": iv, "change_at": "2026-11-17T18:00:00Z"}).json()["id"]
        self.assertNotIn(iid, [i["id"] for i in get("/api/v1/improvements", who).json()["items"]])
        self.assertEqual(get(f"/api/v1/improvements/{iid}", who).status_code, 404)
        self.assertEqual(get(f"/api/v1/improvements/{iid}/comparison", who).status_code, 404)
        groups = get("/api/v1/improvement/recurrences", who).json()["items"]
        self.assertTrue(groups)
        self.assertEqual({g["offering_key"] for g in groups}, {"identity"})
        dev = next(g for g in get("/api/v1/improvement/recurrences", self.manager).json()["items"] if g["offering_key"] == "developer")
        self.assertEqual(get(f"/api/v1/improvement/recurrences/{dev['id']}/evidence", who).status_code, 404)

    def test_changes_follow_manage_and_approve_scope(self):
        """Org-wide data steward + operations manager on identity: no authority over a developer improvement."""
        who, _ = self.member(("data_steward", None), ("operations_manager", "identity"))
        iv = self.completed_intervention()
        self.assertNotIn(iv, [c["id"] for c in get("/api/v1/improvements", who).json()["candidates"]])
        self.assertEqual(post("/api/v1/improvements", who, {"intervention_id": iv, "change_at": "2026-11-17T18:00:00Z"}).status_code, 404)
        iid = post("/api/v1/improvements", self.manager, {"intervention_id": iv, "change_at": "2026-11-17T18:00:00Z"}).json()["id"]
        self.finish(iv)
        self.assertEqual(self.outcome(iv, who).status_code, 404)
        self.assertEqual(self.outcome(iv, self.manager).status_code, 201)
        self.assertEqual(post(f"/api/v1/improvements/{iid}/outcomes/1/approve", who, {}).status_code, 404)
        self.assertEqual(post(f"/api/v1/improvements/{iid}/knowledge-gaps", who,
                              {"observed_failure": "Routing article missing for this queue", "owner_team": "identity"}).status_code, 404)
        self.assertEqual(post("/api/v1/improvement/recurrences/refresh", who, {}).status_code, 403)
        d = get(f"/api/v1/improvements/{iid}", self.manager).json()
        self.assertEqual(([(o["revision"], o["state"]) for o in d["outcomes"]], d["knowledge_gaps"]), ([(1, "submitted")], []))

    def test_recurrence_membership_follows_the_as_of_offering(self):
        group = next(g for g in get("/api/v1/improvement/recurrences", self.manager).json()["items"] if g["offering_key"] == "developer")
        member = get(f"/api/v1/improvement/recurrences/{group['id']}/evidence", self.manager).json()["members"][0]["id"]
        with engine.begin() as conn:
            original = conn.execute(text("SELECT offering_id FROM source_record WHERE id = :r"), {"r": member}).scalar_one()
            conn.execute(text("""UPDATE source_record SET offering_id = (SELECT id FROM offering WHERE org_id = source_record.org_id AND key = 'identity')
                                 WHERE id = :r"""), {"r": member})  # moved after the cut-off: no new observation
        try:
            with engine.begin() as conn:
                org = conn.execute(text("SELECT org_id FROM source_record WHERE id = :r"), {"r": member}).scalar_one()
                refresh_recurrences(conn, org)
            ev = get(f"/api/v1/improvement/recurrences/{group['id']}/evidence", self.manager).json()
            self.assertIn(member, [m["id"] for m in ev["members"]])
        finally:
            with engine.begin() as conn:
                conn.execute(text("UPDATE source_record SET offering_id = :f WHERE id = :r"), {"f": original, "r": member})
                refresh_recurrences(conn, org)


if __name__ == "__main__":
    unittest.main()
