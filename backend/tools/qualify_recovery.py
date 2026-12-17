"""P11-R01 · backup, isolated restore, reconciliation and job replay (observed; no RTO/RPO targets are approved).

  1. pg_dump (custom format) of the source database, with SHA-256 of the archive;
  2. restore into a NEW isolated database;
  3. reconcile: migration revision, row counts of every table, per-organization counts of every org-scoped
     table, audit trail (count, max id, digest), immutability/guard trigger inventory;
  4. replay: run the durable job runner against the RESTORED database (a FULL connector re-read with the watermark
     cleared, which must replay onto the restored identities without accepting anything new) and confirm the source DB is untouched.
Usage: python tools/qualify_recovery.py --pg-bin <dir> --source p15_dev --target p15_restore --out recovery.json
Connection settings come from PGHOST/PGPORT/PGUSER/PGPASSWORD. Synthetic databases only.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psycopg


def q(db, sql):
    with psycopg.connect(dbname=db, autocommit=True) as c:
        cur = c.execute(sql)
        return cur.fetchall() if cur.description else []


def snapshot(db):
    tables = [r[0] for r in q(db, "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1")]
    counts = {t: q(db, f'SELECT count(*) FROM "{t}"')[0][0] for t in tables}
    scoped = [t for t in tables if q(db, f"SELECT 1 FROM information_schema.columns WHERE table_name='{t}' AND column_name='org_id'")]
    per_org = {t: {str(o): n for o, n in q(db, f'SELECT org_id, count(*) FROM "{t}" GROUP BY org_id ORDER BY 1')} for t in scoped}
    audit = q(db, "SELECT count(*), max(id), md5(string_agg(id::text || action || coalesce(target_id,''), ',' ORDER BY id)) FROM audit_event")[0]
    triggers = sorted(f"{r[0]}.{r[1]}" for r in q(db, "SELECT event_object_table, trigger_name FROM information_schema.triggers GROUP BY 1, 2"))
    return {"revision": q(db, "SELECT version_num FROM alembic_version")[0][0], "counts": counts, "per_org": per_org,
            "audit": {"count": audit[0], "max_id": audit[1], "digest": audit[2]}, "triggers": triggers}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pg-bin", required=True)
    ap.add_argument("--source", default="p15_dev")
    ap.add_argument("--target", default="p15_restore")
    ap.add_argument("--out", default="recovery-rehearsal.json")
    a = ap.parse_args()
    assert a.target not in (a.source, "postgres") and "restore" in a.target, "restore only into a dedicated isolated database"
    pg = lambda name: str(Path(a.pg_bin) / name)  # noqa: E731
    before = snapshot(a.source)
    work = Path(tempfile.mkdtemp(prefix="p15-backup-"))
    dump = work / f"{a.source}.dump"
    t0 = time.perf_counter()
    subprocess.run([pg("pg_dump"), "-Fc", "-d", a.source, "-f", str(dump)], check=True)
    t_dump = time.perf_counter() - t0
    sha = hashlib.sha256(dump.read_bytes()).hexdigest()
    q("postgres", f'DROP DATABASE IF EXISTS "{a.target}" WITH (FORCE)')
    q("postgres", f'CREATE DATABASE "{a.target}"')
    t1 = time.perf_counter()
    subprocess.run([pg("pg_restore"), "--no-owner", "--exit-on-error", "-d", a.target, str(dump)], check=True)
    t_restore = time.perf_counter() - t1
    restored = snapshot(a.target)
    diffs = {k: (before["counts"][k], restored["counts"].get(k)) for k in before["counts"] if before["counts"][k] != restored["counts"].get(k)}
    org_diffs = [t for t in before["per_org"] if before["per_org"][t] != restored["per_org"].get(t)]
    # Replay the job runner against the restored database only.
    replay_code = r"""
import json
from sqlalchemy import text
from app import jobs
from app.db import engine
from app.core import principal_ctx
from app.modules.integrations import start_sync
jobs.load_handlers()
with engine.begin() as c:
    org, pid, cid = c.execute(text("SELECT o.id, p.id, ic.id FROM organization o JOIN principal p ON p.subject='steward@demo' JOIN integration_connection ic ON ic.org_id=o.id AND ic.table_name='incident' AND ic.enabled AND ic.scenario='normal' WHERE o.key='demo' ORDER BY ic.created_at LIMIT 1")).one()
    ctx = principal_ctx(c, str(org), str(pid))
    c.execute(text("DELETE FROM source_watermark WHERE connection_id = :c"), {"c": cid})  # force a full re-read of the source
    sid = start_sync(c, ctx, str(cid), trigger="restore-replay")
done = jobs.drain(["integration_sync"])
with engine.connect() as c:
    j = c.execute(text("SELECT state, counts FROM sync_job WHERE id = :s"), {"s": sid}).one()
    pending = c.execute(text("SELECT count(*) FROM job WHERE state IN ('queued','running')")).scalar_one()
print(json.dumps({"sync_state": j[0], "counts": j[1], "jobs_processed": len(done), "jobs_still_pending": pending}))
"""
    env = {**os.environ, "PGDATABASE": a.target, "PYTHONIOENCODING": "utf-8"}
    t2 = time.perf_counter()
    rp = subprocess.run([sys.executable, "-c", replay_code], env=env, capture_output=True, text=True, cwd=str(Path(__file__).resolve().parent.parent))
    replay = json.loads(rp.stdout.strip().splitlines()[-1]) if rp.returncode == 0 else {"error": rp.stderr[-800:]}
    t_replay = time.perf_counter() - t2
    after_source = snapshot(a.source)
    result = {
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": a.source, "target": a.target,
        "targets": "no RTO/RPO targets approved; durations are observations only",
        "backup": {"format": "pg_dump custom", "bytes": dump.stat().st_size, "sha256": sha, "seconds": round(t_dump, 2)},
        "restore": {"seconds": round(t_restore, 2), "revision_source": before["revision"], "revision_restored": restored["revision"]},
        "reconciliation": {"tables": len(before["counts"]), "rows_total": sum(before["counts"].values()), "table_count_diffs": diffs,
                           "org_scoped_tables": len(before["per_org"]), "per_org_diffs": org_diffs,
                           "audit_equal": before["audit"] == restored["audit"], "audit": restored["audit"],
                           "triggers_equal": before["triggers"] == restored["triggers"], "trigger_count": len(restored["triggers"])},
        "replay": {**replay, "seconds": round(t_replay, 2)},
        "source_untouched_by_replay": before["counts"] == after_source["counts"],
        "observed_recovery_seconds": round(t_dump + t_restore + t_replay, 2),
    }
    ok = (not diffs and not org_diffs and result["reconciliation"]["audit_equal"] and result["reconciliation"]["triggers_equal"]
          and before["revision"] == restored["revision"] and replay.get("sync_state") == "succeeded"
          and replay.get("counts", {}).get("accepted") == 0 and replay.get("counts", {}).get("seen", 0) > 0 and result["source_untouched_by_replay"])
    result["result"] = "PASS" if ok else "FAIL"
    dump.unlink()
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, default=str)
    print(json.dumps({k: result[k] for k in ("result", "backup", "restore", "replay", "observed_recovery_seconds")}, default=str))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
