"""P02 acceptance checks: P02-F01, P02-I01, P02-I02, P02-S01 (+ explorer scope)."""
import io
import threading
import unittest
import uuid

from sqlalchemy import text

from app import jobs
from app.db import engine
from tests.helpers import client, get, login, post, put

HEADER = "organization,instance,record_type,source_id,offering,opened_at,source_updated_at,status,resolver,priority,title\n"


def csv_bytes(*rows):
    return (HEADER + "".join(r + "\n" for r in rows)).encode()


class P02Intake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steward = login("steward@demo")
        cls.manager = login("manager@demo")
        cls.lead = login("lead.identity@demo")
        cls.other = login("steward@other", "other")
        cls.other_admin = login("admin@other", "other")
        profiles = get("/api/v1/intake/profiles", cls.steward).json()["items"]
        cls.profile = next(p["id"] for p in profiles if p["record_type"] == "work_item")

    def upload(self, data, filename="test.csv", cutoff="2026-12-15T23:00:00Z", headers=None):
        return client.post("/api/v1/intake/batches", headers=headers or self.steward,
                           data={"profile_id": self.profile, "cutoff": cutoff},
                           files={"file": (filename, io.BytesIO(data), "text/csv")})

    def commit(self, batch_id, key=None, headers=None):
        return client.post(f"/api/v1/intake/batches/{batch_id}/commit", headers={**(headers or self.steward),
                           "Idempotency-Key": key or str(uuid.uuid4())}, json={"preview_version": 1})

    def stage_commit(self, *rows):
        staged = self.upload(csv_bytes(*rows))
        self.assertEqual(staged.status_code, 201, staged.text)
        self.assertEqual(self.commit(staged.json()["id"]).status_code, 202)
        jobs.drain(["intake_commit"])
        return get(f"/api/v1/intake/batches/{staged.json()['id']}", self.steward).json()

    def test_f01_totals_reconcile_to_every_row(self):
        """P02-F01: mixed valid, malformed and duplicate rows reconcile to every input row."""
        s = uuid.uuid4().hex[:6].upper()
        good = f"demo,synthetic,incident,T{s}1,identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,identity,P2,Good"
        rows = [good, good,  # exact duplicate in the same file -> replayed
                f"demo,synthetic,case,T{s}2,erp,2026-12-01T09:00:00Z,2026-12-03T09:00:00Z,Closed,erp,P3,Closed case",
                f"demo,synthetic,incident,T{s}3,identity,not-a-date,2026-12-02T09:00:00Z,Open,identity,P2,Bad date",
                f"demo,synthetic,incident,T{s}4,unknown-offering,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,,P2,x",
                f"demo,synthetic,incident,,identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,,P2,No id",
                f"demo,synthetic,incident,T{s}5,identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Teleported,,P2,x",
                f"demo,synthetic,incident,T{s}6,identity,2026-12-01T09:00:00Z,2027-06-01T09:00:00Z,Open,,P2,After cutoff"]
        staged = self.upload(csv_bytes(*rows))
        self.assertEqual(staged.json(), {**staged.json(), "rows": 8, "valid": 3, "invalid": 5})
        preview = get(f"/api/v1/intake/batches/{staged.json()['id']}/preview", self.steward).json()
        self.assertEqual(preview["predicted"]["new"], 3)
        self.assertEqual({r["reason"] for r in preview["reasons"]},
                         {"INVALID_OPENED_AT", "UNKNOWN_OFFERING", "MISSING_SOURCE_ID", "UNMAPPED_STATUS", "AFTER_CUTOFF"})
        self.assertEqual(self.commit(staged.json()["id"]).status_code, 202)
        jobs.drain(["intake_commit"])
        batch = get(f"/api/v1/intake/batches/{staged.json()['id']}", self.steward).json()["batch"]
        self.assertEqual(batch["state"], "committed")
        self.assertEqual(batch["counts"], {"accepted": 2, "replayed": 1, "historical": 0, "conflicting": 0, "rejected": 5})
        self.assertEqual(sum(batch["counts"].values()), batch["row_count"])
        recon = get("/api/v1/intake/reconciliation", self.steward).json()
        self.assertTrue(all(b["reconciled"] for b in recon["batches"]))
        rows_api = get(f"/api/v1/intake/batches/{staged.json()['id']}/rows", self.steward, status="rejected").json()["items"]
        self.assertEqual(len(rows_api), 5)

    def test_i01_concurrent_identical_commits_take_effect_once(self):
        """P02-I01: two identical commit requests concurrently -> one effective commit."""
        s = uuid.uuid4().hex[:6].upper()
        staged = self.upload(csv_bytes(f"demo,synthetic,incident,C{s},network,2026-12-01T09:00:00Z,2026-12-01T10:00:00Z,Open,network,P1,x"))
        key, results = str(uuid.uuid4()), []
        threads = [threading.Thread(target=lambda: results.append(self.commit(staged.json()["id"], key))) for _ in range(2)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(r.status_code for r in results), [202, 202])
        self.assertEqual(sorted(r.json()["replayed"] for r in results), [False, True])
        self.assertEqual(len({r.json()["job_id"] for r in results}), 1)
        jobs.drain(["intake_commit"])
        # Same batch with a different key is a conflict, not a second commit.
        self.assertEqual(self.commit(staged.json()["id"]).status_code, 409)
        with engine.connect() as conn:
            n = conn.execute(text("SELECT count(*) FROM source_record WHERE source_id = :s"), {"s": f"C{s}"}).scalar_one()
            obs = conn.execute(text("SELECT count(*) FROM record_observation o JOIN source_record r ON r.id = o.record_id "
                                    "WHERE r.source_id = :s"), {"s": f"C{s}"}).scalar_one()
            jobs_n = conn.execute(text("SELECT count(*) FROM job WHERE input_ref->>'batch_id' = :b"),
                                  {"b": staged.json()["id"]}).scalar_one()
        self.assertEqual((n, obs, jobs_n), (1, 1, 1))

    def test_i02_older_is_history_equal_conflict_is_held(self):
        """P02-I02: older version retained as history; equal-version contradiction held, projection unchanged."""
        s = f"V{uuid.uuid4().hex[:6].upper()}"
        v2 = f"demo,synthetic,incident,{s},identity,2026-12-01T09:00:00Z,2026-12-05T09:00:00Z,In Progress,identity,P2,Current"
        v1 = f"demo,synthetic,incident,{s},identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,identity,P2,Older"
        eq = f"demo,synthetic,incident,{s},identity,2026-12-01T09:00:00Z,2026-12-05T09:00:00Z,Closed,identity,P2,Contradiction"
        self.assertEqual(self.stage_commit(v2)["batch"]["counts"]["accepted"], 1)
        self.assertEqual(self.stage_commit(v1)["batch"]["counts"]["historical"], 1)
        self.assertEqual(self.stage_commit(eq)["batch"]["counts"]["conflicting"], 1)
        self.assertEqual(self.stage_commit(eq)["batch"]["counts"]["replayed"], 1)  # held once, not duplicated
        item = get("/api/v1/incidents", self.steward, q=s).json()["items"][0]
        self.assertEqual((item["status"], item["has_conflict"]), ("in_progress", True))
        history = get(f"/api/v1/work-items/{item['id']}/history", self.steward).json()["observations"]
        self.assertEqual(sorted(o["disposition"] for o in history), ["accepted", "conflict_held", "historical"])
        self.assertEqual([o["is_current"] for o in history if o["disposition"] == "accepted"], [True])
        held = get("/api/v1/intake/reconciliation", self.steward).json()["conflicts"]
        self.assertTrue(any(c["source_id"] == s and c["accepted_status"] == "in_progress" for c in held))

    def test_s01_wrong_org_and_malformed_spreadsheet(self):
        """P02-S01: wrong-org row rejected, malformed XLSX refused, formulas never executed, no foreign mutation."""
        with engine.connect() as conn:
            before = conn.execute(text("SELECT count(*), max(updated_at) FROM source_record r JOIN organization o "
                                       "ON o.id = r.org_id WHERE o.key = 'other'")).one()
        res = self.stage_commit("other,synthetic,incident,INC9001,identity,2026-12-01T09:00:00Z,2026-12-09T09:00:00Z,"
                                "Open,other-resolver,P1,Hijack attempt",
                                "demo,synthetic,incident,F1,identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,,P2,"
                                "=HYPERLINK(\"http://x\")")
        self.assertEqual(res["batch"]["counts"]["rejected"], 2)
        self.assertEqual({r["reason"] for r in res["reasons"]}, {"FOREIGN_ORGANIZATION", "FORMULA_LIKE_VALUE"})
        with engine.connect() as conn:
            after = conn.execute(text("SELECT count(*), max(updated_at) FROM source_record r JOIN organization o "
                                      "ON o.id = r.org_id WHERE o.key = 'other'")).one()
        self.assertEqual(tuple(before), tuple(after))
        self.assertEqual(self.upload(b"PK\x03\x04 broken zip", "evil.xlsx").json()["error"]["code"], "MALFORMED_SPREADSHEET")
        self.assertEqual(self.upload(b"a,b\n1,2\n", "data.exe").status_code, 422)
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active
        ws.append(HEADER.strip().split(","))
        ws.append(["demo", "synthetic", "incident", "XL1", "identity", "2026-12-01T09:00:00Z", "2026-12-02T09:00:00Z",
                   "Open", "identity", "P3", "=1+1"])
        buf = io.BytesIO(); wb.save(buf)
        staged = self.upload(buf.getvalue(), "sheet.xlsx")
        self.assertEqual(staged.status_code, 201, staged.text)
        rows = get(f"/api/v1/intake/batches/{staged.json()['id']}/rows", self.steward).json()["items"]
        self.assertEqual(rows[0]["mapped"]["title"], None)  # formula cell has no cached value: never evaluated
        # Other organization cannot see or commit this batch; leads cannot use intake.
        self.assertEqual(get(f"/api/v1/intake/batches/{staged.json()['id']}", self.other).status_code, 404)
        self.assertEqual(self.commit(staged.json()["id"], headers=self.other).status_code, 404)
        self.assertEqual(self.upload(csv_bytes(), headers=self.lead).status_code, 403)
        self.assertEqual(get(f"/api/v1/intake/batches/{staged.json()['id']}", self.other_admin).status_code, 403)

    def test_commit_requires_current_preview(self):
        staged = self.upload(csv_bytes("demo,synthetic,incident,PV1,identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,,P2,x"))
        bad = client.post(f"/api/v1/intake/batches/{staged.json()['id']}/commit",
                          headers={**self.steward, "Idempotency-Key": "k-" + uuid.uuid4().hex}, json={"preview_version": 7})
        self.assertEqual(bad.json()["error"]["code"], "PREVIEW_MISMATCH")
        no_key = client.post(f"/api/v1/intake/batches/{staged.json()['id']}/commit", headers=self.steward,
                             json={"preview_version": 1})
        self.assertEqual(no_key.status_code, 422)

    def test_explorers_are_scoped(self):
        lead_items = get("/api/v1/incidents", self.lead, limit="200").json()
        self.assertTrue(lead_items["total"] > 0)
        self.assertEqual({i["offering_key"] for i in lead_items["items"]}, {"identity"})
        other = get("/api/v1/incidents", self.other).json()
        self.assertEqual({i["source_id"] for i in other["items"]} & {"I102"}, set())
        self.assertIn("I101", {i["source_id"] for i in other["items"]})  # same source ID, separate identity
        demo_i101 = get("/api/v1/incidents", self.manager, q="I101").json()["items"][0]["id"]
        self.assertEqual(get(f"/api/v1/work-items/{demo_i101}/history", self.other).status_code, 404)
        page1 = get("/api/v1/cases", self.manager, limit="10").json()
        page2 = get("/api/v1/cases", self.manager, limit="10", cursor=page1["next_cursor"]).json()
        self.assertFalse({i["id"] for i in page1["items"]} & {i["id"] for i in page2["items"]})

    def test_job_fence_blocks_stale_owner(self):
        with engine.begin() as conn:
            jid = jobs.enqueue(conn, None, "noop_test", {})
        with engine.begin() as conn:
            first = jobs.claim(conn, ["noop_test"], owner="w1", lease_seconds=1)
        with engine.begin() as conn:
            conn.execute(text("UPDATE job SET lease_until = now() - interval '1 second' WHERE id = :id"), {"id": jid})
        with engine.begin() as conn:
            second = jobs.claim(conn, ["noop_test"], owner="w2")
        self.assertGreater(second["fence"], first["fence"])
        with self.assertRaises(jobs.StaleFence):
            with engine.begin() as conn:
                jobs.complete(conn, jid, first["fence"], {"by": "w1"})
        with engine.begin() as conn:
            jobs.complete(conn, jid, second["fence"], {"by": "w2"})


if __name__ == "__main__":
    unittest.main()
