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

    def test_i01_fresh_business_journey(self):
        """P11-I01 executed fresh, end to end, through the delivered API: a steward uploads and commits new records; an
        investigation of that offering retrieves them as evidence; the finding is reviewed and approved into an
        intervention; the intervention is completed; its outcome is measured, submitted and approved by a second
        manager. The approved outcome then traces back to the exact batch uploaded at the start."""
        import io
        import uuid
        from datetime import datetime, timedelta, timezone
        from app import jobs
        steward, manager2 = login("steward@demo"), login("manager2@demo")
        tag = uuid.uuid4().hex[:6].upper()
        profile = next(p["id"] for p in get("/api/v1/intake/profiles", steward).json()["items"] if p["record_type"] == "work_item")
        header = "organization,instance,record_type,source_id,offering,opened_at,source_updated_at,status,resolver,priority,title\n"
        body = "".join(f"demo,synthetic,incident,A{tag}{n},developer,2026-12-0{n}T08:00:00Z,2026-12-0{n}T12:00:00Z,Closed,developer,P3,"
                       f"P11 fresh journey item {n}\n" for n in range(1, 4))
        staged = client.post("/api/v1/intake/batches", headers=steward, data={"profile_id": profile, "cutoff": "2026-12-15T23:00:00Z"},
                             files={"file": ("p11-journey.csv", io.BytesIO((header + body).encode()), "text/csv")})
        self.assertEqual(staged.status_code, 201, staged.text)
        batch = staged.json()["id"]
        self.assertEqual(client.post(f"/api/v1/intake/batches/{batch}/commit", headers={**steward, "Idempotency-Key": uuid.uuid4().hex},
                                     json={"preview_version": 1}).status_code, 202)
        jobs.drain(["intake_commit"])
        self.assertEqual(get(f"/api/v1/intake/batches/{batch}", steward).json()["batch"]["state"], "committed")
        # Investigation (P04): the fixture investigator reads closed items by source id, so the new records are retrieved.
        run = post("/api/v1/investigations", self.manager, {"offering": "developer", "question": "P11 fresh journey"}).json()["id"]
        jobs.drain(["investigation"])
        detail = get(f"/api/v1/investigations/{run}", self.manager).json()
        fid = detail["finding"]["id"]
        cited = rows("""SELECT DISTINCT o.batch_id::text AS b FROM evidence_ref e JOIN record_observation o ON o.record_id = e.record_id
                        AND o.provider_version = e.provider_version WHERE e.run_id = :r""", r=run)
        self.assertIn(batch, {c["b"] for c in cited}, "the investigation must retrieve the freshly committed records as evidence")
        # Review and decision (P04, P05) -> intervention.
        self.assertEqual(post(f"/api/v1/findings/{fid}/review", self.manager, {"decision": "accept", "reason": "P11 evidence checked",
                                                                              "expected_revision": 1}).status_code, 200)
        due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        dec = client.post(f"/api/v1/findings/{fid}/decisions", headers={**self.manager, "Idempotency-Key": uuid.uuid4().hex},
                          json={"kind": "approve", "reason": "P11 fresh journey approval", "expected_revision": 2,
                                "intervention": {"title": "P11 fresh journey intervention", "owner_team": "developer", "due_at": due, "review_at": due}})
        self.assertEqual(dec.status_code, 201, dec.text)
        iv = dec.json()["intervention_id"]
        # Improvement tracking and follow-up (P06): complete, measure, submit, independently approve.
        imp = post("/api/v1/improvements", self.manager, {"intervention_id": iv, "metric": "reassignment_rate", "change_at": "2026-11-17T18:00:00Z"})
        self.assertEqual(imp.status_code, 201, imp.text)
        for to, v in (("in_progress", 1), ("completed", 2)):
            self.assertEqual(post(f"/api/v1/interventions/{iv}/transitions", self.manager, {"to": to, "reason": "P11 fresh journey", "expected_version": v}).status_code, 200)
        out = client.post(f"/api/v1/interventions/{iv}/outcomes", headers={**self.manager, "Idempotency-Key": uuid.uuid4().hex}, json={"note": "P11 fresh journey"})
        self.assertEqual(out.status_code, 201, out.text)
        # Approved by a second manager. The approved P06 contract requires outcome-approval authority for the offering
        # (P06-S01), not a different person from the submitter; that observation is recorded as P15-GAP-0025.
        appr = post(f"/api/v1/improvements/{imp.json()['id']}/outcomes/1/approve", manager2, {})
        self.assertEqual((appr.status_code, appr.json().get("state")), (200, "approved"), appr.text)
        # Trace the approved outcome back to the batch uploaded at the start of this journey.
        trace = rows("""SELECT DISTINCT o.batch_id::text AS b, b.state, r.cutoff, oa.state AS outcome FROM outcome_assessment oa
            JOIN baseline_plan bp ON bp.id = oa.plan_id JOIN improvement im ON im.id = bp.improvement_id
            JOIN intervention iv ON iv.id = im.intervention_id JOIN finding f ON f.id = iv.finding_id
            JOIN investigation_run r ON r.id = f.run_id JOIN evidence_ref e ON e.run_id = r.id
            JOIN record_observation o ON o.record_id = e.record_id AND o.provider_version = e.provider_version
            JOIN import_batch b ON b.id = o.batch_id WHERE iv.id = :iv AND oa.state = 'approved'""", iv=iv)
        self.assertIn(batch, {t["b"] for t in trace})
        self.assertTrue(all(t["state"] == "committed" for t in trace))
        steps = {r["action"] for r in rows("""SELECT DISTINCT action FROM audit_event WHERE target_id = ANY(:t)""",
                                           t=[batch, run, fid, iv, imp.json()["id"]])}
        self.assertGreaterEqual(len(steps), 5, f"each journey step is audited: {sorted(steps)}")
        self.__class__.fresh_journey = {"batch": batch, "run": run, "finding": fid, "intervention": iv, "improvement": imp.json()["id"], "audited_actions": sorted(steps)}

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
        """P11-S01, valid-payload form. For every state-changing route that names a resource: a payload that passes
        validation is sent by four foreign-organization roles (admin, manager, steward, leadership) and must be refused
        by authorization (403/404, never 422), with at least one 404 from the organization-scope lookup of a role that
        holds the capability; every demo-organization record and the synthetic publication target stay unchanged; then
        the SAME request by an authorized demo-organization role passes authorization and validation (2xx, or 409 for a
        business-state precondition), proving the payload was valid and the refusal was the organization boundary.
        Governed publication is enabled for this check only, so its own authorization (not the switch) is exercised."""
        routes = {p for p, _ in contract_routes({"post", "put", "patch", "delete"})}
        self.assertGreaterEqual(len(routes), 20, "route discovery must see the delivered API")
        missing = {p for p in routes if p not in WRITE_TABLES and "{key}" not in p}
        self.assertFalse(missing, f"new write routes must join the cross-organization sweep: {missing}")
        demo = rows("SELECT id FROM organization WHERE key = 'demo'")[0]["id"]
        admin_demo, admin_other = login("admin@demo"), login("admin@other", "other")
        for h, subject in ((admin_other, "p11-leader@other"), (admin_demo, "p11-sweep@demo")):
            r = post("/api/v1/admin/memberships", h, {"subject": subject, "display_name": "P11 sweep",
                                                         "role": "leadership" if "other" in subject else "auditor", "scope_key": None})
            self.assertIn(r.status_code, (201, 409), r.text)
        foreign = [*self.foreign, login("p11-leader@other", "other")]
        actors = {s: login(s) for s in ("admin@demo", "manager@demo", "manager2@demo", "steward@demo", "leader@demo")}

        def one(sql, **p):
            return rows(sql, o=demo, **p)[0]

        def version_of(table, i):
            return rows(f"SELECT version FROM {table} WHERE id = :i", i=i)[0]["version"]
        team = one("SELECT key FROM team WHERE org_id = :o ORDER BY key LIMIT 1")["key"]
        open_iv = one("SELECT id::text AS id, status, version FROM intervention WHERE org_id = :o AND status NOT IN ('completed','cancelled') ORDER BY created_at LIMIT 1")
        from app.modules.decisions import TRANSITIONS
        to_iv = sorted(TRANSITIONS[open_iv["status"]])[0]
        intents = {r["status"]: r["id"] for r in rows("SELECT DISTINCT ON (status) status, id::text AS id FROM publication_intent WHERE org_id = :o ORDER BY status, created_at", o=demo)}
        any_intent = next(iter(intents.values()))
        # route -> (resource id, extra path value, demo actor, payload)
        plan = {
            "/admin/grants/{grant_id}": lambda: (lambda g: (g["id"], None, "admin@demo", {"expected_version": g["version"], "action": "revoke"}))(
                one("SELECT g.id::text AS id, g.version FROM role_grant g JOIN principal p ON p.id = g.principal_id WHERE g.org_id = :o AND p.subject = 'p11-sweep@demo' AND g.valid_to IS NULL")),
            "/intake/profiles/{profile_id}/versions": lambda: (lambda x: (x["id"], None, "steward@demo", {"expected_version": x["current_version"]}))(
                one("SELECT id::text AS id, current_version FROM import_profile WHERE org_id = :o ORDER BY created_at LIMIT 1")),
            "/intake/batches/{batch_id}/commit": lambda: (one("SELECT id::text AS id FROM import_batch WHERE org_id = :o ORDER BY (state = 'staged') DESC, created_at LIMIT 1")["id"], None, "steward@demo", {}),
            "/findings/{finding_id}/review": lambda: (lambda f: (f["id"], None, "manager@demo", {"decision": "request_evidence", "reason": "P11 qualification sweep control", "expected_revision": f["current_revision"]}))(
                one("SELECT id::text AS id, current_revision FROM finding WHERE org_id = :o ORDER BY (status = 'draft') DESC, created_at LIMIT 1")),
            "/findings/{finding_id}/decisions": lambda: (lambda f: (f["id"], None, "manager@demo", {"kind": "reject", "reason": "P11 qualification sweep control", "expected_revision": f["current_revision"]}))(
                one("SELECT id::text AS id, current_revision FROM finding WHERE org_id = :o ORDER BY (status = 'accepted' AND decision_state = 'awaiting') DESC, created_at LIMIT 1")),
            "/interventions/{iid}/transitions": lambda: (open_iv["id"], None, "manager@demo", {"to": to_iv, "reason": "P11 qualification sweep control", "expected_version": version_of("intervention", open_iv["id"])}),
            "/interventions/{iid}/assignment": lambda: (open_iv["id"], None, "manager@demo", {"reason": "P11 qualification sweep control", "expected_version": version_of("intervention", open_iv["id"]), "owner_team": team}),
            "/interventions/{vid}/outcomes": lambda: (one("SELECT iv.id::text AS id FROM intervention iv JOIN improvement im ON im.intervention_id = iv.id WHERE iv.org_id = :o LIMIT 1")["id"], None, "manager@demo", {"note": "P11 qualification sweep control"}),
            "/improvements/{iid}/knowledge-gaps": lambda: (one("SELECT id::text AS id FROM improvement WHERE org_id = :o LIMIT 1")["id"], None, "manager@demo", {"observed_failure": "P11 qualification sweep control", "owner_team": team}),
            "/improvements/{iid}/outcomes/{rev}/approve": lambda: (lambda x: (x["id"], str(x["rev"]), "manager2@demo", {}))(
                one("SELECT im.id::text AS id, oa.revision AS rev FROM improvement im JOIN baseline_plan bp ON bp.improvement_id = im.id JOIN outcome_assessment oa ON oa.plan_id = bp.id WHERE im.org_id = :o ORDER BY (oa.state = 'submitted') DESC, oa.revision DESC LIMIT 1")),
            "/workforce/support-requests/{rid}/transitions": lambda: (lambda x: (x["id"], None, "manager@demo", {"to": "cancelled" if x["status"] == "requested" else "completed", "reason": "P11 qualification sweep control", "expected_version": x["version"]}))(
                one("SELECT id::text AS id, status, version FROM support_request WHERE org_id = :o ORDER BY (status IN ('requested','approved')) DESC, created_at LIMIT 1")),
            "/leadership/scenarios/{sid}/versions": lambda: (lambda x: (x["id"], None, "manager@demo", {"inputs": x["inputs"] or {}, "assumption_source": "P11 qualification sweep control"}))(
                one("SELECT s.id::text AS id, v.inputs FROM scenario s JOIN scenario_version v ON v.scenario_id = s.id WHERE s.org_id = :o ORDER BY v.version DESC LIMIT 1")),
            "/leadership/reviews/{rid}/approve": lambda: (lambda x: (x["id"], None, "leader@demo", {"note": "P11 qualification sweep control", "expected_version": x["version"]}))(
                one("SELECT id::text AS id, version FROM operating_review WHERE org_id = :o ORDER BY (state = 'draft') DESC, created_at LIMIT 1")),
            "/leadership/reviews/{rid}/exports": lambda: (one("SELECT id::text AS id FROM operating_review WHERE org_id = :o ORDER BY (state = 'approved') DESC, created_at LIMIT 1")["id"], None, "leader@demo", {}),
            "/integrations/connections/{cid}/configuration": lambda: (lambda x: (x["id"], None, "steward@demo", {"expected_version": x["version"], "name": x["name"]}))(
                one("SELECT id::text AS id, version, name FROM integration_connection WHERE org_id = :o ORDER BY created_at LIMIT 1")),
            "/integrations/connections/{cid}/test": lambda: (one("SELECT id::text AS id FROM integration_connection WHERE org_id = :o AND enabled ORDER BY created_at LIMIT 1")["id"], None, "steward@demo", {}),
            "/integrations/connections/{cid}/sync": lambda: (one("SELECT id::text AS id FROM integration_connection WHERE org_id = :o AND enabled ORDER BY created_at LIMIT 1")["id"], None, "steward@demo", {}),
            "/publication/intents/{iid}/approvals": lambda: (intents.get("awaiting_approval", any_intent), None, "manager2@demo", {}),
            "/publication/intents/{iid}/dispatch": lambda: (intents.get("approved", any_intent), None, "manager@demo", {}),
            "/publication/intents/{iid}/reconcile": lambda: (intents.get("unknown", any_intent), None, "manager@demo", {"method": "read_back"}),
            "/publication/intents/{iid}/revoke": lambda: (intents.get("approved", any_intent), None, "manager2@demo", {"reason": "P11 qualification sweep control"}),
        }
        self.assertEqual(set(plan), set(WRITE_TABLES), "every write route needs a valid-payload plan")
        scoped = [r["t"] for r in rows("SELECT table_name AS t FROM information_schema.columns WHERE column_name = 'org_id' AND table_schema = 'public' ORDER BY 1")]

        def state():
            snap = {t: rows(f"SELECT md5(coalesce(string_agg(x::text, ',' ORDER BY x::text), '')) AS d FROM {t} x WHERE org_id = :o", o=demo)[0]["d"] for t in scoped}
            snap["synthetic_publication_sink"] = rows("SELECT count(*) AS n FROM synthetic_publication_sink")[0]["n"]
            return snap
        report = []
        os.environ["P15_PUBLICATION_ENABLED"] = "1"
        try:
            for (path, method) in sorted(contract_routes({"post", "put", "patch", "delete"})):
                if "{key}" in path:
                    continue
                rid, extra, who, body = plan[path]()
                url = "/api/v1" + path.split("{")[0] + rid + path.split("}", 1)[1]
                if extra is not None:
                    url = url.replace("{rev}", extra)
                hdr = {"Idempotency-Key": f"p11-{path}-{rid}"[:110]}
                before = state()
                statuses = []
                for h in foreign:
                    r = client.request(method.upper(), url, headers={**h, **hdr}, json=body)
                    statuses.append(r.status_code)
                    self.assertIn(r.status_code, (403, 404), f"{method.upper()} {url} (foreign) -> {r.status_code} {r.text[:200]}")
                    self.assertNotIn(rid, r.text.replace(url, ""))
                self.assertIn(404, statuses, f"{path}: no foreign capability holder reached the organization-scope lookup")
                self.assertEqual(before, state(), f"{path}: a foreign request changed demo-organization records")
                ctl = client.request(method.upper(), url, headers={**actors[who], **hdr}, json=body)
                self.assertTrue(200 <= ctl.status_code < 300 or ctl.status_code == 409,
                                f"{method.upper()} {url} (authorized control by {who}) -> {ctl.status_code} {ctl.text[:300]}")
                code = (ctl.json().get("error") or {}).get("code", "") if ctl.status_code == 409 else ""
                report.append({"route": f"{method.upper()} {path}", "foreign": statuses, "control_actor": who, "control": ctl.status_code, "control_code": code})
        finally:
            os.environ.pop("P15_PUBLICATION_ENABLED", None)
        self.assertEqual(len(report), len(WRITE_TABLES))
        out = os.getenv("P11_WRITE_SWEEP_REPORT")
        if out:
            import json
            with open(out, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=1)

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
