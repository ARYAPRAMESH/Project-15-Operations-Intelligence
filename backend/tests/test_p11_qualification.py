"""P11 qualification checks P11-I01 and P11-S01.

P11-P01 (performance) and P11-R01 (backup/restore) are measured by tools/qualify_performance.py and
tools/qualify_recovery.py and recorded as evidence; P11-U01 is the multi-role browser walkthrough.

Reconciled against the accepted P10 baseline: routes are discovered from the delivered API contract
(`app.openapi()`), because this FastAPI version does not flatten included routers into `app.routes` (the
earlier discovery saw no routes, so its completeness guard could not fail); the P10 publication routes
join the sweeps; and governed publication is checked as disabled by default rather than absent.
"""
import inspect
import os
import unittest

from sqlalchemy import text

from app.db import engine
from app.main import app
from app.modules import integrations, portfolio
from app.modules import publication as pub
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
    "/publication/intents/{iid}": "publication_intent", "/publication/intents/{iid}/attempts": "publication_intent",
}
# Every state-changing route that names a resource -> the table holding it (P11-S01 cross-organization write sweep).
WRITE_TABLES = {
    "/admin/grants/{grant_id}": "role_grant", "/intake/profiles/{profile_id}/versions": "import_profile",
    "/intake/batches/{batch_id}/commit": "import_batch", "/findings/{finding_id}/review": "finding", "/findings/{finding_id}/decisions": "finding",
    "/interventions/{iid}/transitions": "intervention", "/interventions/{iid}/assignment": "intervention", "/interventions/{vid}/outcomes": "intervention",
    "/improvements/{iid}/knowledge-gaps": "improvement", "/improvements/{iid}/outcomes/{rev}/approve": "improvement",
    "/workforce/support-requests/{rid}/transitions": "support_request", "/leadership/scenarios/{sid}/versions": "scenario",
    "/leadership/reviews/{rid}/approve": "operating_review", "/leadership/reviews/{rid}/exports": "operating_review",
    "/integrations/connections/{cid}/configuration": "integration_connection", "/integrations/connections/{cid}/test": "integration_connection",
    "/integrations/connections/{cid}/sync": "integration_connection", "/publication/intents/{iid}/approvals": "publication_intent",
    "/publication/intents/{iid}/revoke": "publication_intent", "/publication/intents/{iid}/dispatch": "publication_intent",
    "/publication/intents/{iid}/reconcile": "publication_intent",
}


def contract_routes(methods):
    """(path, method) pairs of the delivered API contract with a resource placeholder, without the /api/v1 prefix."""
    return {(p.removeprefix("/api/v1"), m) for p, ms in app.openapi()["paths"].items() if "{" in p for m in ms if m in methods}


def rows(sql, **p):
    with engine.connect() as c:
        return c.execute(text(sql), p).mappings().all()


class P11Qualification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager, cls.leader, cls.auditor = login("manager@demo"), login("leader@demo"), login("auditor@demo")
        cls.foreign = [login(s, "other") for s in ("admin@other", "manager@other", "steward@other")]
        # Every swept resource must exist so no route is skipped silently.
        if not rows("SELECT 1 FROM review_brief LIMIT 1"):
            assert post("/api/v1/review-briefs", cls.manager, {"title": "P11 qualification brief", "window": 28}).status_code == 201
        # A synthetic publication record must exist so the P10 routes are actually probed. The deployment flag is
        # raised only for this seeding and restored, so every other check runs with publication disabled (default).
        if not rows("SELECT 1 FROM publication_intent LIMIT 1"):
            from app.seed_demo import seed_publications
            os.environ["P15_PUBLICATION_ENABLED"] = "1"
            try:
                with engine.begin() as c:
                    seed_publications(c)
            finally:
                os.environ.pop("P15_PUBLICATION_ENABLED", None)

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
        routes = {p for p, _ in contract_routes({"get"})}
        self.assertGreaterEqual(len(routes), 20, "route discovery must see the delivered API")
        missing = {p for p in routes if p not in ID_TABLES and "{key}" not in p}
        self.assertFalse(missing, f"new id routes must join the cross-scope sweep: {missing}")
        demo = rows("SELECT id FROM organization WHERE key = 'demo'")[0]["id"]
        checked = 0
        for path, table in ID_TABLES.items():
            ids = rows(f"SELECT id::text AS id FROM {table} WHERE org_id = :o LIMIT 1", o=demo)
            self.assertTrue(ids, f"no demo row to probe {path}")
            url = "/api/v1" + path.split("{")[0] + ids[0]["id"] + path.split("}", 1)[1]
            if "metrics" in path:
                url += "?measure=" + sorted(portfolio.EVIDENCE_MEASURES)[0]
            for h in self.foreign:
                r = client.get(url, headers=h)
                self.assertIn(r.status_code, (403, 404), f"{url} -> {r.status_code}")
                self.assertNotIn(ids[0]["id"], r.text.replace(url, ""))
            checked += 1
        self.assertEqual(checked, len(ID_TABLES))
        self.assertEqual(client.get("/api/v1/leadership/reviews").status_code, 401)

    def test_s01_cross_scope_sweep_every_write_route(self):
        """Another organization's admin, manager and steward cannot change a demo resource through any write route,
        with governed publication enabled so its own authorization (not the deployment switch) is what refuses."""
        routes = {p for p, _ in contract_routes({"post", "put", "patch", "delete"})}
        self.assertGreaterEqual(len(routes), 20, "route discovery must see the delivered API")
        missing = {p for p in routes if p not in WRITE_TABLES and "{key}" not in p}
        self.assertFalse(missing, f"new write routes must join the cross-organization sweep: {missing}")
        demo = rows("SELECT id FROM organization WHERE key = 'demo'")[0]["id"]
        tables = sorted(set(WRITE_TABLES.values()))

        def state():
            return {t: rows(f"SELECT md5(coalesce(string_agg(x::text, ',' ORDER BY x.id), '')) AS d FROM {t} x WHERE org_id = :o", o=demo)[0]["d"]
                    for t in tables}
        before, checked = state(), 0
        os.environ["P15_PUBLICATION_ENABLED"] = "1"
        try:
            for (path, method) in sorted(contract_routes({"post", "put", "patch", "delete"})):
                if "{key}" in path:
                    continue
                ids = rows(f"SELECT id::text AS id FROM {WRITE_TABLES[path]} WHERE org_id = :o LIMIT 1", o=demo)
                self.assertTrue(ids, f"no demo row to probe {path}")
                url = "/api/v1" + path.split("{")[0] + ids[0]["id"] + path.split("}", 1)[1].replace("{rev}", "1")
                for h in self.foreign:
                    r = client.request(method.upper(), url, headers={**h, "Idempotency-Key": "p11-cross-org"}, json={})
                    self.assertIn(r.status_code, (403, 404, 422), f"{method.upper()} {url} -> {r.status_code}")
                    self.assertNotIn(ids[0]["id"], r.text.replace(url, ""))
                checked += 1
        finally:
            os.environ.pop("P15_PUBLICATION_ENABLED", None)
        self.assertGreaterEqual(checked, 20)
        self.assertEqual(before, state(), "no demo-organization record may change")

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
        """Source adapters stay read-only; no ticket write-back route exists; governed publication (P10, synthetic
        target only) is disabled by default and refuses every effect-producing entry point."""
        for cls in integrations.ADAPTERS.values():
            public = {n for n, _ in inspect.getmembers(cls, inspect.isfunction) if not n.startswith("_")}
            self.assertEqual(public, {"describe", "fetch"}, cls.__name__)
        steward = login("steward@demo")
        for body in ({"method": "PATCH"}, {"write_back": True}, {"operations": ["update"]}):
            r = post("/api/v1/integrations/connections", steward, {"name": "write attempt", "provider": "scripted", "table_name": "incident", **body})
            self.assertEqual(r.json()["error"]["code"], "WRITE_NOT_PERMITTED")
        paths = list(app.openapi()["paths"])
        self.assertGreaterEqual(len(paths), 40, "route discovery must see the delivered API")
        self.assertFalse([p for p in paths if "write-back" in p or "writeback" in p])
        # P10 disabled by default: the deployment flag is unset here.
        self.assertFalse(pub.enabled())
        self.assertIs(pub.TARGET.__class__, pub.SyntheticTarget, "publication may only reach the synthetic target")
        iid = rows("SELECT id::text AS id FROM publication_intent LIMIT 1")[0]["id"]
        for path in ("/api/v1/publication/intents", f"/api/v1/publication/intents/{iid}/approvals",
                     f"/api/v1/publication/intents/{iid}/dispatch", f"/api/v1/publication/intents/{iid}/reconcile"):
            r = client.post(path, headers={**self.manager, "Idempotency-Key": "p11-disabled"}, json={"method": "read_back"})
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "PUBLICATION_DISABLED"), path)
        self.assertFalse(get("/api/v1/publication/intents", self.manager).json()["enabled"])


if __name__ == "__main__":
    unittest.main()
