"""P10 bounded verification: P10-FIND-001 .. P10-FIND-005 and the P10-DEV-005 authorization conditions.

Each test reproduces the reviewer's scenario through the real API, worker functions and job runner, against the
SYNTHETIC target only. They were written and run against the submitted commit first (before-fix evidence).
"""
import itertools
import os
import threading
import time
import unittest
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from app import jobs
from app.db import engine
from app.main import app
from app.modules import publication as pub
from tests.helpers import get, login, post

SEQ = itertools.count(1)
NOTE = "Synthetic finding note: triage rota agreed with the service owner for this work item."


def sink(key):
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM synthetic_publication_sink WHERE effect_key = :k"), {"k": key}).scalar_one()


def drain():
    return jobs.drain(["publication_dispatch"])


def q(sql, **p):
    with engine.begin() as c:
        return c.execute(text(sql), p)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["P15_PUBLICATION_ENABLED"] = "1"
        cls.admin = login("admin@demo")
        cls.req, cls.appr = login("manager@demo"), login("manager2@demo")
        with engine.connect() as c:
            cls.org = str(c.execute(text("SELECT id FROM organization WHERE key = 'demo'")).scalar_one())
            iv = c.execute(text("""SELECT i.id, i.offering_id FROM intervention i WHERE i.org_id = :o AND i.status = 'in_progress'
                ORDER BY i.created_at LIMIT 1"""), {"o": cls.org}).mappings().one()
            cls.intervention, cls.offering = str(iv["id"]), str(iv["offering_id"])
            cls.connection = str(c.execute(text("""SELECT id FROM integration_connection WHERE org_id = :o AND table_name = 'incident'
                AND provider = 'scripted' ORDER BY created_at LIMIT 1"""), {"o": cls.org}).scalar_one())
            cls.targets = c.execute(text("""SELECT source_id FROM source_record WHERE org_id = :o AND namespace = 'synthetic' AND record_type = 'incident'
                AND offering_id = :of ORDER BY source_id"""), {"o": cls.org, "of": cls.offering}).scalars().all()
            cls.foreign_target = c.execute(text("""SELECT source_id FROM source_record WHERE org_id = :o AND namespace = 'synthetic'
                AND record_type = 'incident' AND offering_id IS DISTINCT FROM :of ORDER BY source_id LIMIT 1"""), {"o": cls.org, "of": cls.offering}).scalar_one()

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("P15_PUBLICATION_ENABLED", None)
        pub.FAULT["mode"] = None
        # Concurrent tests grow the connection pool; close pooled connections here so they are not reported at
        # interpreter exit (test cleanup, P15-GAP-0007), rather than left to garbage collection.
        engine.dispose()

    def setUp(self):
        os.environ["P15_PUBLICATION_ENABLED"] = "1"
        pub.FAULT["mode"] = None

    def member(self, role="operations_manager"):
        subject = f"p10-find-{uuid.uuid4().hex[:8]}@demo"
        r = post("/api/v1/admin/memberships", self.admin, {"subject": subject, "display_name": "P10 Verification Manager", "role": role, "scope_key": None})
        self.assertEqual(r.status_code, 201, r.text)
        with engine.connect() as c:
            pid = str(c.execute(text("SELECT id FROM principal WHERE subject = :s"), {"s": subject}).scalar_one())
        return login(subject), pid

    def intent(self, approve=True, intervention=None, target=None, who=None, approver=None):
        n = next(SEQ)
        r = post("/api/v1/publication/intents", who or self.req, {"intervention_id": intervention or self.intervention, "connection_id": self.connection,
                                                                  "target_id": target or self.targets[n % len(self.targets)], "note": f"{NOTE} ({n})"})
        self.assertEqual(r.status_code, 201, r.text)
        iid = r.json()["id"]
        if approve:
            self.assertEqual(self.approve(iid, approver).status_code, 201)
        return iid

    def approve(self, iid, who=None):
        d = self.detail(iid)
        return post(f"/api/v1/publication/intents/{iid}/approvals", who or self.appr, {"intent_version": d["version"], "payload_hash": d["canonical_payload_hash"],
                                                                                    "target_id": d["target_id"], "expires_in_hours": 24})

    def dispatch(self, iid, who=None, key=None, client=None):
        h = {**(who or self.req), "Idempotency-Key": key or f"k-{uuid.uuid4()}"}
        body = {"intent_version": self.detail(iid)["version"]}
        if client:
            return client.post(f"/api/v1/publication/intents/{iid}/dispatch", headers=h, json=body)
        return post(f"/api/v1/publication/intents/{iid}/dispatch", h, body)

    def detail(self, iid):
        return get(f"/api/v1/publication/intents/{iid}", self.req).json()

    def attempts(self, iid):
        return get(f"/api/v1/publication/intents/{iid}/attempts", self.req).json()

    def last(self, iid):
        return self.attempts(iid)["attempts"][-1]

    def job_of(self, iid):
        with engine.connect() as c:
            return str(c.execute(text("SELECT job_id FROM dispatch_attempt WHERE intent_id = :i ORDER BY created_at DESC LIMIT 1"), {"i": iid}).scalar_one())

    def claim(self, job_id, owner="worker-A"):
        with engine.begin() as c:
            c.execute(text("UPDATE job SET created_at = created_at - interval '10 years' WHERE id = :j"), {"j": job_id})
            return jobs.claim(c, ["publication_dispatch"], owner=owner)

    def expire(self, job_id):
        q("UPDATE job SET lease_until = now() - interval '1 second' WHERE id = :j", j=job_id)

    def unknown(self, approver=None, fault="drop_ack", **kw):
        iid = self.intent(approver=approver, **kw)
        pub.FAULT["mode"] = fault
        self.assertEqual(self.dispatch(iid).status_code, 202)
        drain()
        pub.FAULT["mode"] = None
        self.assertEqual(self.detail(iid)["status"], "unknown")
        return iid


class Find001DispatchBoundary(Base):
    """Revocation, disablement, expiry or lease loss after begin_send but before the target effect."""

    def _interpose(self, action):
        orig = pub.begin_send

        def wrapped(*a, **k):
            out = orig(*a, **k)
            action(*a)
            return out
        pub.begin_send = wrapped
        try:
            drain()
        finally:
            pub.begin_send = orig

    def test_revoked_after_begin_send_sends_nothing(self):
        iid = self.intent()
        key = self.detail(iid)["effect_key"]
        self.dispatch(iid)
        self._interpose(lambda *a: self.assertEqual(post(f"/api/v1/publication/intents/{iid}/revoke", self.appr, {"reason": "Withdrawn mid-dispatch"}).status_code, 200))
        a = self.last(iid)
        self.assertEqual(sink(key), 0, "a revoked publication reached the target")
        self.assertEqual((a["state"], a["error_code"], self.detail(iid)["status"]), ("blocked", "APPROVAL_REVOKED", "revoked"))

    def test_disabled_after_begin_send_sends_nothing(self):
        iid = self.intent()
        key = self.detail(iid)["effect_key"]
        self.dispatch(iid)
        self._interpose(lambda *a: os.environ.__setitem__("P15_PUBLICATION_ENABLED", "0"))
        self.assertEqual(sink(key), 0, "a send happened after the feature was disabled")
        self.assertEqual((self.last(iid)["state"], self.last(iid)["error_code"]), ("blocked", "PUBLICATION_DISABLED"))

    def test_expired_after_begin_send_sends_nothing(self):
        iid = self.intent()
        key = self.detail(iid)["effect_key"]
        self.dispatch(iid)
        self._interpose(lambda *a: q("UPDATE publication_approval SET approved_at = now() - interval '2 hours', expires_at = now() - interval '1 second' WHERE intent_id = :i", i=iid))
        self.assertEqual(sink(key), 0, "a send happened after the approval expired")
        self.assertEqual(self.last(iid)["error_code"], "APPROVAL_EXPIRED")

    def test_lease_lost_after_begin_send_stale_worker_cannot_send(self):
        iid = self.intent()
        key = self.detail(iid)["effect_key"]
        self.dispatch(iid)

        def lose_lease(attempt_id, job_id, fence):
            self.expire(job_id)
            self.assertEqual(len(drain()), 1)  # worker B reclaims the job and settles the attempt
        self._interpose(lose_lease)
        self.assertEqual(sink(key), 0, "the stale worker sent after losing its lease")
        self.assertEqual(self.detail(iid)["status"], "unknown")  # B cannot know what A did; it never resends
        rc = post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"}).json()
        self.assertEqual(rc["outcome"], "absent")

    def test_revocation_after_effect_is_represented_accurately(self):
        iid = self.intent()
        self.dispatch(iid)
        drain()
        r = post(f"/api/v1/publication/intents/{iid}/revoke", self.appr, {"reason": "Too late to stop"})
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "ALREADY_PUBLISHED"))
        iid2 = self.unknown()
        r = post(f"/api/v1/publication/intents/{iid2}/revoke", self.appr, {"reason": "Stop further dispatch"})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["status"], body["send_initiated"]), ("unknown", True))
        self.assertIn("cannot recall", body["message"])


class Find002TerminalWorkerLoss(Base):
    def test_worker_lost_before_send_on_final_attempt_is_confirmed_unsent(self):
        iid = self.intent()
        self.dispatch(iid)
        job = self.job_of(iid)
        for _ in range(2):  # both permitted attempts claimed; the worker dies each time before doing anything
            self.assertIsNotNone(self.claim(job))
            self.expire(job)
        self.assertEqual(drain(), [])  # the generic queue will not run it again
        a = self.last(iid)
        self.assertEqual((a["state"], a["error_code"]), ("blocked", "WORKER_LOST_BEFORE_SEND"))
        self.assertEqual(self.detail(iid)["status"], "approved")
        self.assertEqual(self.dispatch(iid).status_code, 202)  # a confirmed-unsent attempt may be dispatched again
        drain()
        self.assertEqual(self.detail(iid)["status"], "succeeded")

    def test_worker_lost_after_send_on_final_attempt_is_unknown(self):
        iid = self.intent()
        key = self.detail(iid)["effect_key"]
        attempt = self.dispatch(iid).json()["attempt_id"]
        job = self.job_of(iid)
        self.claim(job)
        self.expire(job)
        j2 = self.claim(job)
        self.assertTrue(pub.begin_send(attempt, j2["id"], j2["fence"]))
        pub.TARGET.publish(engine.begin, key, self.detail(iid)["payload"])  # the request reaches the target; then the worker dies
        self.expire(job)
        self.assertEqual(drain(), [])
        a = self.last(iid)
        self.assertEqual((a["state"], a["error_code"]), ("unknown", "WORKER_LOST_AFTER_SEND_START"))
        r = self.dispatch(iid)
        self.assertEqual(r.json()["error"]["code"], "RECONCILIATION_REQUIRED")
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"}).json()["outcome"], "verified")
        self.assertEqual(sink(key), 1)

    def _final_attempt_failure(self, patch_name, obj=pub):
        iid = self.intent()
        key = self.detail(iid)["effect_key"]
        self.dispatch(iid)
        q("UPDATE job SET max_attempts = 1 WHERE id = :j", j=self.job_of(iid))
        orig = getattr(obj, patch_name)

        def boom(*a, **k):
            raise RuntimeError("simulated persistence failure")
        setattr(obj, patch_name, boom)
        try:
            drain()
        finally:
            setattr(obj, patch_name, orig)
        with engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT state FROM job WHERE id = :j"), {"j": self.job_of(iid)}).scalar_one(), "failed")
        return iid, key

    def test_acknowledgement_persistence_failure_on_final_attempt_is_unknown(self):
        iid, key = self._final_attempt_failure("finish_send")
        a = self.last(iid)
        self.assertEqual(sink(key), 1)
        self.assertEqual((a["state"], self.detail(iid)["status"]), ("unknown", "unknown"), "a potentially executed effect is not shown as unknown")
        self.assertEqual(self.dispatch(iid).json()["error"]["code"], "RECONCILIATION_REQUIRED")

    def test_read_back_persistence_failure_on_final_attempt_is_unknown(self):
        iid, key = self._final_attempt_failure("read_back", pub.TARGET)
        self.assertEqual(sink(key), 1)
        self.assertEqual((self.last(iid)["state"], self.detail(iid)["status"]), ("unknown", "unknown"))

    def test_retry_budget_exhausted_before_send_is_confirmed_unsent(self):
        iid, key = self._final_attempt_failure("problems")
        a = self.last(iid)
        self.assertEqual(sink(key), 0)
        self.assertEqual((a["state"], a["error_code"], self.detail(iid)["status"]), ("blocked", "WORKER_LOST_BEFORE_SEND", "approved"))


class Find003ManualReconciliation(Base):
    def manual(self, iid, who, **body):
        return post(f"/api/v1/publication/intents/{iid}/reconcile", who, {"method": "manual", **body})

    def test_manual_verified_is_refused_when_read_back_shows_no_effect(self):
        iid = self.unknown(fault="lost_before_write")
        r = self.manual(iid, self.appr, outcome="present", note="I looked at the ticket and saw the note.", evidence_inspected="Ticket activity stream", source_id="SYN-x")
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (409, "READ_BACK_AVAILABLE"))
        self.assertEqual(self.detail(iid)["status"], "unknown")

    def test_manual_verified_is_refused_when_target_holds_different_content(self):
        iid = self.unknown()
        key = self.detail(iid)["effect_key"]
        q("UPDATE synthetic_publication_sink SET digest = :d WHERE effect_key = :k", d="f" * 64, k=key)
        r = self.manual(iid, self.appr, outcome="present", note="The note is there on the ticket.", evidence_inspected="Ticket activity stream", source_id="SYN-x")
        self.assertEqual(r.status_code, 409)
        rb = post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"}).json()
        self.assertEqual((rb["outcome"], rb["status"]), ("mismatch", "unknown"))
        self.assertEqual(self.last(iid)["error_code"], "CONFLICTING_EVIDENCE")
        self.assertEqual(self.dispatch(iid).json()["error"]["code"], "RECONCILIATION_REQUIRED")  # conflicting evidence never permits redispatch

    def test_manual_attestation_is_independent_and_qualified(self):
        third, _ = self.member()
        iid = self.intent()  # requested by manager@demo, approved by manager2@demo
        pub.FAULT["mode"] = "drop_ack"
        self.dispatch(iid, who=third)  # dispatched by a third manager
        drain()
        pub.FAULT["mode"] = "read_back_unavailable"  # the source cannot be read back: manual reconciliation is the only route
        try:
            ok = dict(outcome="present", note="Work note visible on the target ticket activity stream.", evidence_inspected="Synthetic target ticket activity stream",
                      source_id="SYN-observed")
            self.assertEqual(self.manual(iid, third, **ok).json()["error"]["code"], "RECONCILER_NOT_INDEPENDENT")  # the dispatcher
            self.assertEqual(self.manual(iid, self.req, **ok).status_code, 403)  # the requester
            self.assertEqual(self.manual(iid, self.appr, outcome="present", note="seen", evidence_inspected="").status_code, 422)  # no evidence
            self.assertEqual(self.manual(iid, self.appr, outcome="present", note="Work note seen on the ticket.", evidence_inspected="Activity stream").status_code, 422)  # no reference
            self.assertEqual(post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"}).json()["error"]["code"], "READ_BACK_UNAVAILABLE")
            r = self.manual(iid, self.appr, **ok)
            self.assertEqual(r.status_code, 200, r.text)
        finally:
            pub.FAULT["mode"] = None
        self.assertEqual(r.json(), {"outcome": "attested_present", "status": "attested"})
        rec = self.attempts(iid)["receipts"][-1]
        self.assertEqual((rec["method"], rec["outcome"], rec["observed_digest"]), ("manual", "attested_present", None))
        for field in ("target_id", "effect_key", "evidence_inspected", "note", "source_id", "verified_by_name"):
            self.assertTrue(rec[field], field)
        self.assertNotEqual(self.detail(iid)["status"], "succeeded")  # never shown as machine-verified
        self.assertEqual(self.dispatch(iid).json()["error"]["code"], "ALREADY_PUBLISHED")

    def test_absence_cannot_be_recorded_while_a_stale_worker_could_still_send(self):
        iid = self.intent()
        key = self.detail(iid)["effect_key"]
        attempt = self.dispatch(iid).json()["attempt_id"]
        job = self.job_of(iid)
        a = self.claim(job, owner="worker-A")
        self.assertTrue(pub.begin_send(attempt, a["id"], a["fence"]))  # A commits "sending", then stalls
        self.expire(job)
        drain()  # worker B: unknown, never resends
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"}).json()["outcome"], "absent")
        # A wakes up and tries to finish its send: it must not create an effect after absence was confirmed
        try:
            pub.send(attempt, a["id"], a["fence"])
        except (jobs.StaleFence, AttributeError):
            pass
        if not hasattr(pub, "send"):  # submitted code: the stale worker calls the target directly after begin_send
            pub.TARGET.publish(engine.begin, key, self.detail(iid)["payload"])
        self.assertEqual(sink(key), 0, "confirmed absence was contradicted by a stale worker's late send")


class Find004FreshnessAndEligibility(Base):
    def test_connection_stale_after_approval_blocks_dispatch(self):
        iid = self.intent()
        with engine.begin() as c:
            saved = c.execute(text("SELECT id, finished_at FROM sync_job WHERE connection_id = :c AND state = 'succeeded'"), {"c": self.connection}).all()
            c.execute(text("UPDATE sync_job SET finished_at = now() - interval '200 hours' WHERE connection_id = :c AND state = 'succeeded'"), {"c": self.connection})
        try:
            r = self.dispatch(iid)
        finally:
            with engine.begin() as c:
                for sid, fin in saved:
                    c.execute(text("UPDATE sync_job SET finished_at = :f WHERE id = :i"), {"f": fin, "i": sid})
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (409, "SOURCE_STALE"))

    def test_source_evidence_changed_after_approval_blocks_dispatch(self):
        target = self.targets[1]
        iid = self.intent(target=target)
        q("UPDATE source_record SET provider_version = provider_version + interval '1 second' WHERE org_id = :o AND namespace = 'synthetic' AND record_type = 'incident' AND source_id = :s", o=self.org, s=target)
        try:
            r = self.dispatch(iid)
        finally:
            q("UPDATE source_record SET provider_version = provider_version - interval '1 second' WHERE org_id = :o AND namespace = 'synthetic' AND record_type = 'incident' AND source_id = :s", o=self.org, s=target)
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (409, "SOURCE_CHANGED"))

    def test_connection_change_between_creation_and_approval_is_not_adopted(self):
        iid = self.intent(approve=False)
        q("UPDATE integration_connection SET version = version + 1 WHERE id = :c", c=self.connection)
        try:
            r = self.approve(iid)
        finally:
            q("UPDATE integration_connection SET version = version - 1 WHERE id = :c", c=self.connection)
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (409, "CONNECTION_CHANGED"))

    def test_intervention_cancelled_after_approval_blocks_dispatch_and_new_requests(self):
        with engine.connect() as c:
            iv = c.execute(text("""SELECT i.id, i.offering_id FROM intervention i WHERE i.org_id = :o AND i.status = 'blocked'
                ORDER BY i.created_at LIMIT 1"""), {"o": self.org}).mappings().one()
            tgt = c.execute(text("SELECT source_id FROM source_record WHERE org_id = :o AND offering_id = :of AND record_type = 'incident' AND namespace = 'synthetic' ORDER BY source_id LIMIT 1"),
                            {"o": self.org, "of": iv["offering_id"]}).scalar_one()
        iid = self.intent(intervention=str(iv["id"]), target=tgt)
        q("UPDATE intervention SET status = 'cancelled' WHERE id = :i", i=str(iv["id"]))  # terminal: cannot be restored
        r = self.dispatch(iid)
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (409, "INTERVENTION_INELIGIBLE"))
        # the UI lists only non-cancelled interventions; the API must apply the same rule
        r = post("/api/v1/publication/intents", self.req, {"intervention_id": str(iv["id"]), "connection_id": self.connection, "target_id": tgt, "note": NOTE})
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (422, "INTERVENTION_INELIGIBLE"))

    def test_target_must_be_covered_by_the_connection_and_match_the_intervention(self):
        with engine.begin() as c:
            saved = c.execute(text("SELECT updated_at FROM source_watermark WHERE connection_id = :c"), {"c": self.connection}).scalar_one()
            c.execute(text("UPDATE source_watermark SET updated_at = '2000-01-01T00:00:00Z' WHERE connection_id = :c"), {"c": self.connection})
        try:  # the record exists in the shared namespace (uploads), but this connection has not read that far
            r = post("/api/v1/publication/intents", self.req, {"intervention_id": self.intervention, "connection_id": self.connection, "target_id": self.targets[0], "note": NOTE})
        finally:
            q("UPDATE source_watermark SET updated_at = :u WHERE connection_id = :c", u=saved, c=self.connection)
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (422, "TARGET_NOT_READ_BY_CONNECTION"))
        r = post("/api/v1/publication/intents", self.req, {"intervention_id": self.intervention, "connection_id": self.connection, "target_id": self.foreign_target, "note": NOTE})
        self.assertEqual((r.status_code, r.json().get("error", {}).get("code")), (422, "TARGET_OUTSIDE_INTERVENTION_OFFERING"))


class Find005ConcurrencyAndOutcome(Base):
    def race(self, calls):
        """Run the calls at the same time, each through its own client (independent transactions)."""
        orig = pub._intent
        barrier = threading.Barrier(len(calls))

        def slow(*a, **k):  # widen the window between the idempotency check and the intent lock
            if k.get("lock"):
                time.sleep(0.3)
            return orig(*a, **k)
        out = [None] * len(calls)

        def run(i, fn):
            with TestClient(app, raise_server_exceptions=False) as client:
                barrier.wait()
                out[i] = fn(client)
        pub._intent = slow
        try:
            ts = [threading.Thread(target=run, args=(i, fn)) for i, fn in enumerate(calls)]
            [t.start() for t in ts]
            [t.join() for t in ts]
        finally:
            pub._intent = orig
        return out

    def test_same_key_same_intent_concurrently_replays(self):
        iid = self.intent()
        key = f"race-{uuid.uuid4()}"
        a, b = self.race([lambda cl: self.dispatch(iid, key=key, client=cl)] * 2)
        self.assertEqual(sorted([a.status_code, b.status_code]), [202, 202], [a.text, b.text])
        self.assertEqual(a.json()["attempt_id"], b.json()["attempt_id"])
        self.assertEqual(sorted([a.json()["replayed"], b.json()["replayed"]]), [False, True])
        self.assertEqual(len(self.attempts(iid)["attempts"]), 1)

    def test_different_keys_same_intent_concurrently_one_attempt(self):
        iid = self.intent()
        a, b = self.race([lambda cl: self.dispatch(iid, client=cl), lambda cl: self.dispatch(iid, client=cl)])
        codes = sorted([a.status_code, b.status_code])
        self.assertEqual(codes, [202, 409], [a.text, b.text])
        loser = a if a.status_code == 409 else b
        self.assertEqual(loser.json()["error"]["code"], "DISPATCH_IN_PROGRESS")
        self.assertEqual(len(self.attempts(iid)["attempts"]), 1)

    def test_same_key_across_intents_concurrently_conflicts(self):
        i1, i2 = self.intent(), self.intent()
        key = f"race-{uuid.uuid4()}"
        a, b = self.race([lambda cl: self.dispatch(i1, key=key, client=cl), lambda cl: self.dispatch(i2, key=key, client=cl)])
        self.assertEqual(sorted([a.status_code, b.status_code]), [202, 409], [a.text, b.text])
        loser = a if a.status_code == 409 else b
        self.assertEqual(loser.json()["error"]["code"], "IDEMPOTENCY_KEY_REUSED")

    def test_acknowledgement_with_disagreeing_read_back_is_not_success(self):
        iid = self.intent()
        self.dispatch(iid)
        orig = pub.TARGET.read_back
        pub.TARGET.read_back = lambda c, k: {"source_id": "SYN-other", "digest": "0" * 64}
        try:
            drain()
        finally:
            pub.TARGET.read_back = orig
        a, d = self.last(iid), self.detail(iid)
        self.assertEqual((a["state"], a["error_code"], d["status"]), ("unknown", "READ_BACK_DIFFERS", "unknown"))
        with engine.connect() as c:
            outcome = c.execute(text("SELECT outcome FROM job WHERE id = :j"), {"j": self.job_of(iid)}).scalar_one()
            actions = c.execute(text("SELECT action, result FROM audit_event WHERE target_id = :t AND actor_kind = 'job' ORDER BY id"), {"t": iid}).all()
        self.assertEqual(outcome.get("state"), "unknown", f"job outcome {outcome} does not match the attempt")
        self.assertNotIn(("publication.dispatch.ack", "success"), [tuple(x) for x in actions], actions)
        self.assertIn(("publication.dispatch.unknown", "failure"), [tuple(x) for x in actions])


class Dev005AuthorityConditions(Base):
    def test_requester_may_dispatch_and_revoked_authority_cannot_be_reused(self):
        iid = self.intent()
        self.assertEqual(self.dispatch(iid).status_code, 202)  # requester and dispatcher may be the same person
        drain()
        self.assertEqual(self.detail(iid)["status"], "succeeded")
        # approver's grant ends after approval: dispatch refused
        third, pid = self.member()
        iid2 = self.intent(approver=third)
        q("UPDATE role_grant SET valid_to = now() WHERE principal_id = :p", p=pid)
        r = self.dispatch(iid2)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "APPROVER_NO_LONGER_AUTHORIZED"))
        # dispatcher's grant ends after the attempt is queued: the worker blocks it at the boundary
        fourth, pid4 = self.member()
        iid3 = self.intent()
        self.assertEqual(self.dispatch(iid3, who=fourth).status_code, 202)
        q("UPDATE role_grant SET valid_to = now() WHERE principal_id = :p", p=pid4)
        drain()
        self.assertEqual(self.last(iid3)["error_code"], "DISPATCHER_NO_LONGER_AUTHORIZED")
        self.assertEqual(sink(self.detail(iid3)["effect_key"]), 0)


if __name__ == "__main__":
    unittest.main()
