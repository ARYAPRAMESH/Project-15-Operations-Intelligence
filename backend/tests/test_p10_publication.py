"""P10 Governed Automation: one governed publication flow against the SYNTHETIC target only (VA-15, BR-025).

Checks P10-S01, P10-I01, P10-I02 and P10-S02 from the P10 feeder, plus the disabled-by-default contract.
"""
import os
import unittest
import uuid

from sqlalchemy import text

from app import jobs
from app.db import engine
from app.modules import publication
from tests.helpers import get, login, post

NOTE = "Joint triage rota agreed; route first-line ERP posting errors to Finance Applications."


def sink_rows(key=None):
    with engine.connect() as c:
        if key:
            return c.execute(text("SELECT count(*) FROM synthetic_publication_sink WHERE effect_key = :k"), {"k": key}).scalar_one()
        return c.execute(text("SELECT count(*) FROM synthetic_publication_sink")).scalar_one()


def drain():
    return jobs.drain(["publication_dispatch"])


class P10Publication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["P15_PUBLICATION_ENABLED"] = "1"
        cls.req, cls.appr = login("manager@demo"), login("manager2@demo")
        cls.lead, cls.aud, cls.other = login("lead.identity@demo"), login("auditor@demo"), login("manager@other", "other")
        with engine.connect() as c:
            cls.intervention, offering = [str(x) for x in c.execute(text("""SELECT i.id, i.offering_id FROM intervention i JOIN organization o ON o.id = i.org_id
                WHERE o.key = 'demo' AND i.status = 'in_progress' ORDER BY i.created_at LIMIT 1""")).one()]
            cls.connection = str(c.execute(text("""SELECT ic.id FROM integration_connection ic JOIN organization o ON o.id = ic.org_id
                WHERE o.key = 'demo' AND ic.table_name = 'incident' AND ic.provider = 'scripted' ORDER BY ic.created_at LIMIT 1""")).scalar_one())
            cls.targets = c.execute(text("""SELECT r.source_id FROM source_record r JOIN organization o ON o.id = r.org_id
                WHERE o.key = 'demo' AND r.namespace = 'synthetic' AND r.record_type = 'incident' AND r.offering_id = :of
                ORDER BY r.source_id LIMIT 12"""), {"of": offering}).scalars().all()
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("P15_PUBLICATION_ENABLED", None)
        publication.FAULT["mode"] = None
        engine.dispose()  # close pooled connections now rather than at interpreter exit (test cleanup, P15-GAP-0007)

    def setUp(self):
        os.environ["P15_PUBLICATION_ENABLED"] = "1"
        publication.FAULT["mode"] = None

    # -------------------------------------------------------------- helpers
    def intent(self, approve=True, hours=24):
        P10Publication.n += 1
        r = post("/api/v1/publication/intents", self.req, {"intervention_id": self.intervention, "connection_id": self.connection,
                                                           "target_id": self.targets[self.n % len(self.targets)], "note": f"{NOTE} ({self.n})"})
        self.assertEqual(r.status_code, 201, r.text)
        iid = r.json()["id"]
        if approve:
            d = get(f"/api/v1/publication/intents/{iid}", self.appr).json()
            a = post(f"/api/v1/publication/intents/{iid}/approvals", self.appr, {"intent_version": d["version"], "payload_hash": d["canonical_payload_hash"],
                                                                               "target_id": d["target_id"], "expires_in_hours": hours})
            self.assertEqual(a.status_code, 201, a.text)
        return iid

    def dispatch(self, iid, who=None, key=None):
        d = get(f"/api/v1/publication/intents/{iid}", self.req).json()
        return post(f"/api/v1/publication/intents/{iid}/dispatch", {**(who or self.req), "Idempotency-Key": key or f"k-{uuid.uuid4()}"},
                    {"intent_version": d["version"]})

    def detail(self, iid):
        return get(f"/api/v1/publication/intents/{iid}", self.req).json()

    def attempts(self, iid):
        return get(f"/api/v1/publication/intents/{iid}/attempts", self.req).json()

    # -------------------------------------------------------------- happy path
    def test_u00_one_approved_effect_with_acknowledgement_and_read_back(self):
        iid = self.intent()
        r = self.dispatch(iid)
        self.assertEqual(r.status_code, 202, r.text)
        drain()
        d, at = self.detail(iid), self.attempts(iid)
        self.assertEqual(d["status"], "succeeded")
        self.assertEqual([a["state"] for a in at["attempts"]], ["succeeded"])
        self.assertEqual([(x["method"], x["outcome"]) for x in at["receipts"]], [("read_back", "verified")])
        self.assertEqual(at["receipts"][0]["observed_digest"], d["canonical_payload_hash"])
        self.assertEqual(sink_rows(d["effect_key"]), 1)
        again = self.dispatch(iid)
        self.assertEqual((again.status_code, again.json()["error"]["code"]), (409, "ALREADY_PUBLISHED"))
        with engine.connect() as c:
            actions = c.execute(text("SELECT action FROM audit_event WHERE target_id = :t ORDER BY id"), {"t": iid}).scalars().all()
        for step in ("publication.intent.create", "publication.approve", "publication.dispatch.request", "publication.dispatch.send", "publication.dispatch.verified"):
            self.assertIn(step, actions)

    # -------------------------------------------------------------- P10-S01 wrong account, target, actor or changed content
    def test_s01_wrong_account_target_actor_or_content_prevents_dispatch(self):
        iid = self.intent(approve=False)
        self.assertEqual(get(f"/api/v1/publication/intents/{iid}", self.other).status_code, 404)  # another organization
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/dispatch", {**self.other, "Idempotency-Key": "x1"}, {}).status_code, 404)
        with engine.connect() as c:
            other_conn = str(c.execute(text("""SELECT ic.id FROM integration_connection ic JOIN organization o ON o.id = ic.org_id WHERE o.key = 'other' LIMIT 1""")).scalar_one_or_none() or uuid.uuid4())
        bad = post("/api/v1/publication/intents", self.req, {"intervention_id": self.intervention, "connection_id": other_conn, "target_id": self.targets[0], "note": NOTE})
        self.assertEqual((bad.status_code, bad.json()["error"]["code"]), (422, "UNKNOWN_CONNECTION"))
        bad = post("/api/v1/publication/intents", self.req, {"intervention_id": self.intervention, "connection_id": self.connection, "target_id": "INC-NOT-THERE", "note": NOTE})
        self.assertEqual((bad.status_code, bad.json()["error"]["code"]), (422, "UNKNOWN_TARGET"))
        # wrong actor: requester cannot approve; roles without the capability cannot request or approve
        d = self.detail(iid)
        body = {"intent_version": d["version"], "payload_hash": d["canonical_payload_hash"], "target_id": d["target_id"]}
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/approvals", self.req, body).json()["error"]["code"], "SELF_APPROVAL")
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/approvals", self.lead, body).status_code, 403)
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/approvals", self.aud, body).status_code, 403)
        self.assertEqual(post("/api/v1/publication/intents", self.aud, {"intervention_id": self.intervention}).status_code, 403)
        # approver must approve the exact content and target under review
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/approvals", self.appr, {**body, "payload_hash": "0" * 64}).json()["error"]["code"], "CONTENT_MISMATCH")
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/approvals", self.appr, {**body, "target_id": self.targets[0] + "X"}).json()["error"]["code"], "TARGET_MISMATCH")
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/approvals", self.appr, body).status_code, 201)
        # the approver cannot dispatch what they approved
        r = self.dispatch(iid, who=self.appr)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "APPROVER_CANNOT_DISPATCH"))
        # changed content after approval (direct tamper) -> prevented, nothing written
        with engine.begin() as c:
            c.execute(text("UPDATE publication_intent SET payload = jsonb_set(payload, '{text}', '\"altered\"') WHERE id = :i"), {"i": iid})
        r = self.dispatch(iid)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "CONTENT_CHANGED"))
        # changed credential identity of the connection after approval -> prevented
        iid2 = self.intent()
        with engine.begin() as c:
            c.execute(text("UPDATE integration_connection SET credential_ref = 'env:ROTATED_TOKEN' WHERE id = :c"), {"c": self.connection})
        try:
            r = self.dispatch(iid2)
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "CREDENTIAL_CHANGED"))
        finally:
            with engine.begin() as c:
                c.execute(text("UPDATE integration_connection SET credential_ref = NULL WHERE id = :c"), {"c": self.connection})
        self.assertEqual(sink_rows(self.detail(iid)["effect_key"]) + sink_rows(self.detail(iid2)["effect_key"]), 0)

    def test_s01_live_connection_is_refused(self):
        with engine.connect() as c:
            live = c.execute(text("""SELECT ic.id FROM integration_connection ic JOIN organization o ON o.id = ic.org_id
                WHERE o.key = 'demo' AND ic.provider = 'servicenow_http' LIMIT 1""")).scalar_one_or_none()
        if live is None:
            r = post("/api/v1/integrations/connections", login("steward@demo"), {"name": "P10 live probe", "provider": "servicenow_http", "endpoint_ref": "sn",
                                                                                 "credential_ref": "env:SN_TOKEN", "table_name": "incident"})
            live = r.json()["id"]
        bad = post("/api/v1/publication/intents", self.req, {"intervention_id": self.intervention, "connection_id": str(live), "target_id": self.targets[0], "note": NOTE})
        self.assertEqual((bad.status_code, bad.json()["error"]["code"]), (422, "LIVE_WRITE_NOT_AUTHORIZED"))

    # -------------------------------------------------------------- P10-I01 lost acknowledgement
    def test_i01_lost_acknowledgement_is_unknown_then_read_back_without_resend(self):
        iid = self.intent()
        publication.FAULT["mode"] = "drop_ack"  # the target writes, then the acknowledgement is lost
        self.assertEqual(self.dispatch(iid).status_code, 202)
        drain()
        publication.FAULT["mode"] = None
        d = self.detail(iid)
        self.assertEqual(d["status"], "unknown")
        self.assertEqual(self.attempts(iid)["attempts"][0]["error_code"], "ACKNOWLEDGEMENT_LOST")
        self.assertEqual(sink_rows(d["effect_key"]), 1)
        r = self.dispatch(iid)  # no resend before reconciliation
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "RECONCILIATION_REQUIRED"))
        self.assertEqual(drain(), [])
        rc = post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"})
        self.assertEqual(rc.json(), {"outcome": "verified", "status": "succeeded"})
        self.assertEqual(sink_rows(d["effect_key"]), 1)
        self.assertEqual(self.dispatch(iid).json()["error"]["code"], "ALREADY_PUBLISHED")

    def test_i01_request_lost_before_write_reconciles_absent_then_one_authorized_resend(self):
        iid = self.intent()
        publication.FAULT["mode"] = "lost_before_write"
        self.dispatch(iid)
        drain()
        publication.FAULT["mode"] = None
        self.assertEqual(self.detail(iid)["status"], "unknown")
        manual = post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "manual", "outcome": "absent", "note": "checked the target"})
        self.assertEqual(manual.status_code, 403)  # a manual finding needs an independent approver
        rc = post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"})
        self.assertEqual(rc.json(), {"outcome": "absent", "status": "approved"})
        self.assertEqual(self.dispatch(iid).status_code, 202)
        drain()
        d = self.detail(iid)
        self.assertEqual(d["status"], "succeeded")
        self.assertEqual(sink_rows(d["effect_key"]), 1)
        self.assertEqual([a["state"] for a in self.attempts(iid)["attempts"]], ["failed", "succeeded"])

    def test_i01_rejected_by_target_is_a_confirmed_failure(self):
        iid = self.intent()
        publication.FAULT["mode"] = "reject"
        self.dispatch(iid)
        drain()
        d = self.detail(iid)
        self.assertEqual((d["status"], self.attempts(iid)["attempts"][0]["error_code"]), ("failed", "TARGET_REJECTED"))
        self.assertEqual(sink_rows(d["effect_key"]), 0)

    # -------------------------------------------------------------- P10-I02 racing dispatchers and lease loss
    def test_i02_duplicate_requests_create_one_attempt(self):
        iid = self.intent()
        first = self.dispatch(iid, key="same-key-" + iid)
        self.assertEqual(first.status_code, 202)
        replay = self.dispatch(iid, key="same-key-" + iid)
        self.assertEqual(replay.json(), {"attempt_id": first.json()["attempt_id"], "replayed": True})
        second = self.dispatch(iid)  # a racing dispatcher with its own key
        self.assertEqual((second.status_code, second.json()["error"]["code"]), (409, "DISPATCH_IN_PROGRESS"))
        drain()
        d = self.detail(iid)
        self.assertEqual((d["status"], len(self.attempts(iid)["attempts"]), sink_rows(d["effect_key"])), ("succeeded", 1, 1))

    def test_i02_worker_that_lost_its_lease_cannot_finalize_and_nothing_is_resent(self):
        iid = self.intent()
        attempt = self.dispatch(iid).json()["attempt_id"]
        with engine.begin() as c:
            job_a = jobs.claim(c, ["publication_dispatch"], owner="worker-A", lease_seconds=60)
        self.assertTrue(publication.begin_send(attempt, job_a["id"], job_a["fence"]))  # A commits "sending"
        key = self.detail(iid)["effect_key"]
        # A's request reaches the target, then A dies before recording anything (its send transaction never commits)
        publication.TARGET.publish(engine.begin, key, self.detail(iid)["payload"])
        with engine.begin() as c:  # B reclaims the job after A's lease expires
            c.execute(text("UPDATE job SET lease_until = now() - interval '1 second' WHERE id = :j"), {"j": job_a["id"]})
        self.assertEqual(len(drain()), 1)  # worker B: sees "sending", never resends, marks unknown
        self.assertEqual(self.detail(iid)["status"], "unknown")
        with self.assertRaises(jobs.StaleFence):  # A comes back: it can neither send nor finalize under its old fence
            publication.send(attempt, job_a["id"], job_a["fence"])
        self.assertEqual(sink_rows(key), 1)  # one effective action
        rc = post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"})
        self.assertEqual(rc.json(), {"outcome": "verified", "status": "succeeded"})
        self.assertEqual([a["state"] for a in self.attempts(iid)["attempts"]], ["succeeded"])

    # -------------------------------------------------------------- P10-S02 revocation or disablement before send
    def test_s02_revoked_before_send_is_blocked_without_write(self):
        iid = self.intent()
        self.assertEqual(self.dispatch(iid).status_code, 202)
        r = post(f"/api/v1/publication/intents/{iid}/revoke", self.appr, {"reason": "Owner withdrew the note"})
        self.assertEqual(r.status_code, 200, r.text)
        drain()
        d, at = self.detail(iid), self.attempts(iid)["attempts"]
        self.assertEqual((d["status"], at[0]["state"], at[0]["error_code"]), ("revoked", "blocked", "APPROVAL_REVOKED"))
        self.assertEqual(sink_rows(d["effect_key"]), 0)
        self.assertEqual(self.dispatch(iid).json()["error"]["code"], "APPROVAL_REVOKED")

    def test_s02_disabled_before_send_is_blocked_without_write(self):
        iid = self.intent()
        self.assertEqual(self.dispatch(iid).status_code, 202)
        os.environ["P15_PUBLICATION_ENABLED"] = "0"
        drain()
        d, at = self.detail(iid), self.attempts(iid)["attempts"]
        self.assertEqual((at[0]["state"], at[0]["error_code"]), ("blocked", "PUBLICATION_DISABLED"))
        self.assertEqual(sink_rows(d["effect_key"]), 0)

    def test_s02_expired_approval_is_denied(self):
        iid = self.intent()
        with engine.begin() as c:
            c.execute(text("UPDATE publication_approval SET approved_at = now() - interval '3 hours', expires_at = now() - interval '1 hour' WHERE intent_id = :i"), {"i": iid})
        r = self.dispatch(iid)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "APPROVAL_EXPIRED"))
        self.assertEqual(self.detail(iid)["approval"]["state"], "expired")

    def test_disabled_by_default_every_entry_point(self):
        iid = self.intent()
        os.environ.pop("P15_PUBLICATION_ENABLED")
        listing = get("/api/v1/publication/intents", self.req).json()
        self.assertFalse(listing["enabled"])
        calls = [post("/api/v1/publication/intents", self.req, {}), post(f"/api/v1/publication/intents/{iid}/approvals", self.appr, {}),
                 post(f"/api/v1/publication/intents/{iid}/dispatch", {**self.req, "Idempotency-Key": "off"}, {}),
                 post(f"/api/v1/publication/intents/{iid}/reconcile", self.req, {"method": "read_back"})]
        self.assertEqual({(r.status_code, r.json()["error"]["code"]) for r in calls}, {(409, "PUBLICATION_DISABLED")})
        self.assertEqual(post(f"/api/v1/publication/intents/{iid}/revoke", self.appr, {"reason": "Stop while disabled"}).status_code, 200)

    def test_read_access(self):
        self.assertEqual(get("/api/v1/publication/intents", self.aud).status_code, 200)  # auditor reads, cannot act
        self.assertEqual(get("/api/v1/publication/intents", self.lead).status_code, 403)
        self.assertEqual(get("/api/v1/publication/intents", login("leader@demo")).status_code, 403)


if __name__ == "__main__":
    unittest.main()
