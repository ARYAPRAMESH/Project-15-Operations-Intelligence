"""P09 acceptance checks: P09-I01, P09-I02, P09-S01, P09-F01 (P09-U01 is the browser journey)."""
import json
import os
import re
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from sqlalchemy import text

from app import jobs
from app.db import engine
from tests.helpers import get, login, post, put

SECRET = "synthetic-test-token-0000"


def drain():
    """Run queued sync jobs now (retries are normally delayed by back-off)."""
    with engine.begin() as c:
        c.execute(text("UPDATE job SET not_before = now() WHERE kind = 'integration_sync' AND state = 'queued'"))
    return jobs.drain(["integration_sync"])


def scalar(sql, **p):
    with engine.connect() as c:
        return c.execute(text(sql), p).scalar_one()


class P09Integrations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steward, cls.manager, cls.lead = login("steward@demo"), login("manager@demo"), login("lead.identity@demo")
        cls.other = login("steward@other", "other")

    def connect(self, name, **cfg):
        r = post("/api/v1/integrations/connections", self.steward, {"name": name, "provider": "scripted", "table_name": "incident", "page_size": 250, **cfg})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def sync(self, cid, run=True):
        r = post(f"/api/v1/integrations/connections/{cid}/sync", self.steward)
        self.assertEqual(r.status_code, 202, r.text)
        if run:
            drain()
        return get(f"/api/v1/integrations/sync-jobs/{r.json()['sync_job_id']}", self.steward).json()

    # ---------------------------------------------------------------- P09-I01
    def test_i01_upload_and_connector_share_identities_and_metrics(self):
        records = scalar("SELECT count(*) FROM source_record WHERE namespace = 'synthetic'")
        summary = get("/api/v1/portfolio/summary", self.manager).json()
        job = self.sync(self.connect("I01 equivalent history"))
        c = job["job"]["counts"]
        self.assertEqual(job["job"]["state"], "succeeded", job["job"])
        self.assertGreater(c["seen"], 500)
        self.assertEqual(c["accepted"], 0, "equivalent records must land on the existing upload identities")
        self.assertEqual(c["conflicting"], 0)
        self.assertGreater(c["replayed"], 500)
        self.assertTrue(job["job"]["reconciles"])
        self.assertIn("FOREIGN_ORGANIZATION", {d["reason"] for d in job["discrepancies"]})
        self.assertEqual(scalar("SELECT count(*) FROM source_record WHERE namespace = 'synthetic'"), records)
        after = get("/api/v1/portfolio/summary", self.manager).json()
        self.assertEqual(json.dumps(summary.get("offerings", summary), sort_keys=True, default=str),
                         json.dumps(after.get("offerings", after), sort_keys=True, default=str))
        # A second run starts from the watermark (with overlap) and only re-reads the tail.
        again = self.sync(job["job"]["connection_id"])
        self.assertLess(again["job"]["counts"]["seen"], c["seen"])
        self.assertEqual(again["job"]["counts"]["accepted"], 0)

    # ---------------------------------------------------------------- P09-I02
    def test_i02_interrupted_page_does_not_advance_checkpoint(self):
        cid = self.connect("I02 interrupted worker", scenario="interrupt")
        r = post(f"/api/v1/integrations/connections/{cid}/sync", self.steward)
        sid = r.json()["sync_job_id"]
        jobs.drain(["integration_sync"])  # attempt 1: crashes half-way through page 2
        mid = get(f"/api/v1/integrations/sync-jobs/{sid}", self.steward).json()
        self.assertEqual([p["page_no"] for p in mid["pages"]], [1], "only the fully committed page is checkpointed")
        wm = scalar("SELECT tiebreaker FROM source_watermark WHERE connection_id = :c", c=cid)
        self.assertEqual(wm, mid["pages"][0]["to_cursor"][1])
        self.assertEqual(mid["job"]["counts"]["seen"], 250, "no rows from the half-finished page were counted")
        self.assertEqual(scalar("SELECT count(*) FROM integration_discrepancy WHERE sync_job_id = :s AND sync_job_id IS NOT NULL", s=sid),
                         sum(1 for _ in mid["discrepancies"]))
        drain()  # attempt 2 resumes from the checkpoint
        done = get(f"/api/v1/integrations/sync-jobs/{sid}", self.steward).json()
        self.assertEqual(done["job"]["state"], "succeeded", done["job"])
        self.assertEqual(done["job"]["attempts"], 2)
        self.assertEqual([p["page_no"] for p in done["pages"]], list(range(1, len(done["pages"]) + 1)))
        self.assertEqual({p["attempt"] for p in done["pages"][1:]}, {2})
        self.assertTrue(done["job"]["reconciles"])
        self.assertEqual(done["job"]["counts"]["accepted"], 0)
        # A stale worker (old fence) cannot commit a page.
        with engine.begin() as c:
            self.assertRaises(jobs.StaleFence, __import__("app.modules.integrations", fromlist=["x"])._check_fence, c, done["job"]["job_id"], 1)

    # ---------------------------------------------------------------- P09-S01
    def test_s01_fail_closed(self):
        cid = scalar("SELECT id::text FROM integration_connection WHERE name = 'Synthetic ServiceNow · incidents'")
        self.assertEqual(get(f"/api/v1/integrations/connections/{cid}/health", self.other).status_code, 404)
        self.assertEqual(post(f"/api/v1/integrations/connections/{cid}/sync", self.other).status_code, 404)
        self.assertEqual(get("/api/v1/integrations/connections", self.lead).status_code, 403)
        self.assertEqual(post(f"/api/v1/integrations/connections/{cid}/sync", self.manager).status_code, 403)
        base = {"provider": "scripted", "table_name": "incident"}
        for body, code in (({**base, "name": "bad config 1", "credential_ref": "hunter2-plaintext"}, "PLAINTEXT_SECRET_REJECTED"),
                           ({**base, "name": "bad config 2", "fields": ["sys_id", "number", "sys_updated_on", "opened_at", "state", "u_offering", "caller_id"]}, "FIELD_NOT_ALLOWED"),
                           ({**base, "name": "bad config 3", "method": "POST"}, "WRITE_NOT_PERMITTED"),
                           ({**base, "name": "bad config 4", "write_back": True}, "WRITE_NOT_PERMITTED"),
                           ({**base, "name": "bad config 5", "table_name": "sys_user"}, "INVALID_TABLE"),
                           ({**base, "name": "bad config 6", "namespace": "other-instance"}, "UNKNOWN_NAMESPACE")):
            r = post("/api/v1/integrations/connections", self.steward, body)
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, code), r.text)
        cur = get("/api/v1/integrations/connections", self.steward).json()["items"]
        ver = next(i["version"] for i in cur if i["id"] == cid)
        self.assertEqual(put(f"/api/v1/integrations/connections/{cid}/configuration", self.steward, {"expected_version": ver - 1}).status_code, 409)
        # Live provider without separate approval: blocked before any call.
        os.environ[ "SN_SYNTH_TOKEN"] = SECRET
        os.environ["INTEGRATION_CREDENTIAL_REFS"] = "SN_SYNTH_TOKEN"  # deployment credential allow-list (P09 reconciliation)
        live = self.connect("S01 live", provider="servicenow_http", endpoint_ref="sn-test", credential_ref="env:SN_SYNTH_TOKEN")
        t = post(f"/api/v1/integrations/connections/{live}/test", self.steward).json()
        self.assertEqual(t["code"], "LIVE_NOT_APPROVED")
        self.assertEqual(self.sync(live)["job"]["error_code"], "LIVE_NOT_APPROVED")
        # Approved, but endpoint not allow-listed.
        os.environ["P15_LIVE_INTEGRATIONS_APPROVED"] = "1"
        try:
            os.environ["INTEGRATION_ENDPOINTS"] = json.dumps({"other": "https://example.invalid"})
            self.assertEqual(post(f"/api/v1/integrations/connections/{live}/test", self.steward).json()["code"], "ENDPOINT_NOT_ALLOWED")
            # Allow-listed loopback source: the adapter issues GET requests only, and the secret never surfaces.
            seen = []
            server = self._source(seen)
            os.environ["INTEGRATION_ENDPOINTS"] = json.dumps({"sn-test": f"http://127.0.0.1:{server.server_port}/api/now/table"})
            self.assertTrue(post(f"/api/v1/integrations/connections/{live}/test", self.steward).json()["ok"])
            job = self.sync(live)
            server.shutdown()
            self.assertEqual(job["job"]["state"], "succeeded", job["job"])
            self.assertEqual(job["job"]["counts"]["accepted"], 3)
            self.assertEqual({m for m, _ in seen}, {"GET"})
            self.assertTrue(all(a == f"Bearer {SECRET}" for _, a in seen))
            for path in ("/api/v1/integrations/connections", f"/api/v1/integrations/connections/{live}/reconciliation",
                         f"/api/v1/integrations/sync-jobs/{job['job']['id']}"):
                self.assertNotIn(SECRET, get(path, self.steward).text)
            self.assertEqual(scalar("SELECT count(*) FROM audit_event WHERE CAST(after_ref AS text) LIKE :s OR CAST(before_ref AS text) LIKE :s",
                                    s=f"%{SECRET}%"), 0)
        finally:
            for k in ("P15_LIVE_INTEGRATIONS_APPROVED", "INTEGRATION_ENDPOINTS", "SN_SYNTH_TOKEN"):
                os.environ.pop(k, None)

    @staticmethod
    def _source(seen):
        rows = [{"sys_id": f"{i:032x}", "number": f"INC80{i}", "sys_updated_on": f"2026-12-14T0{i}:00:00Z", "opened_at": "2026-12-13T09:00:00Z",
                 "state": "In Progress", "priority": "3 - Moderate", "u_offering": "identity", "u_organization": "demo", "u_instance": "synthetic",
                 "closed_at": "", "assignment_group": "", "short_description": "Loopback synthetic", "category": "", "sys_class_name": "incident"} for i in (1, 2, 3)]

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _deny(self):
                seen.append((self.command, self.headers.get("Authorization")))
                self.send_response(405); self.end_headers()  # noqa: E702
            do_POST = do_PUT = do_PATCH = do_DELETE = _deny

            def do_GET(self):
                seen.append(("GET", self.headers.get("Authorization")))
                m = re.search(r"sys_updated_on%3E([^%&]+(?:%3A[^%&]+)*)", self.path)
                ts = (m.group(1).replace("%3A", ":") if m else "")
                out = [r for r in rows if r["sys_updated_on"] > ts]
                body = json.dumps({"result": out, "total": len(rows)}).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)  # noqa: E702

        server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    # ---------------------------------------------------------------- P09-F01
    def test_f01_late_data_throttling_expired_auth(self):
        thr = self.sync(self.connect("F01 throttled source", scenario="throttle"))
        self.assertEqual(thr["job"]["state"], "succeeded", thr["job"])
        self.assertEqual(thr["job"]["retries"], 2)
        gave_up = self.sync(self.connect("F01 throttled, low retry budget", scenario="throttle", max_retries=1))
        self.assertEqual((gave_up["job"]["state"], gave_up["job"]["error_code"]), ("failed", "RATE_LIMITED"))
        cases = scalar("SELECT id::text FROM integration_connection WHERE name = 'Synthetic ServiceNow · cases'")
        h = get(f"/api/v1/integrations/connections/{cases}/health", self.steward).json()
        self.assertEqual((h["state"], h["last_job"]["error_code"]), ("blocked", "AUTH_EXPIRED"))
        self.assertEqual(scalar("SELECT max(attempts) FROM sync_job WHERE connection_id = :c", c=cases), 1, "auth failures are not retried")
        # Late data: a later read delivers 15 records updated after the earlier watermark; they become the current versions.
        late = self.connect("F01 late-arriving updates", scenario="late_data")
        first = self.sync(late)
        self.assertEqual(first["job"]["counts"]["accepted"], 15)
        hl = get(f"/api/v1/integrations/connections/{late}/health", self.steward).json()
        # Freshness follows the source lag against the policy threshold, so the expected state depends on today's date
        # relative to the fixed synthetic history: never "healthy" for a source older than the threshold.
        self.assertEqual(hl["state"], "stale" if hl["source_lag_hours"] > hl["freshness_threshold_hours"] else "healthy")
        self.assertEqual(hl["last_job"]["state"], "succeeded")
        self.assertGreater(hl["watermark"], "2026-12-15T18:00:00")
        self.assertIsNotNone(hl["source_lag_hours"])
        # Conflict on a second concurrent request
        r = post(f"/api/v1/integrations/connections/{late}/sync", self.steward)
        self.assertEqual(post(f"/api/v1/integrations/connections/{late}/sync", self.steward).status_code, 409)
        drain()
        # Disabled connection: blocked, no adapter call.
        ver = next(i["version"] for i in get("/api/v1/integrations/connections", self.steward).json()["items"] if i["id"] == late)
        self.assertEqual(put(f"/api/v1/integrations/connections/{late}/configuration", self.steward, {"expected_version": ver, "enabled": False}).status_code, 200)
        self.assertEqual(self.sync(late)["job"]["error_code"], "CONNECTION_DISABLED")
        self.assertEqual(get(f"/api/v1/integrations/connections/{late}/health", self.steward).json()["state"], "disabled")
        self.assertIsNotNone(r)


if __name__ == "__main__":
    unittest.main()
