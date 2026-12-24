"""P05 acceptance checks: P05-F01, P05-I01, P05-S01, P05-F02 (+ stale revision and revise)."""
import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import jobs
from app.db import engine
from tests.helpers import client, get, login, post, put


def future(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def plan(**kw):
    return {"title": "Pilot a routing rule for first-line ownership", "owner_team": "developer", "owner": "lead.developer@demo",
            "due_at": future(14), "review_at": future(42), **kw}


class P05Decisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager, cls.manager2, cls.lead, cls.dev_lead = login("manager@demo"), login("manager2@demo"), login("lead.identity@demo"), login("lead.developer@demo")
        cls.admin, cls.auditor, cls.other = login("admin@demo"), login("auditor@demo"), login("manager@other", "other")

    def accepted_finding(self, offering="developer"):
        r = post("/api/v1/investigations", self.manager, {"offering": offering, "question": "P05 test"})
        jobs.drain(["investigation"])
        fid = get(f"/api/v1/investigations/{r.json()['id']}", self.manager).json()["finding"]["id"]
        self.assertEqual(post(f"/api/v1/findings/{fid}/review", self.manager, {"decision": "accept", "reason": "checked evidence", "expected_revision": 1}).status_code, 200)
        return fid

    def decide(self, fid, body, headers=None, key=None):
        return client.post(f"/api/v1/findings/{fid}/decisions", headers={**(headers or self.manager), "Idempotency-Key": key or uuid.uuid4().hex}, json=body)

    def test_f01_approve_creates_one_linked_intervention(self):
        fid = self.accepted_finding()
        self.assertIn(fid, [i["id"] for i in get("/api/v1/decisions/inbox", self.manager).json()["items"]])
        self.assertEqual(self.decide(fid, {"kind": "approve", "reason": "Evidence supports it", "expected_revision": 2}).status_code, 422)  # plan required
        key = uuid.uuid4().hex
        r = self.decide(fid, {"kind": "approve", "reason": "Evidence supports a routing pilot", "expected_revision": 2, "intervention": plan()}, key=key)
        self.assertEqual(r.status_code, 201, r.text)
        iid = r.json()["intervention_id"]
        replay = self.decide(fid, {"kind": "approve", "reason": "Evidence supports a routing pilot", "expected_revision": 2, "intervention": plan()}, key=key)
        self.assertEqual((replay.json()["replayed"], replay.json()["intervention_id"]), (True, iid))
        d = get(f"/api/v1/interventions/{iid}", self.manager).json()
        i = d["intervention"]
        self.assertEqual((i["status"], i["owner_team"], i["owner_subject"], i["finding_revision"]), ("planned", "developer", "lead.developer@demo", 2))
        with engine.connect() as conn:
            n = conn.execute(text("SELECT count(*) FROM intervention WHERE finding_id = :f"), {"f": fid}).scalar_one()
            a = conn.execute(text("SELECT count(*) FROM audit_event WHERE action = 'decision.approve' AND target_id = :f"), {"f": fid}).scalar_one()
        self.assertEqual((n, a), (1, 1))
        self.assertNotIn(fid, [x["id"] for x in get("/api/v1/decisions/inbox", self.manager).json()["items"]])
        self.assertEqual(get(f"/api/v1/interventions/{iid}", self.dev_lead).status_code, 200)
        self.assertEqual(get(f"/api/v1/interventions/{iid}", self.lead).status_code, 404)  # other offering
        self.assertEqual(get(f"/api/v1/interventions/{iid}", self.other).status_code, 404)

    def test_i01_simultaneous_approvals(self):
        fid = self.accepted_finding()
        results, barrier = [], threading.Barrier(2)

        def go(h):
            barrier.wait()
            results.append(self.decide(fid, {"kind": "approve", "reason": "Concurrent approval", "expected_revision": 2, "intervention": plan()}, h).status_code)
        threads = [threading.Thread(target=go, args=(h,)) for h in (self.manager, self.manager2)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(results), [201, 409])
        with engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT count(*) FROM intervention WHERE finding_id = :f"), {"f": fid}).scalar_one(), 1)
            self.assertEqual(conn.execute(text("SELECT count(*) FROM decision WHERE finding_id = :f"), {"f": fid}).scalar_one(), 1)

    def test_s01_out_of_scope_delegation_and_expired_authority(self):
        fid = self.accepted_finding()

        def state():
            with engine.connect() as conn:
                return conn.execute(text("SELECT decision_state, decision_version, (SELECT count(*) FROM decision WHERE finding_id = :f) FROM finding WHERE id = :f"), {"f": fid}).one()
        before = state()
        for target in ("lead.identity@demo", "manager@other", "nobody@demo", "manager@demo"):
            r = self.decide(fid, {"kind": "delegate", "reason": "Please decide this", "expected_revision": 2, "delegate_to": target})
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "INVALID_RECIPIENT"), target)
        bad_owner = self.decide(fid, {"kind": "approve", "reason": "Approve with bad owner", "expected_revision": 2, "intervention": plan(owner="lead.identity@demo")})
        self.assertEqual(bad_owner.status_code, 422)
        self.assertEqual(self.decide(fid, {"kind": "approve", "reason": "Leads cannot decide", "expected_revision": 2, "intervention": plan()}, self.dev_lead).status_code, 403)
        self.assertEqual(self.decide(fid, {"kind": "reject", "reason": "Wrong organization", "expected_revision": 2}, self.other).status_code, 404)
        self.assertEqual(state(), before)
        # Delegate to a valid manager, then expire that manager's authority.
        subject = f"mgr-{uuid.uuid4().hex[:6]}@demo"
        post("/api/v1/admin/memberships", self.admin, {"subject": subject, "display_name": "Temp Manager", "role": "operations_manager", "scope_key": None})
        temp = login(subject)
        self.assertEqual(self.decide(fid, {"kind": "delegate", "reason": "You own this area", "expected_revision": 2, "delegate_to": subject}).status_code, 201)
        self.assertEqual(self.decide(fid, {"kind": "reject", "reason": "Not my call anyway", "expected_revision": 2}, self.manager2).status_code, 409)
        grant = next(g for m in get("/api/v1/admin/memberships", self.admin).json()["items"] if m["subject"] == subject for g in m["grants"])
        put(f"/api/v1/admin/grants/{grant['id']}", self.admin, {"action": "revoke", "expected_version": grant["version"]})
        delegated = state()
        self.assertIn(self.decide(fid, {"kind": "approve", "reason": "Using expired authority", "expected_revision": 2, "intervention": plan()}, temp).status_code, (401, 403))
        self.assertEqual(state(), delegated)

    def test_f02_block_escalate_cancel_terminal(self):
        fid = self.accepted_finding()
        iid = self.decide(fid, {"kind": "approve", "reason": "Approve for lifecycle test", "expected_revision": 2, "intervention": plan()}).json()["intervention_id"]

        def move(to, version, headers=None, reason="Status change with a reason"):
            return post(f"/api/v1/interventions/{iid}/transitions", headers or self.manager, {"to": to, "reason": reason, "expected_version": version})
        self.assertEqual(move("blocked", 1, reason="").status_code, 422)
        self.assertEqual(move("completed", 1).status_code, 409)  # planned -> completed not allowed
        self.assertEqual(move("in_progress", 1, self.dev_lead).status_code, 200)
        self.assertEqual(move("blocked", 2, self.dev_lead, "Waiting for change approval").status_code, 200)
        self.assertEqual(move("escalated", 3, self.dev_lead).status_code, 403)  # leads cannot escalate
        self.assertEqual(move("escalated", 3).status_code, 200)
        self.assertEqual(move("in_progress", 3).json()["error"]["code"], "STALE_VERSION")
        self.assertIn(iid, [i["id"] for i in get("/api/v1/interventions/escalations", self.manager).json()["items"]])
        self.assertEqual(move("cancelled", 4, reason="Superseded by a platform change").status_code, 200)
        self.assertEqual(move("in_progress", 5).json()["error"]["code"], "TERMINAL_STATE")
        self.assertEqual(post(f"/api/v1/interventions/{iid}/assignment", self.manager, {"owner_team": "shared", "reason": "Move owner", "expected_version": 5}).status_code, 409)
        with self.assertRaises(DBAPIError), engine.begin() as conn:
            conn.execute(text("UPDATE intervention SET status = 'in_progress' WHERE id = :i"), {"i": iid})
        with self.assertRaises(DBAPIError), engine.begin() as conn:
            conn.execute(text("DELETE FROM intervention_transition WHERE intervention_id = :i"), {"i": iid})
        trail = get(f"/api/v1/interventions/{iid}", self.auditor).json()
        self.assertEqual([t["to_status"] for t in trail["transitions"]], ["cancelled", "escalated", "blocked", "in_progress", "planned"])
        self.assertEqual((trail["allowed"], trail["terminal"]), ([], True))

    def test_stale_approval_after_revision_and_revise(self):
        fid = self.accepted_finding("erp")
        self.assertEqual(self.decide(fid, {"kind": "revise", "reason": "Need workload evidence first", "expected_revision": 2}).status_code, 201)
        f = get(f"/api/v1/findings/{fid}", self.manager).json()["finding"]
        self.assertEqual(f["status"], "needs_evidence")
        post(f"/api/v1/findings/{fid}/review", self.manager, {"decision": "accept", "reason": "Workload evidence added", "expected_revision": 2})
        stale = self.decide(fid, {"kind": "approve", "reason": "Approving the old version", "expected_revision": 2, "intervention": plan(owner_team="erp", owner=None)})
        self.assertEqual((stale.status_code, stale.json()["error"]["code"]), (409, "STALE_REVISION"))
        ok = self.decide(fid, {"kind": "approve", "reason": "Approving the current version", "expected_revision": 3, "intervention": plan(owner_team="erp", owner=None)})
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(self.decide(fid, {"kind": "reject", "reason": "Second decision", "expected_revision": 3}).json()["error"]["code"], "NOT_AWAITING_DECISION")
        defer_fid = self.accepted_finding("collaboration")
        self.assertEqual(self.decide(defer_fid, {"kind": "defer", "reason": "Revisit next month", "expected_revision": 2, "defer_until": future(-1)}).status_code, 422)
        self.assertEqual(self.decide(defer_fid, {"kind": "defer", "reason": "Revisit next month", "expected_revision": 2, "defer_until": future(30)}).status_code, 201)
        item = next(i for i in get("/api/v1/decisions/inbox", self.manager).json()["items"] if i["id"] == defer_fid)
        self.assertEqual((item["decision_state"], item["actionable"]), ("deferred", False))

    def test_seeded_demo_state(self):
        data = get("/api/v1/interventions", self.manager).json()
        self.assertGreaterEqual(data["by_status"].get("blocked", 0), 1)
        self.assertGreaterEqual(data["by_status"].get("in_progress", 0), 1)
        self.assertEqual(get("/api/v1/decisions/inbox", self.auditor).status_code, 403)


if __name__ == "__main__":
    unittest.main()
