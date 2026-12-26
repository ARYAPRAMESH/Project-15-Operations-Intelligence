"""P08 carry-forward of the accepted controls (P01-FIND-001/002, P03-FIND-001, P05 lifecycle history, P07 disclosure).

- Scenarios explore the whole portfolio's staffing evidence, so authoring and reading them needs an
  ORGANIZATION-level scenarios grant (like recurrence refresh in P06); an offering-scoped grant never widens to it.
- A scenario shown to a viewer without organization-level workforce.read carries no shift-level staffing counts
  (P07 aggregate disclosure); names need organization-level workforce.named.
- Operating reviews are read, prepared, approved and exported only by holders of the capability FOR every offering
  in the review's scope ("all" = organization level); the export download rechecks this against current grants.
- The scorecard's intervention counts are scoped to the review's offerings and use each intervention's status AS OF
  the cut-off (transition history), so preparing the same review later reproduces the same figures.
- Scenario demand attributes each record to the offering in its as-of observation.
- Aggregate workforce coverage carries no exact person counts that a narrow filter could isolate (P15-GAP-0008).
"""
import time
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app import jobs
from app.db import engine
from tests.helpers import client, get, login, post


class P08AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.manager, cls.leader = login("admin@demo"), login("manager@demo"), login("leader@demo")
        with engine.connect() as c:
            cls.scenario = str(c.execute(text("SELECT id FROM scenario ORDER BY created_at LIMIT 1")).scalar_one())
            cls.review = str(c.execute(text("SELECT id FROM operating_review WHERE state = 'approved' ORDER BY created_at LIMIT 1")).scalar_one())
            cls.export = str(c.execute(text("SELECT id FROM export_artifact ORDER BY created_at LIMIT 1")).scalar_one())

    def member(self, *grants):
        subject = f"p08-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "P08 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            self.assertEqual(post("/api/v1/admin/grants", self.admin,
                                  {"principal_id": r.json()["id"], "role": role, "scope_key": scope}).status_code, 201)
        return login(subject)

    def test_scenarios_need_organization_level_grants(self):
        who = self.member(("operations_manager", "identity"))
        self.assertEqual(get("/api/v1/leadership/scenarios", who).status_code, 403)
        self.assertIn(get(f"/api/v1/leadership/scenarios/{self.scenario}/comparison", who).status_code, (403, 404))
        r = post("/api/v1/leadership/scenarios", who, {"title": "Scoped manager scenario", "assumption_source": "Scoped grant check",
                                                       "inputs": {"offering": "identity"}})
        self.assertEqual(r.status_code, 403, r.text)
        with engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT count(*) FROM scenario WHERE title = 'Scoped manager scenario'")).scalar_one(), 0)

    def test_scenario_view_respects_workforce_disclosure(self):
        body = get(f"/api/v1/leadership/scenarios/{self.scenario}/comparison", self.leader, a=1, b=2)
        self.assertEqual(body.status_code, 200)
        data = body.json()
        for side in ("left", "right"):
            for w in data[side]["uncovered_windows"]:
                self.assertNotIn("available", w, w)
                self.assertNotIn("required", w, w)
        self.assertNotIn("S-ID-1", body.text)
        manager = get(f"/api/v1/leadership/scenarios/{self.scenario}/comparison", self.manager, a=1, b=2).json()
        self.assertTrue(any("available" in w for w in manager["left"]["uncovered_windows"]))  # authorized detail unchanged

    def test_reviews_follow_review_scope(self):
        who = self.member(("data_steward", None), ("operations_manager", "identity"))
        self.assertNotIn(self.review, [i["id"] for i in get("/api/v1/leadership/reviews", who).json()["items"]])
        self.assertEqual(get(f"/api/v1/leadership/reviews/{self.review}", who).status_code, 404)
        self.assertEqual(post("/api/v1/leadership/reviews", who, {"cadence": "weekly"}).status_code, 403)  # scope all
        mine = post("/api/v1/leadership/reviews", who, {"cadence": "weekly", "scope": ["identity"]})
        self.assertEqual(mine.status_code, 201, mine.text)
        card = get(f"/api/v1/leadership/reviews/{mine.json()['id']}", who).json()["review"]["scorecard"]
        self.assertEqual({r["offering_key"] for r in card["rows"]}, {"identity"})
        with engine.connect() as c:
            identity_ivs = c.execute(text("""SELECT count(*) FROM intervention i JOIN offering o ON o.id = i.offering_id
                                              WHERE o.key = 'identity' AND i.created_at <= :cut"""), {"cut": card["cutoff"]}).scalar_one()
        self.assertEqual(sum(card["interventions"].values()), identity_ivs)

    def test_approval_and_export_follow_review_scope(self):
        who = self.member(("leadership", "identity"))
        draft = post("/api/v1/leadership/reviews", self.manager, {"cadence": "daily"}).json()["id"]
        v = get(f"/api/v1/leadership/reviews/{draft}", self.manager).json()["review"]["version"]
        r = post(f"/api/v1/leadership/reviews/{draft}/approve", who, {"note": "Out-of-scope approval", "expected_version": v})
        self.assertIn(r.status_code, (403, 404), r.text)
        self.assertEqual(get(f"/api/v1/leadership/reviews/{draft}", self.manager).json()["review"]["state"], "draft")
        self.assertIn(post(f"/api/v1/leadership/reviews/{self.review}/exports", who, {}).status_code, (403, 404))
        self.assertIn(get(f"/api/v1/leadership/exports/{self.export}", who).status_code, (403, 404))

    def test_scorecard_interventions_as_of_cutoff(self):
        r = post("/api/v1/investigations", self.manager, {"offering": "developer", "question": "P08 as-of scorecard check"})
        jobs.drain(["investigation"])
        fid = get(f"/api/v1/investigations/{r.json()['id']}", self.manager).json()["finding"]["id"]
        post(f"/api/v1/findings/{fid}/review", self.manager, {"decision": "accept", "reason": "checked evidence", "expected_revision": 1})
        due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        iv = client.post(f"/api/v1/findings/{fid}/decisions", headers={**self.manager, "Idempotency-Key": uuid.uuid4().hex},
                         json={"kind": "approve", "reason": "approve for p08", "expected_revision": 2,
                               "intervention": {"title": "P08 as-of intervention", "owner_team": "developer", "due_at": due, "review_at": due}}
                         ).json()["intervention_id"]
        cut_at = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=1)  # after the intervention was created
        time.sleep(max((cut_at - datetime.now(timezone.utc)).total_seconds(), 0) + 0.2)  # the cut-off may not be in the future
        cut = cut_at.isoformat()
        first = post("/api/v1/leadership/reviews", self.manager, {"cadence": "weekly", "cutoff": cut}).json()["id"]
        before = get(f"/api/v1/leadership/reviews/{first}", self.manager).json()["review"]["scorecard"]["interventions"]
        self.assertEqual(post(f"/api/v1/interventions/{iv}/transitions", self.manager,
                              {"to": "in_progress", "reason": "started after the cut-off", "expected_version": 1}).status_code, 200)
        again = post("/api/v1/leadership/reviews", self.manager, {"cadence": "weekly", "cutoff": cut}).json()["id"]
        after = get(f"/api/v1/leadership/reviews/{again}", self.manager).json()["review"]["scorecard"]["interventions"]
        self.assertGreater(sum(before.values()), 0)
        self.assertEqual(after, before)  # same cut-off, same figures

    def test_scenario_demand_follows_the_as_of_offering(self):
        def demand():
            sid = post("/api/v1/leadership/scenarios", self.manager, {"title": "Developer demand check", "assumption_source": "Attribution check",
                                                                      "inputs": {"offering": "developer"}}).json()["id"]
            right = get(f"/api/v1/leadership/scenarios/{sid}/comparison", self.manager).json()["right"]
            return next(o["demand_items"] for o in right["offerings"] if o["offering_key"] == "developer")
        before = demand()
        with engine.begin() as c:
            rec, original = c.execute(text("""
                SELECT r.id, r.offering_id FROM source_record r JOIN offering o ON o.id = r.offering_id
                JOIN record_observation ob ON ob.record_id = r.id AND ob.disposition = 'accepted'
                WHERE o.key = 'developer' AND CAST(ob.payload->>'opened_at' AS timestamptz) >= (SELECT min(lower(shift)) FROM coverage_shift)
                  AND CAST(ob.payload->>'opened_at' AS timestamptz) < (SELECT max(upper(shift)) FROM coverage_shift) LIMIT 1""")).one()
            c.execute(text("UPDATE source_record SET offering_id = (SELECT id FROM offering WHERE key = 'identity' AND org_id = source_record.org_id) WHERE id = :r"),
                      {"r": rec})
        try:
            self.assertEqual(demand(), before)
        finally:
            with engine.begin() as c:
                c.execute(text("UPDATE source_record SET offering_id = :o WHERE id = :r"), {"o": original, "r": rec})

    def test_aggregate_coverage_has_no_isolatable_person_counts(self):
        shift = next(s for s in get("/api/v1/workforce/coverage", self.manager, offering="developer").json()["shifts"] if s["status"] != "unknown")
        narrow = get("/api/v1/workforce/coverage", self.leader, offering="developer", start=shift["start"], end=shift["end"]).json()
        for s in narrow["summary"]:
            self.assertNotIn("available", s)
            self.assertNotIn("required", s)


if __name__ == "__main__":
    unittest.main()
