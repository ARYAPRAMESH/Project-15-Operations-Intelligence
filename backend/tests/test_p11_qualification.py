"""P11 qualification checks P11-I01 and P11-S01.

P11-P01 (performance) and P11-R01 (backup/restore) are measured by tools/qualify_performance.py and
tools/qualify_recovery.py and recorded as evidence; P11-U01 is the multi-role browser walkthrough.
"""
import inspect
import unittest

from sqlalchemy import text

from app.db import engine
from app.main import app
from app.modules import integrations, portfolio
from tests.helpers import client, get, login, post

# path placeholder -> table holding that resource (every one carries org_id)
ID_TABLES = {
    "/findings/{finding_id}/decision-context": "finding", "/findings/{finding_id}": "finding", "/interventions/{iid}": "intervention",
    "/improvement/recurrences/{gid}/evidence": "recurrence_group", "/improvements/{iid}": "improvement", "/improvements/{iid}/comparison": "improvement",
    "/intake/profiles/{profile_id}": "import_profile", "/intake/batches/{batch_id}": "import_batch", "/intake/batches/{batch_id}/preview": "import_batch",
    "/intake/batches/{batch_id}/rows": "import_batch", "/work-items/{record_id}/history": "source_record", "/integrations/sync-jobs/{sid}": "sync_job",
    "/integrations/connections/{cid}/reconciliation": "integration_connection", "/integrations/connections/{cid}/health": "integration_connection",
    "/investigations/{run_id}": "investigation_run", "/investigations/{run_id}/evidence": "investigation_run", "/leadership/scenarios/{sid}/comparison": "scenario",
    "/leadership/reviews/{rid}": "operating_review", "/leadership/exports/{eid}": "export_artifact", "/portfolio/metrics/{snapshot_id}/evidence": "metric_snapshot",
    "/review-briefs/{brief_id}": "review_brief", "/workforce/support-requests/{rid}": "support_request",
}


def rows(sql, **p):
    with engine.connect() as c:
        return c.execute(text(sql), p).mappings().all()


class P11Qualification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager, cls.leader, cls.auditor = login("manager@demo"), login("leader@demo"), login("auditor@demo")
        cls.foreign = [login(s, "other") for s in ("admin@other", "manager@other", "steward@other")]

    # ---------------------------------------------------------------- P11-I01
    def test_i01_cross_phase_trace(self):
        """Approved outcome -> plan -> improvement -> intervention -> decision -> finding -> run -> evidence -> source record -> import batch."""
        trace = rows("""
            SELECT oa.id AS outcome, oa.result, bp.id AS plan, bp.policy_version, im.id AS improvement, iv.id AS intervention,
                   d.id AS decision, f.id AS finding, r.id AS run, r.cutoff, r.policy_id, f.org_id
            FROM outcome_assessment oa JOIN baseline_plan bp ON bp.id = oa.plan_id JOIN improvement im ON im.id = bp.improvement_id
            JOIN intervention iv ON iv.id = im.intervention_id JOIN decision d ON d.id = iv.decision_id JOIN finding f ON f.id = iv.finding_id
            JOIN investigation_run r ON r.id = f.run_id WHERE oa.state = 'approved'""")
        self.assertTrue(trace, "a seeded approved outcome must exist")
        t = trace[0]
        for k, v in t.items():
            self.assertIsNotNone(v, k)
        ev = rows("""SELECT e.provider_version, sr.org_id, b.cutoff AS batch_cutoff, b.state FROM evidence_ref e
                     JOIN source_record sr ON sr.id = e.record_id JOIN record_observation o ON o.record_id = sr.id AND o.provider_version = e.provider_version
                     JOIN import_batch b ON b.id = o.batch_id WHERE e.run_id = :r""", r=t["run"])
        self.assertTrue(ev, "investigation evidence must resolve to source observations")
        for e in ev:
            self.assertEqual(e["org_id"], t["org_id"])
            self.assertLessEqual(e["provider_version"], t["cutoff"], "evidence cannot postdate the run cut-off")
            self.assertEqual(e["state"], "committed")
        targets = {str(t[k]) for k in ("outcome", "improvement", "intervention", "decision", "finding", "run")}
        audited = {r["target_id"] for r in rows("SELECT DISTINCT target_id FROM audit_event WHERE target_id = ANY(:t)", t=list(targets))}
        self.assertGreaterEqual(len(audited), 4, f"audited steps: {audited}")
        # The same chain is reachable through the delivered API for the manager and read-only for the auditor.
        self.assertEqual(get(f"/api/v1/improvements/{t['improvement']}", self.manager).status_code, 200)
        self.assertEqual(get(f"/api/v1/investigations/{t['run']}/evidence", self.manager).status_code, 200)
        self.assertEqual(get(f"/api/v1/findings/{t['finding']}", self.auditor).status_code, 200)

    # ---------------------------------------------------------------- P11-S01
    def test_s01_cross_scope_sweep_every_resource_route(self):
        routes = {r.path.removeprefix("/api/v1") for r in app.routes if "{" in getattr(r, "path", "") and "GET" in (getattr(r, "methods", None) or ())}
        missing = {p for p in routes if p not in ID_TABLES and "{key}" not in p}
        self.assertFalse(missing, f"new id routes must join the cross-scope sweep: {missing}")
        demo = rows("SELECT id FROM organization WHERE key = 'demo'")[0]["id"]
        checked = 0
        for path, table in ID_TABLES.items():
            ids = rows(f"SELECT id::text AS id FROM {table} WHERE org_id = :o LIMIT 1", o=demo)
            if not ids:
                continue
            url = "/api/v1" + path.split("{")[0] + ids[0]["id"] + path.split("}", 1)[1]
            if "metrics" in path:
                url += "?measure=" + sorted(portfolio.EVIDENCE_MEASURES)[0]
            for h in self.foreign:
                r = client.get(url, headers=h)
                self.assertIn(r.status_code, (403, 404), f"{url} -> {r.status_code}")
                self.assertNotIn(ids[0]["id"], r.text.replace(url, ""))
            checked += 1
        self.assertGreaterEqual(checked, 18)
        self.assertEqual(client.get("/api/v1/leadership/reviews").status_code, 401)

    def test_s01_revoked_grant_fails_closed_immediately(self):
        export = rows("SELECT id::text AS id FROM export_artifact LIMIT 1")[0]["id"]
        self.assertEqual(get(f"/api/v1/leadership/exports/{export}", self.leader).status_code, 200)
        with engine.begin() as c:
            c.execute(text("""UPDATE role_grant SET valid_to = now() WHERE principal_id = (SELECT id FROM principal WHERE subject = 'leader@demo')
                              AND role = 'leadership'"""))
        try:
            for path in (f"/api/v1/leadership/exports/{export}", "/api/v1/leadership/reviews", "/api/v1/portfolio/summary"):
                self.assertIn(get(path, self.leader).status_code, (401, 403), path)
        finally:
            with engine.begin() as c:
                c.execute(text("""UPDATE role_grant SET valid_to = NULL WHERE principal_id = (SELECT id FROM principal WHERE subject = 'leader@demo')
                                  AND role = 'leadership'"""))
        self.assertEqual(get(f"/api/v1/leadership/exports/{export}", self.leader).status_code, 200)

    def test_s01_external_write_back_disabled(self):
        """P10 is not authorized: no adapter can issue a write, and no route accepts one."""
        for cls in integrations.ADAPTERS.values():
            public = {n for n, _ in inspect.getmembers(cls, inspect.isfunction) if not n.startswith("_")}
            self.assertEqual(public, {"describe", "fetch"}, cls.__name__)
        steward = login("steward@demo")
        for body in ({"method": "PATCH"}, {"write_back": True}, {"operations": ["update"]}):
            r = post("/api/v1/integrations/connections", steward, {"name": "write attempt", "provider": "scripted", "table_name": "incident", **body})
            self.assertEqual(r.json()["error"]["code"], "WRITE_NOT_PERMITTED")
        self.assertFalse([r.path for r in app.routes if "write-back" in getattr(r, "path", "") or "writeback" in getattr(r, "path", "")])


if __name__ == "__main__":
    unittest.main()
