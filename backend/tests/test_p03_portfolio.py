"""P03 acceptance checks: P03-F01, P03-F02, P03-I01, P03-S01."""
import io
import unittest
import uuid

from app import jobs
from tests.helpers import client, get, login, post

REC = "organization,instance,record_type,source_id,offering,opened_at,source_updated_at,status,resolver,priority,closed_at\n"
EVT = "organization,instance,record_type,source_id,event_id,event_at,event_type,from_value,to_value\n"


class P03Portfolio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin, cls.steward = login("admin@demo"), login("steward@demo")
        cls.manager, cls.lead = login("manager@demo"), login("lead.identity@demo")
        cls.other = login("manager@other", "other")
        profiles = get("/api/v1/intake/profiles", cls.steward).json()["items"]
        cls.rec_profile = next(p["id"] for p in profiles if p["record_type"] == "work_item")
        cls.evt_profile = next(p["id"] for p in profiles if p["record_type"] == "event")

    @classmethod
    def offering(cls):
        key = f"p03-{uuid.uuid4().hex[:6]}"
        r = post("/api/v1/offerings", cls.admin, {"key": key, "name": f"P03 {key}", "owner_team": "shared",
                                                  "criticality": "medium", "effective_at": "2026-01-01T00:00:00Z"})
        assert r.status_code == 201, r.text
        return key

    def load(self, profile, body, cutoff, coverage_from=None):
        data = {"profile_id": profile, "cutoff": cutoff}
        if coverage_from:
            data["coverage_from"] = coverage_from
        staged = client.post("/api/v1/intake/batches", headers=self.steward, data=data,
                             files={"file": ("p03.csv", io.BytesIO(body.encode()), "text/csv")})
        self.assertEqual(staged.status_code, 201, staged.text)
        self.assertEqual(staged.json()["invalid"], 0, get(f"/api/v1/intake/batches/{staged.json()['id']}", self.steward).json()["reasons"])
        client.post(f"/api/v1/intake/batches/{staged.json()['id']}/commit",
                    headers={**self.steward, "Idempotency-Key": str(uuid.uuid4())}, json={"preview_version": 1})
        jobs.drain(["intake_commit"])

    def test_f01_reference_counts_and_pause_clock(self):
        """P03-F01: closed, open and paused cases at a fixed cut-off match hand-computed reference values."""
        k, x = self.offering(), uuid.uuid4().hex[:4]
        rows = [  # P2 incident target = 24h (synthetic policy v1)
            f"A{x},{k},2026-10-01T00:00:00Z,2026-10-01T20:00:00Z,Closed,P2,2026-10-01T20:00:00Z",   # 20h -> met
            f"B{x},{k},2026-10-01T00:00:00Z,2026-10-02T12:00:00Z,Closed,P2,2026-10-02T12:00:00Z",   # 36h - 14h paused = 22h -> met
            f"C{x},{k},2026-10-01T00:00:00Z,2026-10-03T00:00:00Z,Closed,P2,2026-10-03T00:00:00Z",   # 48h -> breached
            f"D{x},{k},2026-10-02T00:00:00Z,2026-10-02T01:00:00Z,Open,P2,",                         # open 48h at cut-off -> breached
            f"E{x},{k},2026-10-02T12:00:00Z,2026-10-03T00:00:00Z,On Hold,P2,",                      # 36h - 24h paused = 12h
            f"F{x},{k},2026-10-01T00:00:00Z,2026-10-01T05:00:00Z,Closed,,2026-10-01T05:00:00Z",     # no priority -> excluded
        ]
        body = REC + "".join(f"demo,synthetic,incident,{r.split(',')[0]},{','.join(r.split(',')[1:5])},shared,{r.split(',')[5]},{r.split(',')[6]}\n"
                             for r in rows)
        self.load(self.rec_profile, body, "2026-10-04T00:00:00Z")
        evt = EVT + "".join(f"demo,synthetic,incident,{s},{s}-{n},{t},status,{a},{b}\n" for s, n, t, a, b in [
            (f"B{x}", 1, "2026-10-01T06:00:00Z", "in_progress", "on_hold"), (f"B{x}", 2, "2026-10-01T20:00:00Z", "on_hold", "in_progress"),
            (f"E{x}", 1, "2026-10-03T00:00:00Z", "in_progress", "on_hold")])
        self.load(self.evt_profile, evt, "2026-10-04T00:00:00Z", "2026-09-30T00:00:00Z")
        m = get(f"/api/v1/portfolio/offerings/{k}/metrics", self.manager, cutoff="2026-10-04T00:00:00Z", window="7").json()
        cur = m["current"]
        self.assertEqual((cur["opened"], cur["closed"], cur["backlog"], cur["open_breached"]), (6, 4, 2, 1))
        sla = cur["sla_compliance"]
        self.assertEqual((sla["numerator"], sla["denominator"], sla["breached"], sla["excluded"]), (2, 3, 1, {"missing_priority": 1}))
        self.assertIsNone(sla["value"])  # 3 < min_denominator 10: unavailable, not 67 %
        self.assertEqual(sla["status"], "unavailable")
        met = get(f"/api/v1/portfolio/metrics/{m['snapshot_id']}/evidence", self.manager, measure="sla_met").json()["items"]
        b = next(i for i in met if i["source_id"] == f"B{x}")
        self.assertEqual((b["clock_hours"], b["paused_hours"]), (22.0, 14.0))
        breached = get(f"/api/v1/portfolio/metrics/{m['snapshot_id']}/evidence", self.manager, measure="open_breached").json()
        self.assertEqual([i["source_id"] for i in breached["items"]], [f"D{x}"])
        self.assertNotIn("title", breached["items"][0])  # restricted projection
        # As-of: an earlier cut-off uses only observations the source had delivered by then. At 12:00 on 1 Oct only F
        # (version 05:00) is known; A-C were first observed at their later closure versions, D/E did not exist yet.
        early = get(f"/api/v1/portfolio/offerings/{k}/metrics", self.manager, cutoff="2026-10-01T12:00:00Z", window="7").json()["current"]
        self.assertEqual((early["opened"], early["closed"], early["backlog"]), (1, 1, 0))

    def test_f02_unavailable_is_not_zero_and_small_cohort_suppressed(self):
        """P03-F02: missing event coverage gives 'unavailable', and a tiny cohort is suppressed by policy."""
        k, x = self.offering(), uuid.uuid4().hex[:4]
        body = REC + "".join(f"demo,synthetic,incident,G{x}{i},{k},2026-08-0{1 + i % 9}T00:00:00Z,2026-08-1{i % 9}T00:00:00Z,"
                             f"Closed,shared,P3,2026-08-1{i % 9}T00:00:00Z\n" for i in range(4))
        self.load(self.rec_profile, body, "2026-08-31T00:00:00Z")
        m = get(f"/api/v1/portfolio/offerings/{k}/metrics", self.manager, cutoff="2026-08-31T00:00:00Z", window="28").json()
        cur = m["current"]
        self.assertEqual(cur["closed"], 4)
        self.assertEqual(cur["sla_compliance"]["excluded"], {"no_event_coverage": 4})  # pause rule needs events
        self.assertEqual(cur["sla_compliance"]["value"], None)
        self.assertEqual((cur["reassignment_rate"]["value"], cur["reassignment_rate"]["reason"]), (None, "no_event_coverage"))
        statuses = {s["kind"]: s["status"] for s in m["signals"]}
        self.assertEqual(statuses["demand_increase"], "suppressed_low_sample")
        self.assertIn(statuses["reassignment_high"], ("unavailable", "suppressed_low_sample"))
        self.assertFalse(any(s["status"] == "raised" for s in m["signals"]))

    def test_i01_brief_keeps_original_policy_after_change(self):
        """P03-I01: a stored brief keeps its policy and results after the current policy changes."""
        created = post("/api/v1/review-briefs", self.manager, {"title": "P03-I01 brief", "window": 28})
        self.assertEqual(created.status_code, 201, created.text)
        before = get(f"/api/v1/review-briefs/{created.json()['id']}", self.manager).json()
        policy = get("/api/v1/portfolio/policies", self.manager).json()["items"][0]
        strict = {r: {p: 1 for p in ("P1", "P2", "P3", "P4")} for r in ("incident", "case")}
        changed = post("/api/v1/portfolio/policies", self.manager,
                       {"expected_version": policy["version"], "targets": strict, "note": "P03-I01 temporary change"})
        self.assertEqual(changed.status_code, 201, changed.text)
        try:
            after = get(f"/api/v1/review-briefs/{created.json()['id']}", self.manager).json()
            self.assertEqual(after, before)
            self.assertEqual(after["policy_version"], policy["version"])
            live = get("/api/v1/portfolio/summary", self.manager, cutoff=before["cutoff"], window="28").json()
            self.assertEqual(live["policy"]["version"], policy["version"] + 1)
            self.assertLess(live["totals"]["sla_compliance"]["value"], before["content"]["totals"]["sla_compliance"]["value"])
            self.assertEqual(post("/api/v1/portfolio/policies", self.manager, {"expected_version": policy["version"]}).status_code, 409)
            self.assertEqual(post("/api/v1/portfolio/policies", self.lead, {"expected_version": policy["version"] + 1}).status_code, 403)
        finally:  # restore the original targets as a new version
            post("/api/v1/portfolio/policies", self.manager, {"expected_version": policy["version"] + 1, "targets": policy["targets"],
                                                               "note": "Restore after P03-I01"})

    def test_s01_scope_does_not_leak(self):
        """P03-S01: cross-scope drill-down and totals do not leak restricted data."""
        full = get("/api/v1/portfolio/summary", self.manager).json()
        lead = get("/api/v1/portfolio/summary", self.lead).json()
        self.assertEqual([o["offering"]["key"] for o in lead["offerings"]], ["identity"])
        ident = next(o for o in full["offerings"] if o["offering"]["key"] == "identity")
        self.assertEqual(lead["totals"]["opened"], ident["current"]["opened"])
        self.assertEqual(lead["totals"]["sla_compliance"]["denominator"], ident["current"]["sla_compliance"]["denominator"])
        self.assertTrue(all(s["offering"]["key"] == "identity" for s in lead["signals"]))
        dev = next(o for o in full["offerings"] if o["offering"]["key"] == "developer")
        self.assertEqual(get(f"/api/v1/portfolio/metrics/{dev['snapshot_id']}/evidence", self.lead, measure="opened").status_code, 404)
        self.assertEqual(get(f"/api/v1/portfolio/metrics/{dev['snapshot_id']}/evidence", self.other, measure="opened").status_code, 404)
        self.assertEqual(get("/api/v1/portfolio/offerings/developer/metrics", self.lead).status_code, 404)
        self.assertEqual(get("/api/v1/portfolio/trends", self.lead, offering="developer").status_code, 404)
        brief = post("/api/v1/review-briefs", self.manager, {"title": "Org-wide brief"}).json()["id"]
        self.assertEqual(get(f"/api/v1/review-briefs/{brief}", self.lead).status_code, 404)
        self.assertNotIn(brief, [b["id"] for b in get("/api/v1/review-briefs", self.lead).json()["items"]])
        self.assertEqual(post("/api/v1/review-briefs", self.lead, {}).status_code, 403)
        other = get("/api/v1/portfolio/summary", self.other).json()
        self.assertEqual({o["offering"]["key"] for o in other["offerings"]}, {"identity"})
        self.assertEqual(get("/api/v1/portfolio/summary", self.manager, cutoff="2099-01-01T00:00:00Z").status_code, 422)


if __name__ == "__main__":
    unittest.main()
