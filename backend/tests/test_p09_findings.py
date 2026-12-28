"""P09 reviewer findings P09-FIND-001..004 (bounded verification; loopback sources only, no live access).

The loopback source emulates the ServiceNow Table API contract the adapter relies on: an encoded query in which
`^` (AND) binds more loosely than `^OR`, `^NQ` joins whole queries, `ORDERBY` sorts, and `sysparm_limit` caps the
page. Its rows belong to ANOTHER organization, so every row is rejected as FOREIGN_ORGANIZATION and nothing is
ingested: the checks judge cursor progression, retries and states without changing the seeded evidence.
"""
import json
import os
import time
from datetime import timezone
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from sqlalchemy import text

from app import jobs
from app.db import engine
from app.modules import integrations
from tests.helpers import get, login, post, put

TOKEN = "synthetic-test-token-p09f"


def drain_all():
    """Run integration syncs to completion, including retries that are normally delayed by back-off."""
    for _ in range(6):
        with engine.begin() as c:
            c.execute(text("UPDATE job SET not_before = now() WHERE kind = 'integration_sync' AND state = 'queued'"))
        if not jobs.drain(["integration_sync"]):
            break


def matches(row, cond):
    for op in (">=", "<=", ">", "<", "="):
        if op in cond:
            field, value = cond.split(op, 1)
            have = str(row.get(field, ""))
            return {">=": have >= value, "<=": have <= value, ">": have > value, "<": have < value, "=": have == value}[op]
    return False


def select(rows, query):
    """Documented encoded-query semantics: NQ = OR of queries; within a query, ^OR groups bind before ^ (AND)."""
    out = []
    for q in query.split("^NQ"):
        terms = [t for t in q.split("^") if t and not t.startswith("ORDERBY")]
        groups = []
        for t in terms:
            if t.startswith("OR") and groups:
                groups[-1].append(t[2:])
            else:
                groups.append([t])
        out += [r for r in rows if all(any(matches(r, c) for c in g) for g in groups) and r not in out]
    return sorted(out, key=lambda r: (r.get("sys_updated_on", ""), r.get("sys_id", "")))


class Source:
    def __init__(self):
        self.rows, self.mode, self.requests, self.script = [], "normal", [], []
        source = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                source.requests.append(q.get("sysparm_query", [""])[0])
                step = source.script.pop(0) if source.script else source.mode
                if step == "reset":
                    self.connection.close()
                    return
                if step == "slow":
                    time.sleep(16)
                if step in ("503", "502", "401"):
                    self.send_response(int(step)); self.send_header("Retry-After", "0"); self.end_headers()  # noqa: E702
                    return
                if step == "malformed":
                    self.send_response(200); self.end_headers(); self.wfile.write(b"<html>maintenance</html>")  # noqa: E702
                    return
                limit = int(q.get("sysparm_limit", ["10"])[0])
                if len(source.requests) > 40:  # safety stop so an unbounded client cannot hang the test
                    page = []
                elif step == "as_delivered":  # the stored rows exactly as delivered, then an empty page
                    page = source.rows if len(source.requests) == 1 else []
                elif step == "repeat":
                    page = sorted(source.rows, key=lambda r: (r["sys_updated_on"], r["sys_id"]))[:limit]
                else:
                    page = select(source.rows, q.get("sysparm_query", [""])[0])[:limit]
                    if step == "unordered":
                        page = list(reversed(page))
                body = json.dumps({"result": page}).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)  # noqa: E702

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/api/now/table"


def foreign_rows(spec):
    """Rows of another organization (rejected on ingest) with the given (sys_updated_on, sys_id) cursors."""
    base = dict(integrations.scripted_dataset()[0][0])
    return [{**base, "sys_id": sid, "number": f"INC-P09F-{i:03d}", "sys_updated_on": ts, "u_organization": "other"} for i, (ts, sid) in enumerate(spec)]


class P09Findings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steward = login("steward@demo")
        cls.source = Source()
        cls.saved = {k: getattr(integrations, k, None) for k in ("HTTP_TIMEOUT", "BACKOFF_SECONDS")}
        integrations.HTTP_TIMEOUT, integrations.BACKOFF_SECONDS = 1.0, 0.01

    @classmethod
    def tearDownClass(cls):
        cls.source.server.shutdown()
        for k, v in cls.saved.items():
            if v is not None:
                setattr(integrations, k, v)

    def setUp(self):
        os.environ.update({"P15_LIVE_INTEGRATIONS_APPROVED": "1", "INTEGRATION_ENDPOINTS": json.dumps({"loop": self.source.url}),
                           "INTEGRATION_CREDENTIAL_REFS": "P09F_TOKEN", "P09F_TOKEN": TOKEN})
        self.source.rows, self.source.mode, self.source.requests, self.source.script = [], "normal", [], []

    def tearDown(self):
        for k in ("P15_LIVE_INTEGRATIONS_APPROVED", "INTEGRATION_ENDPOINTS", "INTEGRATION_CREDENTIAL_REFS", "P09F_TOKEN"):
            os.environ.pop(k, None)

    def live(self, name, **cfg):
        r = post("/api/v1/integrations/connections", self.steward, {"name": name, "provider": "servicenow_http", "endpoint_ref": "loop",
                 "credential_ref": "env:P09F_TOKEN", "table_name": "incident", "page_size": 10, "overlap_minutes": 0, **cfg})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def run_sync(self, cid):
        r = post(f"/api/v1/integrations/connections/{cid}/sync", self.steward)
        self.assertEqual(r.status_code, 202, r.text)
        drain_all()
        return get(f"/api/v1/integrations/sync-jobs/{r.json()['sync_job_id']}", self.steward).json()

    def health(self, cid):
        return get(f"/api/v1/integrations/connections/{cid}/health", self.steward).json()

    # ------------------------------------------------------------ P09-FIND-001 configuration version consistency
    def test_find001_configuration_change_after_queueing(self):
        cid = post("/api/v1/integrations/connections", self.steward, {"name": "F001 version check", "provider": "scripted",
                                                                     "table_name": "incident", "page_size": 250}).json()["id"]
        sid = post(f"/api/v1/integrations/connections/{cid}/sync", self.steward).json()["sync_job_id"]  # queued with version 1
        v = next(i["version"] for i in get("/api/v1/integrations/connections", self.steward).json()["items"] if i["id"] == cid)
        r = put(f"/api/v1/integrations/connections/{cid}/configuration", self.steward, {"expected_version": v, "table_name": "sn_customerservice_case"})
        self.assertEqual(r.status_code, 200, r.text)  # no checkpoint yet: the table may still change
        drain_all()
        job = get(f"/api/v1/integrations/sync-jobs/{sid}", self.steward).json()["job"]
        self.assertEqual((job["state"], job["error_code"]), ("blocked", "CONFIGURATION_CHANGED"), job)
        self.assertEqual(job["pages"], 0)  # nothing read with a configuration other than the recorded version
        done = self.run_sync(cid)["job"]  # a new request records the current version and runs
        self.assertEqual((done["state"], done["connection_version"]), ("succeeded", v + 1), done)
        cur = next(i for i in get("/api/v1/integrations/connections", self.steward).json()["items"] if i["id"] == cid)
        for change in ({"table_name": "incident"}, {"provider": "servicenow_http", "endpoint_ref": "loop", "credential_ref": "env:P09F_TOKEN"}):
            r = put(f"/api/v1/integrations/connections/{cid}/configuration", self.steward, {"expected_version": cur["version"], **change})
            self.assertIn(r.status_code, (409, 422), r.text)  # a checkpoint is never reused for another table or source
            self.assertIn(r.json()["error"]["code"], ("CHECKPOINT_BOUND", "PROVIDER_IMMUTABLE"))
        after = next(i for i in get("/api/v1/integrations/connections", self.steward).json()["items"] if i["id"] == cid)
        self.assertEqual((after["table_name"], after["provider"], after["version"]), ("sn_customerservice_case", "scripted", cur["version"]))

    # ------------------------------------------------------------ P09-FIND-002 terminal failure and recovery
    def test_find002_unexpected_failure_exhausts_retries(self):
        self.source.rows = foreign_rows([(f"2026-12-01T00:{m:02d}:00Z", f"a{m:03d}") for m in range(25)])
        cid = self.live("F002 terminal failure")
        original = integrations.HttpTableAdapter.fetch
        calls = {"n": 0}

        def flaky(adapter, after, limit):
            calls["n"] += 1
            if after[0] > "2026-12-01T00:05:00Z":  # first page commits, then every later read fails unexpectedly
                raise RuntimeError("unexpected adapter fault Bearer " + TOKEN)
            return original(adapter, after, limit)

        integrations.HttpTableAdapter.fetch = flaky
        try:
            job = self.run_sync(cid)["job"]
        finally:
            integrations.HttpTableAdapter.fetch = original
        self.assertEqual(job["state"], "failed", job)  # an accurate terminal state, not "running"
        self.assertEqual(job["error_code"], "WORKER_ERROR")
        self.assertNotIn(TOKEN, json.dumps(job))
        self.assertNotEqual(self.health(cid)["state"], "syncing")
        with engine.connect() as c:
            pages = c.execute(text("SELECT count(*) FROM sync_page WHERE sync_job_id = :s"), {"s": job["id"]}).scalar_one()
            wm = c.execute(text("SELECT updated_at FROM source_watermark WHERE connection_id = :c"), {"c": cid}).scalar_one()
        self.assertEqual(pages, 1)  # the committed page and its checkpoint are kept
        self.assertEqual(wm.astimezone(timezone.utc).strftime("%H:%M"), "00:09")
        again = self.run_sync(cid)["job"]  # a later authorized sync proceeds from the checkpoint
        self.assertEqual(again["state"], "succeeded", again)
        self.assertEqual(again["counts"]["seen"], 16)  # resumes at the watermark timestamp, so the watermark row replays

    def test_find002_worker_lost_on_final_attempt(self):
        cid = post("/api/v1/integrations/connections", self.steward, {"name": "F002 worker lost", "provider": "scripted",
                                                                     "table_name": "incident", "page_size": 250}).json()["id"]
        sid = post(f"/api/v1/integrations/connections/{cid}/sync", self.steward).json()["sync_job_id"]
        with engine.begin() as c:  # two workers claim and die without reporting (lease expiry, attempts exhausted)
            job_id = c.execute(text("SELECT job_id FROM sync_job WHERE id = :s"), {"s": sid}).scalar_one()
            c.execute(text("UPDATE job SET attempt = max_attempts, state = 'running', lease_until = now() - interval '1 minute', fence = fence + 2 WHERE id = :j"),
                      {"j": job_id})
            c.execute(text("UPDATE sync_job SET state = 'running' WHERE id = :s"), {"s": sid})
        self.assertEqual(self.health(cid)["state"], "failed")
        self.assertEqual(post(f"/api/v1/integrations/connections/{cid}/sync", self.steward).status_code, 202)  # recovery is possible
        drain_all()
        with engine.connect() as c:
            lost = c.execute(text("SELECT state, error_code FROM sync_job WHERE id = :s"), {"s": sid}).one()
        self.assertEqual(tuple(lost), ("failed", "WORKER_LOST"))

    def test_find002_connection_list_reports_the_same_health_as_the_health_view(self):
        # The list must not call a connection healthy when its source is stale or its last run failed or was lost.
        items = get("/api/v1/integrations/connections", self.steward).json()["items"]
        self.assertTrue(items)
        for c in items:
            h = self.health(c["id"])
            self.assertEqual(c.get("health", {}).get("state"), h["state"], c["name"])

    # ------------------------------------------------------------ P09-FIND-003 pagination and watermark integrity
    def test_find003_repeated_full_pages_are_bounded(self):
        self.source.rows = foreign_rows([(f"2026-12-02T00:{m:02d}:00Z", f"b{m:03d}") for m in range(25)])
        self.source.mode = "repeat"
        job = self.run_sync(self.live("F003 repeated pages"))["job"]
        self.assertEqual((job["state"], job["error_code"]), ("failed", "NON_PROGRESSING_SOURCE"), job)
        self.assertLessEqual(len(self.source.requests), 3)

    def test_find003_unordered_page_is_refused(self):
        self.source.rows = foreign_rows([(f"2026-12-03T00:{m:02d}:00Z", f"c{m:03d}") for m in range(25)])
        self.source.mode = "unordered"
        job = self.run_sync(self.live("F003 unordered"))["job"]
        self.assertEqual((job["state"], job["error_code"]), ("failed", "UNORDERED_PAGE"), job)
        self.assertEqual(job["pages"], 0)

    def test_find003_equal_timestamps_and_tiebreakers(self):
        # 15 rows share one timestamp; 15 later rows have SMALLER sys_ids. Page size 10.
        spec = [("2026-12-04T00:00:00Z", f"m{i:03d}") for i in range(15)] + [("2026-12-04T00:01:00Z", f"a{i:03d}") for i in range(15)]
        self.source.rows = foreign_rows(spec)
        cid = self.live("F003 equal timestamps")
        job = self.run_sync(cid)["job"]
        self.assertEqual(job["state"], "succeeded", job)
        self.assertEqual(job["counts"]["seen"], 30, "rows after an equal-timestamp page boundary were skipped")
        with engine.connect() as c:
            wm = c.execute(text("SELECT updated_at, tiebreaker FROM source_watermark WHERE connection_id = :c"), {"c": cid}).one()
        self.assertEqual((wm[0].astimezone(timezone.utc).strftime("%H:%M"), wm[1]), ("00:01", "a014"))

    def test_find003_overlap_never_moves_the_watermark_back(self):
        self.source.rows = foreign_rows([(f"2026-12-05T00:{m:02d}:00Z", f"d{m:03d}") for m in range(12)])
        cid = self.live("F003 overlap", overlap_minutes=30)
        self.assertEqual(self.run_sync(cid)["job"]["state"], "succeeded")
        again = self.run_sync(cid)["job"]  # the overlap scan revisits all 12 rows
        self.assertEqual((again["state"], again["counts"]["seen"]), ("succeeded", 12))
        with engine.connect() as c:
            wm = c.execute(text("SELECT updated_at, tiebreaker FROM source_watermark WHERE connection_id = :c"), {"c": cid}).one()
        self.assertEqual((wm[0].astimezone(timezone.utc).strftime("%H:%M"), wm[1]), ("00:11", "d011"))

    def test_find003_missing_or_malformed_cursor_fields(self):
        for name, broken in (("F003 missing cursor", lambda r: {k: v for k, v in r.items() if k != "sys_updated_on"}),
                             ("F003 malformed cursor", lambda r: {**r, "sys_updated_on": "yesterday"}),
                             ("F003 missing sys_id", lambda r: {k: v for k, v in r.items() if k != "sys_id"})):
            rows = foreign_rows([(f"2026-12-06T00:{m:02d}:00Z", f"e{m:03d}") for m in range(5)])
            rows[-1] = broken(rows[-1])
            self.source.rows, self.source.mode, self.source.requests = rows, "as_delivered", []
            job = self.run_sync(self.live(name))["job"]
            self.assertEqual((job["state"], job["error_code"]), ("failed", "MALFORMED_SOURCE_RECORD"), (name, job))
            self.assertEqual(job["pages"], 0)

    # ------------------------------------------------------------ P09-FIND-004 transient failure classification
    def _transient(self, name, script, **cfg):
        self.source.rows = foreign_rows([(f"2026-12-07T00:{m:02d}:00Z", f"f{m:03d}") for m in range(3)])
        self.source.script = list(script)
        return self.run_sync(self.live(name, **cfg))["job"]

    def test_find004_temporary_503_is_retried(self):
        job = self._transient("F004 503 once", ["503"])
        self.assertEqual((job["state"], job["retries"]), ("succeeded", 1), job)

    def test_find004_persistent_503_ends_after_bounded_retries(self):
        job = self._transient("F004 503 always", ["503"] * 10, max_retries=2)
        self.assertEqual((job["state"], job["error_code"], job["retries"], job["attempts"]), ("failed", "SOURCE_UNAVAILABLE", 3, 1), job)

    def test_find004_network_interruption_is_retried(self):
        job = self._transient("F004 reset once", ["reset"])
        self.assertEqual((job["state"], job["retries"]), ("succeeded", 1), job)

    def test_find004_timeout_is_retried(self):
        job = self._transient("F004 timeout once", ["slow"])
        self.assertEqual((job["state"], job["retries"]), ("succeeded", 1), job)

    def test_find004_malformed_response_is_not_retried(self):
        job = self._transient("F004 malformed", ["malformed"] * 5)
        self.assertEqual((job["state"], job["error_code"], job["retries"], job["attempts"]), ("failed", "MALFORMED_RESPONSE", 0, 1), job)

    def test_find004_rejected_credential_is_not_retried(self):
        job = self._transient("F004 rejected credential", ["401"] * 5)
        self.assertEqual((job["state"], job["error_code"], job["retries"], job["attempts"]), ("blocked", "AUTH_EXPIRED", 0, 1), job)
        self.assertEqual(len(self.source.requests), 1)


if __name__ == "__main__":
    unittest.main()
