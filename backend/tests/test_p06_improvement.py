"""P06 acceptance checks: P06-F01, P06-F02, P06-I01, P06-S01, P06-U01 (+ frozen criteria)."""
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import jobs
from app.db import engine
from app.modules.improvement import OUTCOME_DEFAULTS, compare
from tests.helpers import client, get, login, post

T0 = datetime(2026, 10, 1, tzinfo=timezone.utc)
CHANGE = T0 + timedelta(days=28)
CRITERIA = {**OUTCOME_DEFAULTS, "targets": {"incident": {"P1": 8, "P2": 24, "P3": 72, "P4": 120}}, "pause_statuses": []}


def fixture(before_hits, after_hits, n=10, after_priorities=None, after_uncovered=0):
    """n eligible closed records each side of the change; *_hits of them were transferred."""
    records, events = [], {}
    for side, hits, base in (("b", before_hits, T0 + timedelta(days=2)), ("a", after_hits, CHANGE + timedelta(days=2))):
        for i in range(n):
            key = ("ns", "incident", f"{side}{i}")
            opened = base + timedelta(days=i)
            prio = (after_priorities or ["P3"] * n)[i] if side == "a" else "P3"
            records.append({"id": f"{side}{i}", "key": key, "record_type": "incident", "priority": prio, "state_class": "closed",
                            "opened_at": opened, "closed_at": opened + timedelta(hours=10)})
            events[key] = [{"event_type": "assignment", "event_at": opened + timedelta(hours=1)}] if i < hits else []
    coverage = [(T0, CHANGE + timedelta(days=60))]
    if after_uncovered:  # history only up to the change plus a few days: later after-window records lack coverage
        coverage = [(T0, CHANGE + timedelta(days=2 + 10 - after_uncovered))]
    return records, events, coverage


class P06Improvement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager, cls.manager2, cls.dev_lead = login("manager@demo"), login("manager2@demo"), login("lead.developer@demo")
        cls.id_lead, cls.leader, cls.other = login("lead.identity@demo"), login("leader@demo"), login("manager@other", "other")

    def test_f01_rates_and_denominators_reconcile(self):
        recs, evs, cov = fixture(4, 2)
        c = compare(recs, evs, cov, CRITERIA, "reassignment_rate", CHANGE, CHANGE + timedelta(days=60))
        self.assertEqual((c["before"]["numerator"], c["before"]["eligible"], c["before"]["rate"]), (4, 10, 0.4))
        self.assertEqual((c["after"]["numerator"], c["after"]["eligible"], c["after"]["rate"]), (2, 10, 0.2))
        self.assertEqual((c["delta"], c["result"], c["reasons"]), (-0.2, "improved", []))
        self.assertIn("not establish", c["causality"])

    def test_f02_invalid_comparisons_are_inconclusive(self):
        recs, evs, cov = fixture(4, 2, after_uncovered=5)
        c = compare(recs, evs, cov, CRITERIA, "reassignment_rate", CHANGE, CHANGE + timedelta(days=60))
        self.assertEqual(c["result"], "inconclusive")
        self.assertEqual(c["after"]["excluded"]["no_event_coverage"], 5)
        self.assertIn("incomplete_event_coverage", {r["code"] for r in c["reasons"]})
        recs, evs, cov = fixture(4, 2, after_priorities=["P1"] * 5 + ["P3"] * 5)
        c = compare(recs, evs, cov, CRITERIA, "reassignment_rate", CHANGE, CHANGE + timedelta(days=60))
        self.assertEqual((c["result"], c["mix_shift"]), ("inconclusive", 0.5))
        self.assertIn("case_mix_shift", {r["code"] for r in c["reasons"]})
        recs, evs, cov = fixture(4, 2, n=6)
        self.assertIn("insufficient_sample", {r["code"] for r in compare(recs, evs, cov, CRITERIA, "reassignment_rate", CHANGE, CHANGE + timedelta(days=60))["reasons"]})
        recs, evs, cov = fixture(4, 2)
        self.assertIn("follow_up_incomplete", {r["code"] for r in compare(recs, evs, cov, CRITERIA, "reassignment_rate", CHANGE, CHANGE + timedelta(days=5))["reasons"]})

    def make_completed(self, offering="developer"):
        r = post("/api/v1/investigations", self.manager, {"offering": offering, "question": "P06 test"})
        jobs.drain(["investigation"])
        fid = get(f"/api/v1/investigations/{r.json()['id']}", self.manager).json()["finding"]["id"]
        post(f"/api/v1/findings/{fid}/review", self.manager, {"decision": "accept", "reason": "checked evidence", "expected_revision": 1})
        due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        iv = client.post(f"/api/v1/findings/{fid}/decisions", headers={**self.manager, "Idempotency-Key": uuid.uuid4().hex},
                         json={"kind": "approve", "reason": "approve for p06", "expected_revision": 2,
                               "intervention": {"title": "P06 test intervention", "owner_team": offering, "due_at": due, "review_at": due}}).json()["intervention_id"]
        return iv

    def finish(self, iv):
        post(f"/api/v1/interventions/{iv}/transitions", self.manager, {"to": "in_progress", "reason": "started work", "expected_version": 1})
        post(f"/api/v1/interventions/{iv}/transitions", self.manager, {"to": "completed", "reason": "finished work", "expected_version": 2})

    def outcome(self, iv, key, body=None, headers=None):
        return client.post(f"/api/v1/interventions/{iv}/outcomes", headers={**(headers or self.manager), "Idempotency-Key": key}, json=body or {})

    def test_i01_retry_and_correction_single_effective(self):
        iv = self.make_completed()
        imp = post("/api/v1/improvements", self.manager, {"intervention_id": iv, "metric": "reassignment_rate", "change_at": "2026-11-17T18:00:00Z"})
        self.assertEqual(imp.status_code, 201, imp.text)
        iid = imp.json()["id"]
        self.assertEqual(post("/api/v1/improvements", self.manager, {"intervention_id": iv}).json()["error"]["code"], "ALREADY_TRACKED")
        self.assertEqual(self.outcome(iv, uuid.uuid4().hex).json()["error"]["code"], "NOT_COMPLETED")  # completion precedes effect
        self.finish(iv)
        key = uuid.uuid4().hex
        first = self.outcome(iv, key, {"note": "initial"})
        retry = self.outcome(iv, key, {"note": "initial"})
        self.assertEqual((first.status_code, first.json()["revision"]), (201, 1))
        self.assertEqual((retry.json()["revision"], retry.json()["replayed"]), (1, True))
        self.assertEqual(self.outcome(iv, uuid.uuid4().hex).json()["error"]["code"], "OUTCOME_EXISTS")
        self.assertEqual(self.outcome(iv, uuid.uuid4().hex, {"corrects_revision": 1, "note": ""}).status_code, 422)
        fix = self.outcome(iv, uuid.uuid4().hex, {"corrects_revision": 1, "note": "Excluded a duplicate source extract"})
        self.assertEqual(fix.json()["revision"], 2)
        self.assertEqual(self.outcome(iv, uuid.uuid4().hex, {"corrects_revision": 1, "note": "stale correction"}).json()["error"]["code"], "STALE_REVISION")
        self.assertEqual(post(f"/api/v1/improvements/{iid}/outcomes/1/approve", self.manager2, {}).json()["error"]["code"], "NOT_PENDING")
        d = get(f"/api/v1/improvements/{iid}", self.manager).json()
        self.assertEqual([(o["revision"], o["state"], o["supersedes"]) for o in d["outcomes"]], [(2, "submitted", 1), (1, "superseded", None)])
        self.assertEqual(d["effective"]["revision"], 2)
        with engine.connect() as conn:
            self.assertEqual(conn.execute(text("""SELECT count(*) FROM outcome_assessment a JOIN baseline_plan b ON b.id = a.plan_id
                                                  WHERE b.improvement_id = :i AND a.state <> 'superseded'"""), {"i": iid}).scalar_one(), 1)
        with self.assertRaises(DBAPIError), engine.begin() as conn:
            conn.execute(text("UPDATE outcome_assessment a SET result = 'improved' FROM baseline_plan b WHERE b.id = a.plan_id AND b.improvement_id = :i"), {"i": iid})
        with self.assertRaises(DBAPIError), engine.begin() as conn:
            conn.execute(text("UPDATE baseline_plan SET metric = 'sla_breach_rate' WHERE improvement_id = :i"), {"i": iid})

    def test_s01_unauthorized_approval_and_restricted_history(self):
        iv = self.make_completed()
        iid = post("/api/v1/improvements", self.manager, {"intervention_id": iv, "change_at": "2026-11-17T18:00:00Z"}).json()["id"]
        self.finish(iv)
        self.outcome(iv, uuid.uuid4().hex)
        before = get(f"/api/v1/improvements/{iid}", self.manager).json()["outcomes"]
        self.assertEqual(get(f"/api/v1/improvements/{iid}", self.dev_lead).status_code, 200)  # in-scope lead can read
        self.assertEqual(post(f"/api/v1/improvements/{iid}/outcomes/1/approve", self.dev_lead, {}).status_code, 403)
        self.assertEqual(self.outcome(iv, uuid.uuid4().hex, {"corrects_revision": 1, "note": "lead attempt"}, self.dev_lead).status_code, 403)
        self.assertEqual(post(f"/api/v1/improvements/{iid}/outcomes/1/approve", self.other, {}).status_code, 404)
        for h in (self.id_lead,):
            self.assertEqual(get(f"/api/v1/improvements/{iid}", h).status_code, 404)
            self.assertEqual(get(f"/api/v1/improvements/{iid}/comparison", h).status_code, 404)
        self.assertNotIn(iid, [i["id"] for i in get("/api/v1/improvements", self.id_lead).json()["items"]])
        self.assertEqual(get(f"/api/v1/improvements/{iid}", self.other).status_code, 404)  # other organization
        self.assertEqual(get(f"/api/v1/improvements/{iid}", self.manager).json()["outcomes"], before)  # no mutation
        self.assertEqual(post(f"/api/v1/improvements/{iid}/outcomes/1/approve", self.manager2, {}).json()["state"], "approved")

    def test_u01_completion_and_effect_are_separate_and_frozen(self):
        data = get("/api/v1/improvements", self.manager).json()
        done = next(i for i in data["items"] if i["title"] == "Fewer handoffs on recurring ERP invoice errors")
        self.assertEqual((done["intervention_status"], done["outcome_state"]), ("completed", "approved"))
        pending = next(i for i in data["items"] if i["title"] == "Faster resolution after direct ERP routing")
        self.assertEqual((pending["intervention_status"], pending["outcome_result"]), ("in_progress", None))
        d = get(f"/api/v1/improvements/{pending['id']}", self.manager).json()
        self.assertEqual(d["comparison"]["result"], "inconclusive")
        self.assertIn("follow_up_incomplete", {r["code"] for r in d["comparison"]["reasons"]})
        # A later policy version does not change a frozen comparison.
        frozen = get(f"/api/v1/improvements/{done['id']}/comparison", self.manager).json()
        cur = get("/api/v1/portfolio/policies", self.manager).json()["items"][0]
        self.assertEqual(post("/api/v1/portfolio/policies", self.manager, {"expected_version": cur["version"], "rules": {"outcome_min_sample": 500},
                                                                           "note": "test"}).status_code, 201)
        after = get(f"/api/v1/improvements/{done['id']}", self.manager).json()
        self.assertEqual(after["comparison"], frozen["comparison"])
        self.assertEqual((after["policy"]["frozen_version"], after["policy"]["compatible"]), (frozen["policy_version"], False))
        post("/api/v1/portfolio/policies", self.manager, {"expected_version": cur["version"] + 1, "rules": {"outcome_min_sample": 10}, "note": "restore"})

    def test_recurrences(self):
        data = get("/api/v1/improvement/recurrences", self.manager).json()
        self.assertTrue(all(g["member_count"] >= data["min_members"] for g in data["items"]))
        g = data["items"][0]
        ev = get(f"/api/v1/improvement/recurrences/{g['id']}/evidence", self.manager).json()
        self.assertEqual(len(ev["members"]), g["member_count"])
        self.assertEqual(sum(ev["weekly"]), g["member_count"])
        lead_items = get("/api/v1/improvement/recurrences", self.id_lead).json()["items"]
        self.assertEqual({i["offering_key"] for i in lead_items}, {"identity"})
        dev_group = next(i for i in data["items"] if i["offering_key"] == "developer")
        self.assertEqual(get(f"/api/v1/improvement/recurrences/{dev_group['id']}/evidence", self.id_lead).status_code, 404)
        self.assertEqual(post("/api/v1/improvement/recurrences/refresh", self.dev_lead, {}).status_code, 403)
        self.assertEqual(post("/api/v1/improvement/recurrences/refresh", self.manager, {}).json()["signature_version"], "title-v1")


if __name__ == "__main__":
    unittest.main()
