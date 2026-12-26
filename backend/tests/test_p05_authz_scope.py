"""P05 carry-forward of the accepted controls (P01-FIND-001/002, P04 capability-scoped investigation layer).

Each decision and intervention capability keeps the scope of the grant conferring it, even when an organization-level
grant WITHOUT that capability is combined with an offering-scoped grant that has it:
- the decision inbox, decision context and decisions need decisions.make FOR the finding's offering;
- delegates and intervention owners must hold the capability FOR the offering;
- interventions are read with interventions.read/manage and changed with interventions.update/manage FOR their offering.
"""
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app import jobs
from app.db import engine
from tests.helpers import client, get, login, post


def future(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


class P05AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.manager = login("admin@demo"), login("manager@demo")

    def member(self, *grants):
        subject = f"p05-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "P05 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            self.assertEqual(post("/api/v1/admin/grants", self.admin,
                                  {"principal_id": r.json()["id"], "role": role, "scope_key": scope}).status_code, 201)
        return login(subject), subject

    def accepted_finding(self, offering):
        r = post("/api/v1/investigations", self.manager, {"offering": offering, "question": "P05 authorization check"})
        self.assertEqual(r.status_code, 202, r.text)
        jobs.drain(["investigation"])
        fid = get(f"/api/v1/investigations/{r.json()['id']}", self.manager).json()["finding"]["id"]
        self.assertEqual(post(f"/api/v1/findings/{fid}/review", self.manager,
                              {"decision": "accept", "reason": "checked evidence", "expected_revision": 1}).status_code, 200)
        return fid

    def decide(self, fid, body, headers):
        return client.post(f"/api/v1/findings/{fid}/decisions", headers={**headers, "Idempotency-Key": uuid.uuid4().hex}, json=body)

    def plan(self, **kw):
        return {"title": "Pilot a routing rule for first-line ownership", "owner_team": "developer", "due_at": future(14),
                "review_at": future(42), **kw}

    def state(self, fid):
        with engine.connect() as conn:
            return conn.execute(text("SELECT decision_state FROM finding WHERE id = :f"), {"f": fid}).scalar_one()

    def test_inbox_context_and_decision_follow_decisions_make_scope(self):
        """Org-wide leadership (no decision capability) + operations manager on identity, versus on developer."""
        who, _ = self.member(("leadership", None), ("operations_manager", "identity"))
        holder, _ = self.member(("leadership", None), ("operations_manager", "developer"))
        developer = self.accepted_finding("developer")
        self.assertNotIn(developer, [i["id"] for i in get("/api/v1/decisions/inbox", who).json()["items"]])
        self.assertEqual(get(f"/api/v1/findings/{developer}/decision-context", who).status_code, 404)
        self.assertEqual(self.decide(developer, {"kind": "reject", "reason": "Out of my remit", "expected_revision": 2}, who).status_code, 404)
        self.assertEqual(self.state(developer), "awaiting")
        self.assertIn(developer, [i["id"] for i in get("/api/v1/decisions/inbox", holder).json()["items"]])
        self.assertEqual(self.decide(developer, {"kind": "reject", "reason": "Not supported enough", "expected_revision": 2}, holder).status_code, 201)

    def test_delegates_and_owners_need_the_capability_for_the_offering(self):
        """Recipients hold the capability only on identity, plus org-wide leadership that makes developer visible."""
        _, delegate = self.member(("leadership", None), ("operations_manager", "identity"))
        _, owner = self.member(("leadership", None), ("offering_lead", "identity"))
        fid = self.accepted_finding("developer")
        ctx = get(f"/api/v1/findings/{fid}/decision-context", self.manager).json()
        self.assertNotIn(delegate, [p["subject"] for p in ctx["delegates"]])
        self.assertNotIn(owner, [p["subject"] for p in ctx["owners"]])
        r = self.decide(fid, {"kind": "delegate", "reason": "Please decide this one", "expected_revision": 2, "delegate_to": delegate}, self.manager)
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (422, "INVALID_RECIPIENT"), r.text)
        r = self.decide(fid, {"kind": "approve", "reason": "Evidence supports a pilot", "expected_revision": 2,
                              "intervention": self.plan(owner=owner)}, self.manager)
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (422, "INVALID_RECIPIENT"), r.text)
        self.assertEqual(self.state(fid), "awaiting")

    def test_interventions_follow_capability_scope(self):
        """Org-wide leadership + offering lead on identity, and + operations manager on identity."""
        lead, _ = self.member(("leadership", None), ("offering_lead", "identity"))
        mgr, _ = self.member(("leadership", None), ("operations_manager", "identity"))
        fid = self.accepted_finding("developer")
        r = self.decide(fid, {"kind": "approve", "reason": "Evidence supports a pilot", "expected_revision": 2, "intervention": self.plan()}, self.manager)
        self.assertEqual(r.status_code, 201, r.text)
        iid = r.json()["intervention_id"]
        for who in (lead, mgr):
            self.assertNotIn(iid, [i["id"] for i in get("/api/v1/interventions", who).json()["items"]])
            self.assertNotIn(iid, [i["id"] for i in get("/api/v1/interventions/escalations", who).json()["items"]])
            self.assertEqual(get(f"/api/v1/interventions/{iid}", who).status_code, 404)
        self.assertEqual(post(f"/api/v1/interventions/{iid}/transitions", lead,
                              {"to": "in_progress", "reason": "Starting the work", "expected_version": 1}).status_code, 404)
        self.assertEqual(post(f"/api/v1/interventions/{iid}/transitions", mgr,
                              {"to": "cancelled", "reason": "Not needed after all", "expected_version": 1}).status_code, 404)
        self.assertEqual(post(f"/api/v1/interventions/{iid}/assignment", mgr,
                              {"owner_team": "identity", "reason": "Moving ownership", "expected_version": 1}).status_code, 404)
        i = get(f"/api/v1/interventions/{iid}", self.manager).json()["intervention"]
        self.assertEqual((i["status"], i["version"], i["owner_team"]), ("planned", 1, "developer"))


if __name__ == "__main__":
    unittest.main()
