"""P09 carry-forward of the accepted controls, and the P08 closure containment.

- Connections ingest records for every offering of the organization and their results (counts, discrepancies,
  canonical totals) span all offerings, so reading and managing integrations needs an ORGANIZATION-level grant,
  as data intake does since P02; an offering-scoped grant never widens to it (P01-FIND-001/002).
- A worker that no longer holds the job's fence cannot change the user-visible sync job (P02-FIND-002).
- A live credential reference resolves only names in the deployment's credential allow-list, and the HTTP adapter
  does not follow redirects, so a secret is sent only to the allow-listed endpoint.
- Scenario comparisons shown without organization-level workforce detail carry neither required staffing hours
  nor the number of specialists removed (P15-GAP-0008 residual path found at P08 closure).
"""
import json
import os
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

from sqlalchemy import text

from app import jobs
from app.db import engine
from app.modules import integrations
from tests.helpers import get, login, post, put

SECRET = "synthetic-test-token-0000"


def keys_deep(o, found=None):
    found = set() if found is None else found
    if isinstance(o, dict):
        for k, v in o.items():
            found.add(k)
            keys_deep(v, found)
    elif isinstance(o, list):
        for v in o:
            keys_deep(v, found)
    return found


def serve(handler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class P09AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.steward, cls.manager, cls.leader = login("admin@demo"), login("steward@demo"), login("manager@demo"), login("leader@demo")
        with engine.connect() as c:
            cls.cid = str(c.execute(text("SELECT id FROM integration_connection WHERE name = 'Synthetic ServiceNow · incidents'")).scalar_one())

    def member(self, *grants):
        subject = f"p09-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin, {"subject": subject, "display_name": "P09 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        return login(subject)

    def connect(self, name, **cfg):
        r = post("/api/v1/integrations/connections", self.steward, {"name": name, "provider": "scripted", "table_name": "incident", "page_size": 250, **cfg})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def test_integrations_need_organization_level_grants(self):
        reader = self.member(("operations_manager", "identity"))  # integrations.read for one offering
        for path in ("/api/v1/integrations/connections", f"/api/v1/integrations/connections/{self.cid}/health",
                     f"/api/v1/integrations/connections/{self.cid}/reconciliation"):
            self.assertEqual(get(path, reader).status_code, 403, path)
        steward = self.member(("data_steward", "identity"))  # integrations.manage for one offering
        self.assertEqual(post("/api/v1/integrations/connections", steward, {"name": "Scoped steward connection", "provider": "scripted",
                                                                          "table_name": "incident"}).status_code, 403)
        self.assertEqual(post(f"/api/v1/integrations/connections/{self.cid}/sync", steward).status_code, 403)
        self.assertEqual(post(f"/api/v1/integrations/connections/{self.cid}/test", steward).status_code, 403)
        self.assertEqual(put(f"/api/v1/integrations/connections/{self.cid}/configuration", steward, {"expected_version": 1, "enabled": False}).status_code, 403)
        with engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT count(*) FROM integration_connection WHERE name = 'Scoped steward connection'")).scalar_one(), 0)
            self.assertTrue(c.execute(text("SELECT enabled FROM integration_connection WHERE id = :c"), {"c": self.cid}).scalar_one())

    def test_stale_worker_cannot_change_the_sync_job(self):
        cid = self.connect("Stale worker check")
        sid = post(f"/api/v1/integrations/connections/{cid}/sync", self.steward).json()["sync_job_id"]
        with engine.begin() as c:
            job_id = str(c.execute(text("SELECT job_id FROM sync_job WHERE id = :s"), {"s": sid}).scalar_one())
            c.execute(text("UPDATE job SET not_before = now() WHERE id = :j"), {"j": job_id})
        with engine.begin() as c:  # worker A claims, then loses its lease to worker B
            c.execute(text("UPDATE job SET created_at = created_at - interval '10 years' WHERE id = :j"), {"j": job_id})
            first = jobs.claim(c, ["integration_sync"])
            self.assertEqual(str(first["id"]), job_id)
            c.execute(text("UPDATE job SET lease_until = now() - interval '1 second' WHERE id = :j"), {"j": job_id})
        with engine.begin() as c:
            second = jobs.claim(c, ["integration_sync"])
            self.assertEqual(str(second["id"]), job_id)
        with engine.begin() as c:
            c.execute(text("UPDATE integration_connection SET enabled = false WHERE id = :c"), {"c": cid})
        try:
            with self.assertRaises(jobs.StaleFence):
                integrations.run_sync(sid, job_id, first["fence"], first["attempt"])
            with engine.connect() as c:
                state = c.execute(text("SELECT state, error_code FROM sync_job WHERE id = :s"), {"s": sid}).one()
            self.assertEqual(tuple(state), ("queued", None))  # untouched by the stale worker
        finally:
            with engine.begin() as c:
                jobs.reject(c, job_id, second["fence"], "test cleanup", {})
                c.execute(text("UPDATE sync_job SET state = 'failed', error_code = 'TEST_CLEANUP' WHERE id = :s"), {"s": sid})

    def _live(self, name, credential_ref, endpoint):
        os.environ["P15_LIVE_INTEGRATIONS_APPROVED"] = "1"
        os.environ["INTEGRATION_ENDPOINTS"] = json.dumps({"sn-authz": endpoint})
        return self.connect(name, provider="servicenow_http", endpoint_ref="sn-authz", credential_ref=credential_ref)

    def tearDown(self):
        for k in ("P15_LIVE_INTEGRATIONS_APPROVED", "INTEGRATION_ENDPOINTS", "INTEGRATION_CREDENTIAL_REFS", "SN_AUTHZ_TOKEN"):
            os.environ.pop(k, None)

    def test_credential_reference_must_be_allow_listed(self):
        seen = []

        class Source(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append(self.headers.get("Authorization"))
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()  # noqa: E702
                self.wfile.write(b'{"result": [], "total": 0}')

        server = serve(Source)
        try:
            self.assertTrue(os.getenv("PGPASSWORD"))  # a deployment secret that is not an integration credential
            cid = self._live("Unlisted credential", "env:PGPASSWORD", f"http://127.0.0.1:{server.server_port}/api/now/table")
            t = post(f"/api/v1/integrations/connections/{cid}/test", self.steward).json()
            self.assertFalse(t["ok"])
            self.assertEqual(t["code"], "CREDENTIAL_NOT_ALLOWED")
            self.assertEqual(seen, [])
            item = next(i for i in get("/api/v1/integrations/connections", self.steward).json()["items"] if i["id"] == cid)
            self.assertFalse(item["credential"]["configured"])  # no oracle for arbitrary environment variables
            os.environ["SN_AUTHZ_TOKEN"], os.environ["INTEGRATION_CREDENTIAL_REFS"] = SECRET, "SN_AUTHZ_TOKEN"
            ok = self._live("Listed credential", "env:SN_AUTHZ_TOKEN", f"http://127.0.0.1:{server.server_port}/api/now/table")
            self.assertTrue(post(f"/api/v1/integrations/connections/{ok}/test", self.steward).json()["ok"])
            self.assertEqual(seen, [f"Bearer {SECRET}"])
        finally:
            server.shutdown()

    def test_redirects_are_not_followed(self):
        elsewhere = []

        class Other(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                elsewhere.append(self.headers.get("Authorization"))
                self.send_response(200); self.end_headers(); self.wfile.write(b"{}")  # noqa: E702

        other = serve(Other)

        class Redirecting(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(302); self.send_header("Location", f"http://127.0.0.1:{other.server_port}/steal"); self.end_headers()  # noqa: E702

        source = serve(Redirecting)
        try:
            os.environ["SN_AUTHZ_TOKEN"], os.environ["INTEGRATION_CREDENTIAL_REFS"] = SECRET, "SN_AUTHZ_TOKEN"
            cid = self._live("Redirecting source", "env:SN_AUTHZ_TOKEN", f"http://127.0.0.1:{source.server_port}/api/now/table")
            t = post(f"/api/v1/integrations/connections/{cid}/test", self.steward).json()
            self.assertFalse(t["ok"])
            self.assertEqual(elsewhere, [], "the credential was sent to a host outside the allow-list")
        finally:
            source.shutdown()
            other.shutdown()

    def test_scenario_view_withholds_requirement_and_removal_counts(self):
        r = post("/api/v1/leadership/scenarios", self.manager, {"title": "Two identity specialists absent", "assumption_source": "P08 residual check",
            "inputs": {"offering": "identity", "remove": [
                {"staff_ref": "S-ID-1", "start": "2026-11-24T08:00:00Z", "end": "2026-11-25T23:59:00Z"},
                {"staff_ref": "S-ID-2", "start": "2026-11-24T08:00:00Z", "end": "2026-11-25T23:59:00Z"}]}})
        self.assertEqual(r.status_code, 201, r.text)
        sid = r.json()["id"]
        seen = get(f"/api/v1/leadership/scenarios/{sid}/comparison", self.leader).json()
        self.assertNotIn("required_hours", keys_deep(seen))
        inputs = seen["versions"][0]["inputs"]
        self.assertEqual(inputs.get("remove", []), [], inputs)  # no per-person entries, so no count of people removed
        self.assertEqual(inputs["availability_reduced"], [{"start": "2026-11-24T08:00:00Z", "end": "2026-11-25T23:59:00Z"}])
        listed = get("/api/v1/leadership/scenarios", self.leader).json()
        self.assertNotIn("required_hours", keys_deep(listed))
        manager = get(f"/api/v1/leadership/scenarios/{sid}/comparison", self.manager).json()
        self.assertIn("required_hours", keys_deep(manager))  # authorized detail unchanged
        self.assertEqual(len(manager["versions"][0]["inputs"]["remove"]), 2)


if __name__ == "__main__":
    unittest.main()
