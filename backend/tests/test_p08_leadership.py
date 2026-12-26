"""P08 acceptance checks: P08-F01, P08-F02, P08-S01, P08-I01, P08-U01."""
import csv
import hashlib
import io
import unittest
import uuid

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import engine
from tests.helpers import get, login, post, put

TUE_WED = {"start": "2026-11-24T00:00:00Z", "end": "2026-11-26T00:00:00Z"}


def staffing_fingerprint():
    with engine.connect() as conn:
        return conn.execute(text("""SELECT (SELECT count(*) FROM roster_assignment), (SELECT count(*) FROM member_skill),
            (SELECT count(*) FROM coverage_shift), (SELECT md5(string_agg(id::text || shift::text, ',' ORDER BY id)) FROM roster_assignment),
            (SELECT count(*) FROM record_observation)""")).one()


class P08Leadership(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager, cls.leader, cls.admin = login("manager@demo"), login("leader@demo"), login("admin@demo")
        cls.lead, cls.auditor, cls.other = login("lead.identity@demo"), login("auditor@demo"), login("manager@other", "other")

    def test_f01_remove_specialist_then_backup(self):
        """Remove the person rostered on two consecutive identity shifts; the two windows become unserved; backup restores them."""
        shifts = get("/api/v1/workforce/coverage", self.manager, offering="identity", **TUE_WED).json()["shifts"]
        target = shifts[0]["staff"][0]["ref"]
        theirs = [s for s in shifts if any(p["ref"] == target for p in s["staff"])]
        window = {"start": theirs[0]["start"], "end": theirs[-1]["end"]}
        removal = [{"staff_ref": target, **window}]
        before = staffing_fingerprint()
        r = post("/api/v1/leadership/scenarios", self.manager, {"title": "Remove one identity specialist", "assumption_source": "Test: unplanned absence",
                                                                 "inputs": {"offering": "identity", "remove": removal}})
        self.assertEqual(r.status_code, 201, r.text)
        sid = r.json()["id"]
        c1 = get(f"/api/v1/leadership/scenarios/{sid}/comparison", self.manager, b=1).json()
        self.assertEqual(c1["left"]["totals"]["gap"], 0)
        self.assertEqual(c1["delta"]["gap"], len(theirs))
        self.assertEqual(sorted(w["start"] for w in c1["right"]["uncovered_windows"]), sorted(s["start"] for s in theirs))
        self.assertTrue(all(w["available"] == 0 and w["required"] == 1 for w in c1["right"]["uncovered_windows"]))
        self.assertEqual(post(f"/api/v1/leadership/scenarios/{sid}/versions", self.manager,
                              {"inputs": {"offering": "identity", "remove": removal, "backup": [{"offering": "identity", **window, "count": 1}]},
                               "assumption_source": "Backup from Shared Platform Services"}).json()["version"], 2)
        c2 = get(f"/api/v1/leadership/scenarios/{sid}/comparison", self.manager, a=1, b=2).json()
        self.assertEqual((c2["delta"]["gap"], c2["right"]["totals"]["gap"], c2["right"]["uncovered_windows"]), (-len(theirs), 0, []))
        idn = c2["right"]["offerings"][0]
        self.assertLessEqual(idn["sensitivity"]["demand_minus_10"], idn["items_per_covered_hour"])
        self.assertEqual(staffing_fingerprint(), before)  # no staffing or source mutation
        self.assertEqual(post("/api/v1/leadership/scenarios", self.manager, {"title": "Unbounded", "assumption_source": "test",
                                                                             "inputs": {"demand_multiplier": 5}}).status_code, 422)
        self.assertEqual(post("/api/v1/leadership/scenarios", self.leader, {"title": "Leader authoring", "assumption_source": "x"}).status_code, 403)

    def prepare_and_approve(self, cadence="weekly", svids=None):
        rid = post("/api/v1/leadership/reviews", self.manager, {"cadence": cadence, "scenario_version_ids": svids or []}).json()["id"]
        v = get(f"/api/v1/leadership/reviews/{rid}", self.leader).json()["review"]["version"]
        self.assertEqual(post(f"/api/v1/leadership/reviews/{rid}/approve", self.leader, {"note": "Approved for testing", "expected_version": v}).status_code, 200)
        return rid

    def test_f02_assumptions_change_after_approval(self):
        sc = post("/api/v1/leadership/scenarios", self.manager, {"title": "Erp evening backup", "assumption_source": "baseline",
                                                                  "inputs": {"offering": "erp"}}).json()
        vid = get(f"/api/v1/leadership/scenarios/{sc['id']}/comparison", self.manager).json()
        with engine.connect() as conn:
            v1 = str(conn.execute(text("SELECT id FROM scenario_version WHERE scenario_id = :s AND version = 1"), {"s": sc["id"]}).scalar_one())
        rid = self.prepare_and_approve(svids=[v1])
        frozen = get(f"/api/v1/leadership/reviews/{rid}", self.leader).json()
        # Assumptions change afterwards: new scenario version AND the underlying skill evidence changes.
        post(f"/api/v1/leadership/scenarios/{sc['id']}/versions", self.manager, {"inputs": {"offering": "erp", "demand_multiplier": 1.5}, "assumption_source": "demand up"})
        with engine.begin() as conn:
            conn.execute(text("UPDATE member_skill SET valid = tstzrange(lower(valid), '2026-11-01', '[)') WHERE staff_id = (SELECT id FROM staff_member WHERE ref = 'S-ER-1')"))
        try:
            later = get(f"/api/v1/leadership/reviews/{rid}", self.leader).json()
            self.assertEqual(later["review"]["scorecard"], frozen["review"]["scorecard"])
            self.assertEqual(later["scenarios"], frozen["scenarios"])
            self.assertEqual(get(f"/api/v1/leadership/scenarios/{sc['id']}/comparison", self.manager, b=1).json()["right"]["totals"], vid["right"]["totals"])
        finally:
            with engine.begin() as conn:
                conn.execute(text("UPDATE member_skill SET valid = tstzrange(lower(valid), NULL, '[)') WHERE staff_id = (SELECT id FROM staff_member WHERE ref = 'S-ER-1')"))
        with self.assertRaises(DBAPIError), engine.begin() as conn:
            conn.execute(text("UPDATE operating_review SET title = 'edited' WHERE id = :r"), {"r": rid})
        with self.assertRaises(DBAPIError), engine.begin() as conn:
            conn.execute(text("UPDATE scenario_version SET assumption_source = 'x' WHERE scenario_id = :s"), {"s": sc["id"]})

    def test_s01_revoked_role_and_injected_fields(self):
        rid = self.prepare_and_approve()
        e = post(f"/api/v1/leadership/reviews/{rid}/exports", self.leader, {"columns": ["offering", "sla_compliance", "staff_names", "assignee_email", "title"]}).json()
        self.assertEqual((e["columns"], e["removed_columns"]), (["offering", "sla_compliance"], ["assignee_email", "staff_names", "title"]))
        body = get(f"/api/v1/leadership/exports/{e['id']}", self.leader).text
        self.assertEqual(body.splitlines()[0], "offering,sla_compliance")
        self.assertEqual(post(f"/api/v1/leadership/reviews/{rid}/exports", self.leader, {"columns": ["staff_names"]}).status_code, 422)
        self.assertEqual(post(f"/api/v1/leadership/reviews/{rid}/exports", self.manager, {}).status_code, 403)  # manager prepares, leadership exports
        draft = post("/api/v1/leadership/reviews", self.manager, {"cadence": "daily"}).json()["id"]
        self.assertEqual(post(f"/api/v1/leadership/reviews/{draft}/exports", self.leader, {}).json()["error"]["code"], "NOT_APPROVED")
        # Revoke the exporter's role between export creation and download.
        subject = f"ldr-{uuid.uuid4().hex[:6]}@demo"
        post("/api/v1/admin/memberships", self.admin, {"subject": subject, "display_name": "Temp Leader", "role": "leadership", "scope_key": None})
        temp = login(subject)
        eid = post(f"/api/v1/leadership/reviews/{rid}/exports", temp, {}).json()["id"]
        self.assertEqual(get(f"/api/v1/leadership/exports/{eid}", temp).status_code, 200)
        grant = next(g for m in get("/api/v1/admin/memberships", self.admin).json()["items"] if m["subject"] == subject for g in m["grants"])
        put(f"/api/v1/admin/grants/{grant['id']}", self.admin, {"action": "revoke", "expected_version": grant["version"]})
        self.assertIn(get(f"/api/v1/leadership/exports/{eid}", temp).status_code, (401, 403))
        self.assertEqual(get(f"/api/v1/leadership/exports/{eid}", self.other).status_code, 403)
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE export_artifact DISABLE TRIGGER export_artifact_immutable"))
            conn.execute(text("UPDATE export_artifact SET expires_at = now() - interval '1 minute' WHERE id = :e"), {"e": e["id"]})
            conn.execute(text("ALTER TABLE export_artifact ENABLE TRIGGER export_artifact_immutable"))
        self.assertEqual(get(f"/api/v1/leadership/exports/{e['id']}", self.leader).status_code, 410)

    def test_i01_download_reconciles_with_saved_scorecard(self):
        rid = self.prepare_and_approve("monthly")
        d = get(f"/api/v1/leadership/reviews/{rid}", self.leader).json()
        card = d["review"]["scorecard"]
        self.assertEqual(card["window_days"], 28)
        self.assertEqual(card["cutoff"], d["review"]["cutoff"])
        e = post(f"/api/v1/leadership/reviews/{rid}/exports", self.leader, {}).json()
        resp = get(f"/api/v1/leadership/exports/{e['id']}", self.leader)
        self.assertEqual(hashlib.sha256(resp.content).hexdigest(), e["sha256"])
        self.assertEqual(resp.headers["X-Export-Rules"], "export-rules-v1")
        rows = {r["offering"]: r for r in csv.DictReader(io.StringIO(resp.text))}
        self.assertEqual(set(rows), {r["offering"] for r in card["rows"]})
        for r in card["rows"]:
            x = rows[r["offering"]]
            self.assertEqual((int(x["opened"]), int(x["closed"]), int(x["backlog"])), (r["opened"], r["closed"], r["backlog"]))
            self.assertEqual(x["sla_measured"], str(r["sla_compliance"].get("denominator", "")))
            if r["sla_compliance"]["value"] is not None:
                self.assertAlmostEqual(float(x["sla_compliance"]), r["sla_compliance"]["value"], places=4)
            else:
                self.assertEqual(x["sla_compliance"], "")  # unavailable stays blank, never zero
        live = get("/api/v1/portfolio/summary", self.manager, cutoff=card["cutoff"], window="28").json()
        self.assertEqual(sum(r["opened"] for r in card["rows"]), live["totals"]["opened"])

    def test_u01_roles_and_views(self):
        self.assertEqual(get("/api/v1/leadership/scenarios", self.leader).status_code, 200)
        sc = get("/api/v1/leadership/scenarios", self.leader).json()
        seeded = next(s for s in sc["items"] if s["title"] == "Identity specialist absent Tue-Wed")
        comp = get(f"/api/v1/leadership/scenarios/{seeded['id']}/comparison", self.leader, a=1, b=2).json()
        self.assertNotIn("S-ID-1", str(comp))  # leadership sees assumptions without named staff
        # P08 closure containment (P15-GAP-0008 residual path): removals are shown as affected windows, without one entry per person.
        self.assertEqual(comp["right"]["inputs"]["remove"], [])
        self.assertEqual(comp["right"]["inputs"]["availability_reduced"], [{"start": "2026-11-24T08:00:00Z", "end": "2026-11-25T23:59:00Z"}])
        self.assertIn("S-ID-1", str(get(f"/api/v1/leadership/scenarios/{seeded['id']}/comparison", self.manager, a=1, b=2).json()))
        reviews = get("/api/v1/leadership/reviews", self.auditor).json()["items"]
        self.assertTrue(any(r["state"] == "approved" and r["exports"] >= 1 for r in reviews))
        self.assertEqual(get("/api/v1/leadership/reviews", self.lead).status_code, 403)
        self.assertEqual(get("/api/v1/leadership/scenarios", self.lead).status_code, 403)
        approved = next(r for r in reviews if r["state"] == "approved")
        self.assertEqual(post(f"/api/v1/leadership/reviews/{approved['id']}/approve", self.leader, {"note": "approve again", "expected_version": 2}).json()["error"]["code"], "ALREADY_APPROVED")


if __name__ == "__main__":
    unittest.main()
