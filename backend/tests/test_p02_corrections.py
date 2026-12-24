"""P02 focused corrections from the Product Lead's P02 engineering review.

P02-FIND-001  Bounded spreadsheet parsing: limits are enforced while parsing; malformed or oversized spreadsheets
              get controlled validation responses; rejected files leave no staged or canonical rows.
P02-FIND-002  Worker denial and fencing: a stale worker cannot reset a batch or change the retry state of a job
              owned by a newer lease; revocation, lease reclaim, denial and batch recovery interact correctly.
P02-HIST      Historical observation visibility when a record moves between offering scopes: each observation and
              lifecycle event is visible according to the offering that owned the record at that time.
"""
import io
import unittest
import uuid
import zipfile
from unittest import mock

from sqlalchemy import text

from app import jobs
from app.db import engine
from app.modules import intake
from tests.helpers import client, get, login, post, put

HEADER = ["organization", "instance", "record_type", "source_id", "offering", "opened_at", "source_updated_at",
          "status", "resolver", "priority", "title"]


def xlsx_bytes(n_rows, extra_blank=0):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(HEADER)
    for i in range(n_rows):
        ws.append(["demo", "synthetic", "incident", f"XB{i}", "identity", "2026-12-01T09:00:00Z",
                   "2026-12-02T09:00:00Z", "Open", "identity", "P2", "Bounded"])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def zip_bytes(members):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(name, data)
    return out.getvalue()


def run_claimed(job):
    """Execute an already-claimed job as the worker does. Before the correction there was no jobs.execute, so the
    fallback repeats the pre-correction runner steps (handler, then fenced completion, failures recorded by fail())."""
    if hasattr(jobs, "execute"):
        return jobs.execute(job)
    try:
        with engine.begin() as conn:
            outcome = jobs.HANDLERS[job["kind"]](conn, job)
            jobs.complete(conn, job["id"], job["fence"], outcome)
    except jobs.StaleFence:
        pass
    except Exception as exc:
        jobs.fail(job["id"], job["fence"], type(exc).__name__, job["attempt"], job["max_attempts"])


def counts():
    with engine.connect() as c:
        return c.execute(text("SELECT (SELECT count(*) FROM import_batch), (SELECT count(*) FROM staged_row), "
                              "(SELECT count(*) FROM source_record), (SELECT count(*) FROM record_observation)")).one()


class P02Corrections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin = login("admin@demo")
        cls.steward = login("steward@demo")
        cls.profile = next(p["id"] for p in get("/api/v1/intake/profiles", cls.steward).json()["items"]
                           if p["record_type"] == "work_item")

    def upload(self, data, filename, headers=None):
        return client.post("/api/v1/intake/batches", headers=headers or self.steward,
                           data={"profile_id": self.profile, "cutoff": "2026-12-15T23:00:00Z"},
                           files={"file": (filename, io.BytesIO(data), "application/octet-stream")})

    def commit(self, batch_id, headers):
        return client.post(f"/api/v1/intake/batches/{batch_id}/commit", json={"preview_version": 1},
                           headers={**headers, "Idempotency-Key": str(uuid.uuid4())})

    def member(self, role, scope=None):
        subject = f"p02c-{uuid.uuid4().hex[:8]}@demo"
        r = post("/api/v1/admin/memberships", self.admin, {"subject": subject, "display_name": "P02 Correction Check",
                                                           "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        return login(subject), subject

    # ------------------------------------------------------------------ P02-FIND-001
    def test_find001_row_limit_enforced_while_parsing(self):
        """Rows are counted as they are read; parsing stops at the limit instead of reading the whole sheet."""
        from openpyxl.worksheet._read_only import ReadOnlyWorksheet
        real = ReadOnlyWorksheet.iter_rows
        consumed = {"n": 0}

        def counting(self_ws, *a, **k):
            for row in real(self_ws, *a, **k):
                consumed["n"] += 1
                yield row

        data = xlsx_bytes(400)
        before = counts()
        with mock.patch.object(intake, "MAX_ROWS", 50), mock.patch.object(ReadOnlyWorksheet, "iter_rows", counting):
            r = self.upload(data, "many.xlsx")
        self.assertEqual(r.status_code, 413, r.text)
        self.assertEqual(r.json()["error"]["code"], "TOO_MANY_ROWS")
        self.assertLessEqual(consumed["n"], 52)  # header + limit + the one row that proves the excess
        csv_data = (",".join(HEADER) + "\n" + "".join(
            f"demo,synthetic,incident,XC{i},identity,2026-12-01T09:00:00Z,2026-12-02T09:00:00Z,Open,identity,P2,x\n"
            for i in range(400))).encode()
        with mock.patch.object(intake, "MAX_ROWS", 50):
            self.assertEqual(self.upload(csv_data, "many.csv").json()["error"]["code"], "TOO_MANY_ROWS")
        self.assertEqual(counts(), before)

    def test_find001_columns_capped_consistently(self):
        """Only the first MAX_COLUMNS columns are read and kept, for CSV and XLSX alike."""
        wide = [f"c{i}" for i in range(intake.MAX_COLUMNS + 6)]
        csv_data = (",".join(wide) + "\n" + ",".join("v" for _ in wide) + "\n").encode()
        header, rows = intake.parse_upload(csv_data, "wide.csv")
        self.assertEqual((len(header), set(rows[0])), (intake.MAX_COLUMNS, set(wide[:intake.MAX_COLUMNS])))
        from openpyxl import Workbook
        wb = Workbook()
        wb.active.append(wide)
        wb.active.append(["v"] * len(wide))
        out = io.BytesIO()
        wb.save(out)
        header, rows = intake.parse_upload(out.getvalue(), "wide.xlsx")
        self.assertEqual((len(header), set(rows[0])), (intake.MAX_COLUMNS, set(wide[:intake.MAX_COLUMNS])))

    def test_find001_expansion_bounded_before_parsing(self):
        """A small compressed file that expands beyond the limit is refused without opening the workbook."""
        bomb = zip_bytes({"[Content_Types].xml": "<Types/>", "xl/workbook.xml": "<workbook/>",
                          "xl/worksheets/sheet1.xml": "<sheetData>" + " " * (intake.MAX_XLSX_EXPANDED_BYTES + 1) + "</sheetData>"})
        self.assertLess(len(bomb), intake.MAX_UPLOAD_BYTES)
        before = counts()
        with mock.patch("openpyxl.load_workbook", side_effect=AssertionError("workbook must not be opened")):
            r = self.upload(bomb, "bomb.xlsx")
        self.assertEqual(r.status_code, 413, r.text)
        self.assertEqual(r.json()["error"]["code"], "SPREADSHEET_TOO_LARGE")
        self.assertEqual(counts(), before)

    def test_find001_malformed_spreadsheets_controlled(self):
        good = xlsx_bytes(3)
        with zipfile.ZipFile(io.BytesIO(good)) as z:
            members = {n: z.read(n) for n in z.namelist()}
        sheet = next(n for n in members if n.startswith("xl/worksheets/sheet"))
        truncated = dict(members, **{sheet: members[sheet][: len(members[sheet]) // 2]})  # cut mid-XML
        cases = {"not-a-zip.xlsx": b"this is not a spreadsheet",
                 "no-workbook.xlsx": zip_bytes({"hello.txt": "x"}),
                 "truncated-sheet.xlsx": zip_bytes(truncated)}
        before = counts()
        for name, data in cases.items():
            r = self.upload(data, name)
            self.assertEqual(r.status_code, 422, f"{name}: {r.status_code} {r.text[:200]}")
            self.assertEqual(r.json()["error"]["code"], "MALFORMED_SPREADSHEET", name)
        self.assertEqual(counts(), before)
        self.assertEqual(self.upload(good, "good.xlsx").status_code, 201)  # a valid workbook still stages

    # ------------------------------------------------------------------ P02-FIND-002
    def stage_and_queue(self, headers):
        sid = f"FN{uuid.uuid4().hex[:6]}"
        data = (",".join(HEADER) + f"\ndemo,synthetic,incident,{sid},identity,2026-12-01T09:00:00Z,"
                "2026-12-02T09:00:00Z,Open,identity,P2,Fence\n").encode()
        staged = self.upload(data, "fence.csv", headers)
        self.assertEqual(staged.status_code, 201, staged.text)
        self.assertEqual(self.commit(staged.json()["id"], headers).status_code, 202)
        return staged.json()["id"]

    def job_for(self, bid):
        with engine.connect() as c:
            return c.execute(text("SELECT id, state, fence, attempt, max_attempts, lease_owner, error FROM job "
                                  "WHERE input_ref->>'batch_id' = :b"), {"b": bid}).mappings().one()

    def batch_state(self, bid):
        return get(f"/api/v1/intake/batches/{bid}", self.steward).json()["batch"]["state"]

    def revoke_all(self, subject):
        for m in get("/api/v1/admin/memberships", self.admin).json()["items"]:
            if m["subject"] == subject:
                for g in m["grants"]:
                    put(f"/api/v1/admin/grants/{g['id']}", self.admin, {"action": "revoke", "expected_version": g["version"]})

    def claim(self, bid, owner):
        with engine.begin() as c:
            job = jobs.claim(c, ["intake_commit"], owner=owner)
        self.assertIsNotNone(job)
        self.assertEqual(str(job["input_ref"]["batch_id"]), bid)
        return job

    def expire_lease(self, bid):
        with engine.begin() as c:
            c.execute(text("UPDATE job SET lease_until = now() - interval '1 second' WHERE input_ref->>'batch_id' = :b"),
                      {"b": bid})

    def test_find002_stale_worker_cannot_reset_batch_or_retry_state(self):
        """Revocation -> worker A claims -> lease expires -> worker B reclaims -> stale A's denial changes nothing."""
        who, subject = self.member("data_steward")
        bid = self.stage_and_queue(who)
        self.revoke_all(subject)
        a = self.claim(bid, "worker-a")
        self.expire_lease(bid)
        b = self.claim(bid, "worker-b")
        self.assertGreater(b["fence"], a["fence"])
        snapshot = self.job_for(bid)
        run_claimed(a)  # stale owner: its denial must not touch the batch or the job
        self.assertEqual(self.batch_state(bid), "committing")
        after_a = self.job_for(bid)
        self.assertEqual((after_a["state"], after_a["fence"], after_a["max_attempts"], after_a["lease_owner"], after_a["error"]),
                         (snapshot["state"], snapshot["fence"], snapshot["max_attempts"], "worker-b", snapshot["error"]))
        with engine.connect() as c:
            denied = c.execute(text("SELECT count(*) FROM audit_event WHERE target_id = :b AND result = 'denied'"),
                               {"b": bid}).scalar_one()
        self.assertEqual(denied, 0)
        run_claimed(b)  # current owner applies the denial
        final = self.job_for(bid)
        self.assertEqual((final["state"], final["error"]), ("failed", "CommitNotAuthorized"))
        self.assertEqual(self.batch_state(bid), "staged")
        # Recovery: an authorized steward commits the same batch; a late replay of either stale job changes nothing.
        self.assertEqual(self.commit(bid, self.steward).status_code, 202)
        jobs.drain(["intake_commit"])
        self.assertEqual(self.batch_state(bid), "committed")
        run_claimed(a)
        run_claimed(b)
        self.assertEqual(self.batch_state(bid), "committed")
        with engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT count(*) FROM audit_event WHERE target_id = :b AND result = 'denied'"),
                                       {"b": bid}).scalar_one(), 1)

    def test_find002_stale_worker_cannot_commit_after_reclaim(self):
        """An authorized job reclaimed by a newer worker: the stale owner's apply rolls back entirely."""
        bid = self.stage_and_queue(self.steward)
        a = self.claim(bid, "worker-a")
        self.expire_lease(bid)
        b = self.claim(bid, "worker-b")
        before = counts()
        run_claimed(a)
        self.assertEqual(self.batch_state(bid), "committing")
        self.assertEqual(counts(), before)
        run_claimed(b)
        self.assertEqual(self.batch_state(bid), "committed")
        self.assertEqual(self.job_for(bid)["state"], "succeeded")

    # ------------------------------------------------------------------ P02-HIST
    def test_history_follows_offering_at_each_observation(self):
        sid = f"MV{uuid.uuid4().hex[:6]}"

        def stage_commit(offering, version, status):
            data = (",".join(HEADER) + f"\ndemo,synthetic,incident,{sid},{offering},2026-11-01T09:00:00Z,"
                    f"{version},{status},,P2,Moves between offerings\n").encode()
            staged = self.upload(data, "move.csv")
            self.assertEqual(staged.status_code, 201, staged.text)
            self.assertEqual(self.commit(staged.json()["id"], self.steward).status_code, 202)
            jobs.drain(["intake_commit"])

        stage_commit("identity", "2026-11-02T09:00:00Z", "Open")
        stage_commit("developer", "2026-11-05T09:00:00Z", "In Progress")
        with engine.begin() as c:
            rec = c.execute(text("SELECT id, org_id, connection_id, namespace, record_type FROM source_record "
                                 "WHERE source_id = :s"), {"s": sid}).mappings().one()
            rid = str(rec["id"])
            for key, at in (("e-identity", "2026-11-03T09:00:00Z"), ("e-developer", "2026-11-06T09:00:00Z")):
                c.execute(text("""INSERT INTO record_event(id, org_id, connection_id, namespace, record_type, source_id,
                                  event_key, event_at, event_type, to_value) VALUES (gen_random_uuid(), :o, :c, :ns,
                                  :rt, :s, :k, :at, 'status', 'probe')"""),
                          {"o": rec["org_id"], "c": rec["connection_id"], "ns": rec["namespace"],
                           "rt": rec["record_type"], "s": sid, "k": key, "at": at})
        identity_lead = login("lead.identity@demo")
        developer_lead, _ = self.member("offering_lead", "developer")
        neither, _ = self.member("offering_lead", "erp")

        full = get(f"/api/v1/work-items/{rid}/history", self.steward).json()
        self.assertEqual(sorted(o["payload"]["offering_key"] for o in full["observations"]), ["developer", "identity"])

        dev = get(f"/api/v1/work-items/{rid}/history", developer_lead)
        self.assertEqual(dev.status_code, 200)
        self.assertEqual([o["payload"]["offering_key"] for o in dev.json()["observations"]], ["developer"])
        self.assertTrue(dev.json()["current_visible"])
        self.assertEqual([e["event_key"] for e in dev.json()["events"]], ["e-developer"])
        self.assertEqual(sorted(e["event_key"] for e in full["events"]), ["e-developer", "e-identity"])

        old = get(f"/api/v1/work-items/{rid}/history", identity_lead)
        self.assertEqual(old.status_code, 200, old.text)  # historical owner keeps its own period
        body = old.json()
        self.assertEqual([o["payload"]["offering_key"] for o in body["observations"]], ["identity"])
        self.assertFalse(body["current_visible"])
        self.assertEqual([e["event_key"] for e in body["events"]], ["e-identity"])
        for field in ("status", "offering", "offering_key", "resolver", "title", "provider_version"):
            self.assertIsNone(body["record"].get(field), field)

        self.assertEqual(get(f"/api/v1/work-items/{rid}/history", neither).status_code, 404)


if __name__ == "__main__":
    unittest.main()
