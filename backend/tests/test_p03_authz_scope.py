"""P03 carry-forward of the accepted authorization and historical-visibility controls (P01-FIND-001/002, P02-FIND-003).

- The measurement policy is organization-wide: changing it needs organization-level policy.manage.
- A review brief covers only the offerings where its author holds briefs.manage (and portfolio.read), even when an
  organization-level portfolio.read grant is combined with an offering-scoped briefs.manage grant.
- Portfolio measures at a historical cut-off attribute each record to the offering it belonged to AT that cut-off
  (its as-of observation), not to its current offering; drill-down evidence and freshness follow the same rule.
"""
import io
import unittest
import uuid

from app import jobs
from tests.helpers import client, get, login, post

REC = "organization,instance,record_type,source_id,offering,opened_at,source_updated_at,status,resolver,priority,closed_at\n"


class P03AuthorizationScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.steward, cls.manager = login("admin@demo"), login("steward@demo"), login("manager@demo")
        profiles = get("/api/v1/intake/profiles", cls.steward).json()["items"]
        cls.rec_profile = next(p["id"] for p in profiles if p["record_type"] == "work_item")

    def member(self, *grants):
        subject = f"p03-authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "P03 Authorization Check", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            self.assertEqual(post("/api/v1/admin/grants", self.admin,
                                  {"principal_id": r.json()["id"], "role": role, "scope_key": scope}).status_code, 201)
        return login(subject)

    def offering(self):
        key = f"p03z-{uuid.uuid4().hex[:6]}"
        r = post("/api/v1/offerings", self.admin, {"key": key, "name": f"P03 {key}", "owner_team": "shared",
                                                   "criticality": "medium", "effective_at": "2026-01-01T00:00:00Z"})
        self.assertEqual(r.status_code, 201, r.text)
        return key

    def load(self, body, cutoff):
        staged = client.post("/api/v1/intake/batches", headers=self.steward, data={"profile_id": self.rec_profile, "cutoff": cutoff},
                             files={"file": ("p03z.csv", io.BytesIO(body.encode()), "text/csv")})
        self.assertEqual(staged.status_code, 201, staged.text)
        self.assertEqual(staged.json()["invalid"], 0)
        r = client.post(f"/api/v1/intake/batches/{staged.json()['id']}/commit",
                        headers={**self.steward, "Idempotency-Key": str(uuid.uuid4())}, json={"preview_version": 1})
        self.assertEqual(r.status_code, 202, r.text)
        jobs.drain(["intake_commit"])

    def test_policy_change_requires_organization_level_policy_manage(self):
        scoped = self.member(("operations_manager", "identity"))
        listing = get("/api/v1/portfolio/policies", scoped).json()
        self.assertFalse(listing["can_manage"])
        current = next(p for p in listing["items"] if p["status"] == "current")
        r = post("/api/v1/portfolio/policies", scoped, {"expected_version": current["version"], "label": "scoped attempt"})
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual((r.json()["error"]["capability"], r.json()["error"].get("scope")), ("policy.manage", "organization"))
        after = get("/api/v1/portfolio/policies", self.manager).json()
        self.assertEqual(next(p for p in after["items"] if p["status"] == "current")["version"], current["version"])
        self.assertTrue(after["can_manage"])  # the organization-level manager keeps policy authority

    def test_brief_covers_only_the_briefs_manage_scope(self):
        """Org-wide leadership (portfolio.read, no briefs.manage) + operations manager on identity."""
        who = self.member(("leadership", None), ("operations_manager", "identity"))
        self.assertGreater(len(get("/api/v1/portfolio/summary", who).json()["offerings"]), 1)  # reads the whole portfolio
        r = post("/api/v1/review-briefs", who, {"title": "Scoped brief"})
        self.assertEqual(r.status_code, 201, r.text)
        b = get(f"/api/v1/review-briefs/{r.json()['id']}", who).json()
        self.assertEqual({o["offering"]["key"] for o in b["content"]["offerings"]}, {"identity"})
        self.assertEqual(b["content"]["scope"], "restricted")
        org = post("/api/v1/review-briefs", self.manager, {"title": "Organization brief"})
        self.assertEqual(get(f"/api/v1/review-briefs/{org.json()['id']}", self.manager).json()["content"]["scope"], "organization")

    def test_historical_cutoff_uses_offering_at_that_cutoff(self):
        first, second, sid = self.offering(), self.offering(), f"HZ{uuid.uuid4().hex[:6]}"
        row = "demo,synthetic,incident,{s},{o},2026-10-01T00:00:00Z,{v},Open,shared,P2,\n"
        self.load(REC + row.format(s=sid, o=first, v="2026-10-02T00:00:00Z"), "2026-10-03T00:00:00Z")
        self.load(REC + row.format(s=sid, o=second, v="2026-10-10T00:00:00Z"), "2026-10-11T00:00:00Z")

        def metrics(key, cutoff, who=None):
            r = get(f"/api/v1/portfolio/offerings/{key}/metrics", who or self.manager, cutoff=cutoff, window="7")
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()

        early_first, early_second = metrics(first, "2026-10-05T00:00:00Z"), metrics(second, "2026-10-05T00:00:00Z")
        self.assertEqual((early_first["current"]["backlog"], early_second["current"]["backlog"]), (1, 0))
        self.assertEqual(early_first["freshness"]["latest_source_update"], "2026-10-02T00:00:00Z")
        late_first, late_second = metrics(first, "2026-10-12T00:00:00Z"), metrics(second, "2026-10-12T00:00:00Z")
        self.assertEqual((late_first["current"]["backlog"], late_second["current"]["backlog"]), (0, 1))

        # Drill-down evidence follows the same attribution and the reader's portfolio.read scope.
        first_lead, second_lead = self.member(("offering_lead", first)), self.member(("offering_lead", second))
        snap = metrics(first, "2026-10-05T00:00:00Z", first_lead)["snapshot_id"]
        ev = get(f"/api/v1/portfolio/metrics/{snap}/evidence", first_lead, measure="backlog").json()
        self.assertEqual([i["source_id"] for i in ev["items"]], [sid])
        self.assertEqual(get(f"/api/v1/portfolio/metrics/{snap}/evidence", second_lead, measure="backlog").status_code, 404)
        early = get("/api/v1/portfolio/summary", second_lead, cutoff="2026-10-05T00:00:00Z", window="7").json()
        self.assertEqual(early["totals"]["backlog"], 0)  # the later owner does not see the earlier period


if __name__ == "__main__":
    unittest.main()
