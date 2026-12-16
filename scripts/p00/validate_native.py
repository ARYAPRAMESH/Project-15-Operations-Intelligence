"""P00 native-runtime acceptance harness (local synthetic data only).

Runs the P00 checks from Set 04 against a *fresh* PostgreSQL database using the
unchanged baseline services (Alembic, seed, worker, FastAPI, Next.js):

  P00-F01  migrate twice, seed twice -> one revision, 2 offerings, 4 records, 3 open
  P00-I01  probe twice -> one durable completed probe, heartbeat advances; stale worker shown
  P00-N01  uninitialised and stopped PostgreSQL -> readiness 503, UI unavailable state
  P00-U01  browser desktop/narrow -> same counts as API, readable, keyboard-safe
  P00-R01  restart on the same database -> no duplicates, no completed-state regression
  P00-V01  database marked with a newer revision -> readiness 503, upgrade refused

It is intended for a loopback-only developer machine where Docker is not
available. It never touches a database other than --database, which it drops
and recreates. Do not point it at anything but a disposable synthetic cluster.

Example (Windows, portable PostgreSQL 17.12 already initialised and running):
  python scripts/p00/validate_native.py --pg-bin C:/pg/bin --pgdata C:/pg/data \
      --python C:/venv/Scripts/python.exe --evidence docs/evidence/p00
"""
import argparse
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
WEB = ROOT / "web"
EXE = ".exe" if os.name == "nt" else ""


class Harness:
    def __init__(self, args):
        self.a = args
        self.out = Path(args.evidence).resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        self.logdir = self.out / "logs"
        self.logdir.mkdir(exist_ok=True)
        self.transcript = []
        self.results = []
        self.procs = {}
        self.env = dict(os.environ, PGHOST="127.0.0.1", PGPORT=str(args.pg_port), PGDATABASE=args.database,
                        PGUSER=args.pg_user, PGPASSWORD=args.pg_password, OPS_MODE="local-synthetic",
                        PYTHONUNBUFFERED="1", NEXT_TELEMETRY_DISABLED="1",
                        OPS_API_ORIGIN=f"http://127.0.0.1:{args.api_port}")
        self.api = f"http://127.0.0.1:{args.api_port}"
        self.web = f"http://127.0.0.1:{args.web_port}"

    # ---------- utilities ----------
    def log(self, line):
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%SZ")
        text = f"[{stamp}] {line}"
        print(text, flush=True)
        self.transcript.append(text)

    def record(self, check, name, ok, detail=""):
        status = "PASS" if ok else "FAIL"
        self.results.append({"check": check, "name": name, "status": status, "detail": detail})
        self.log(f"{status}: {check} {name}" + (f" | {detail}" if detail != "" else ""))

    def run(self, cmd, cwd=None, check=True, quiet=False):
        shown = " ".join(str(c) for c in cmd)
        self.log(f"$ {shown}")
        proc = subprocess.run([str(c) for c in cmd], cwd=cwd, env=self.env, capture_output=True, text=True)
        output = (proc.stdout + proc.stderr).strip()
        if output and not quiet:
            for line in output.splitlines()[-25:]:
                self.transcript.append("    " + line)
        if check and proc.returncode != 0:
            raise RuntimeError(f"command failed ({proc.returncode}): {shown}\n{output}")
        return proc.returncode, output

    def pg(self, tool):
        return Path(self.a.pg_bin) / f"{tool}{EXE}"

    def sql(self, statement, database=None):
        _, out = self.run([self.pg("psql"), "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1",
                           "-p", self.a.pg_port, "-U", self.a.pg_user, "-d", database or self.a.database,
                           "-c", statement], quiet=True)
        return out.strip()

    def http(self, path, base=None):
        url = (base or self.api) + path
        try:
            with urlopen(url, timeout=10) as response:
                return response.status, response.read().decode(), response.headers
        except HTTPError as error:
            return error.code, error.read().decode(), error.headers
        except URLError as error:
            return 0, str(error), {}

    def wait_http(self, url, timeout=60):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with urlopen(url, timeout=3):
                    return True
            except HTTPError:
                return True
            except (URLError, OSError):
                time.sleep(0.5)
        raise RuntimeError(f"timeout waiting for {url}")

    def port_free(self, port):
        with socket.socket() as s:
            return s.connect_ex(("127.0.0.1", port)) != 0

    def start(self, name, cmd, cwd):
        handle = open(self.logdir / f"{name}.log", "a", encoding="utf-8")
        handle.write(f"\n=== start {datetime.now(timezone.utc).isoformat()} ===\n")
        handle.flush()
        self.log(f"start {name}: {' '.join(str(c) for c in cmd)}")
        self.procs[name] = (subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=self.env, stdout=handle,
                                             stderr=subprocess.STDOUT), handle)

    def stop(self, name):
        proc, handle = self.procs.pop(name, (None, None))
        if proc is None:
            return
        self.log(f"stop {name}")
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        handle.close()

    def start_services(self, worker=True):
        py = self.a.python
        self.start("api", [py, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", self.a.api_port,
                           "--no-access-log"], BACKEND)
        if worker:
            self.start("worker", [py, "-m", "app.worker"], BACKEND)
        self.start("web", [self.a.node, WEB / "node_modules" / "next" / "dist" / "bin" / "next", "start",
                           "--hostname", "127.0.0.1", "--port", self.a.web_port], WEB)
        self.wait_http(self.api + "/health/live")
        self.wait_http(self.web + "/")

    def stop_services(self):
        for name in ("web", "worker", "api"):
            self.stop(name)

    def pg_ctl(self, action):
        cmd = [self.pg("pg_ctl"), "-D", self.a.pgdata, "-w"]
        if action == "start":
            cmd += ["-l", str(self.logdir / "postgres.log"), "-o",
                    f"-p {self.a.pg_port} -c listen_addresses=127.0.0.1", "start"]
        else:
            cmd += ["-m", "fast", "stop"]
        # The postmaster inherits stdio handles on Windows; never attach a pipe or
        # the call blocks for the server's lifetime. Send output to a log file.
        self.log(f"$ pg_ctl {action}")
        with open(self.logdir / "pg_ctl.log", "a", encoding="utf-8") as handle:
            rc = subprocess.run([str(c) for c in cmd], env=self.env, stdin=subprocess.DEVNULL, stdout=handle,
                                stderr=subprocess.STDOUT).returncode
        if rc != 0:
            raise RuntimeError(f"pg_ctl {action} failed ({rc})")
        self.log(f"   pg_ctl {action}: ok")

    def summary(self):
        status, body, _ = self.http("/api/v1/foundation/summary")
        return status, (json.loads(body) if status == 200 else body)

    def ui(self, mode, label):
        if not self.a.browser:
            self.record("P00-U01" if mode == "data" else "P00-N01", f"browser check [{label}]", False,
                        "NOT_RUN: no --browser supplied")
            return
        env = dict(self.env, BROWSER_PATH=self.a.browser)
        if self.a.playwright_core:
            env["PLAYWRIGHT_CORE"] = self.a.playwright_core
        cmd = [self.a.node, ROOT / "scripts" / "p00" / "ui_check.cjs", mode, self.web, self.api,
               self.out / "screenshots", label]
        self.log(f"$ node scripts/p00/ui_check.cjs {mode} {self.web} {self.api} <evidence>/screenshots {label}")
        proc = subprocess.run([str(c) for c in cmd], env=env, capture_output=True, text=True)
        for line in (proc.stdout + proc.stderr).strip().splitlines():
            self.transcript.append("    " + line)
            print("    " + line)
        check = {"data": "P00-U01", "unavailable": "P00-N01", "empty": "P00-N01"}[mode]
        self.record(check, f"browser check [{label}] desktop 1280px + narrow 360px", proc.returncode == 0,
                    f"see screenshots/{label}.json")

    # ---------- scenario ----------
    def environment(self):
        self.log("== Environment")
        _, commit = self.run(["git", "rev-parse", "HEAD"], cwd=ROOT)
        _, status = self.run(["git", "status", "--porcelain"], cwd=ROOT)
        _, pyver = self.run([self.a.python, "--version"])
        _, pgver = self.run([self.pg("postgres"), "--version"])
        _, nodever = self.run([self.a.node, "--version"])
        nextver = json.loads((WEB / "node_modules" / "next" / "package.json").read_text())["version"]
        self.envinfo = {"commit": commit, "worktree_clean": status == "", "os": platform.platform(),
                        "python": pyver, "postgres": pgver, "node": nodever, "next": nextver,
                        "browser": self.a.browser or "none", "docker": shutil.which("docker") or "unavailable",
                        "database": self.a.database, "ports": {"pg": self.a.pg_port, "api": self.a.api_port,
                                                               "web": self.a.web_port}}
        for key, value in self.envinfo.items():
            self.log(f"   {key}: {value}")
        # Source manifest check (baseline files must be byte-identical).
        bad = []
        import hashlib
        for line in (ROOT / "SOURCE_MANIFEST.sha256").read_text().splitlines():
            digest, name = line.split(None, 1)
            if hashlib.sha256((ROOT / name.strip()).read_bytes()).hexdigest() != digest:
                bad.append(name)
        self.record("P00-BASE", "SOURCE_MANIFEST.sha256 verifies (30 baseline files unchanged)", not bad,
                    "all OK" if not bad else f"mismatch: {bad}")
        guarded = subprocess.run([self.a.python, "-c", "import app.main"], cwd=BACKEND,
                                 env=dict(self.env, OPS_MODE="production"), capture_output=True, text=True)
        self.record("P00-BASE", "runtime refuses any OPS_MODE other than local-synthetic",
                    guarded.returncode != 0 and "P00 supports only local-synthetic mode" in guarded.stderr,
                    f"rc={guarded.returncode}")

    def fresh_database(self):
        self.log("== Fresh database")
        for port in (int(self.a.api_port), int(self.a.web_port)):
            if not self.port_free(port):
                raise RuntimeError(f"port {port} already in use")
        self.sql(f"DROP DATABASE IF EXISTS {self.a.database} WITH (FORCE)", database="postgres")
        self.sql(f"CREATE DATABASE {self.a.database}", database="postgres")
        self.log(f"   created empty database {self.a.database}")

    def uninitialised(self):
        self.log("== P00-N01a: services against an uninitialised (unmigrated) database")
        self.start_services(worker=False)
        status, body, headers = self.http("/health/live")
        self.record("P00-N01", "liveness independent of database (200 alive)", status == 200 and
                    json.loads(body) == {"status": "alive"}, f"{status} {body}")
        status, body, _ = self.http("/health/ready")
        self.record("P00-N01", "readiness on unmigrated DB returns 503", status == 503, f"{status} {body}")
        status, body = self.summary()
        self.record("P00-N01", "summary on unmigrated DB returns 503 DATABASE_UNAVAILABLE", status == 503,
                    f"{status} {body}")
        status, page, _ = self.http("/", base=self.web)
        self.record("P00-N01", "SSR workspace shows API-unavailable state (unmigrated)",
                    status == 200 and "baseline API is unavailable" in page, f"HTTP {status}")
        self.ui("unavailable", "n01-unmigrated")
        rc, out = self.run([self.a.python, "-m", "app.worker", "--once"], cwd=BACKEND, check=False)
        self.record("P00-N01", "worker --once on unmigrated DB exits non-zero without crash",
                    rc == 1 and "worker_database_unavailable" in out, f"rc={rc}")
        self.stop_services()

    def migrate_and_seed(self):
        self.log("== P00-F01: migrate twice, seed twice")
        self.run([self.a.python, "-m", "alembic", "upgrade", "head"], cwd=BACKEND)
        self.run([self.a.python, "-m", "alembic", "upgrade", "head"], cwd=BACKEND)
        _, current = self.run([self.a.python, "-m", "alembic", "current"], cwd=BACKEND)
        versions = self.sql("SELECT string_agg(version_num, ',') || '|' || count(*) FROM alembic_version")
        self.record("P00-F01", "migration applied twice -> exactly one revision 0001_p00",
                    versions == "0001_p00|1" and "0001_p00 (head)" in current, versions)
        # Empty (migrated, unseeded) collection must be distinguishable from API-unavailable.
        self.start_services(worker=False)
        status, data = self.summary()
        self.record("P00-N01", "migrated but unseeded -> 200 with empty offerings (not 503)",
                    status == 200 and data["offerings"] == [], f"{status} {data}")
        status, page, _ = self.http("/", base=self.web)
        self.record("P00-N01", "SSR shows empty-collection state distinct from unavailable",
                    "No synthetic offerings are loaded" in page and "baseline API is unavailable" not in page,
                    f"HTTP {status}")
        self.ui("empty", "n01-empty-seeded-collection")
        self.stop_services()
        self.run([self.a.python, "-m", "app.seed"], cwd=BACKEND)
        self.run([self.a.python, "-m", "app.seed"], cwd=BACKEND)
        counts = self.sql("SELECT (SELECT count(*) FROM p00_offering) || '/' || (SELECT count(*) FROM p00_work_item)"
                          " || '/' || (SELECT count(*) FROM p00_work_item WHERE state='open') || '/' ||"
                          " (SELECT count(*) FROM p00_job)")
        self.record("P00-F01", "seed applied twice -> 2 offerings / 4 records / 3 open / 1 job (SQL)",
                    counts == "2/4/3/1", counts)

    def probe(self):
        self.log("== P00-I01: worker probe twice")
        self.run([self.a.python, "-m", "app.worker", "--once"], cwd=BACKEND)
        first = self.sql("SELECT status || '|' || completed_at FROM p00_job WHERE id='p00-probe'")
        hb1 = self.sql("SELECT last_seen FROM p00_worker_heartbeat WHERE worker_key='main'")
        time.sleep(1.2)
        self.run([self.a.python, "-m", "app.worker", "--once"], cwd=BACKEND)
        second = self.sql("SELECT status || '|' || completed_at FROM p00_job WHERE id='p00-probe'")
        hb2 = self.sql("SELECT last_seen FROM p00_worker_heartbeat WHERE worker_key='main'")
        jobs = self.sql("SELECT string_agg(id || ':' || status, ',') FROM p00_job")
        self.record("P00-I01", "probe run twice -> single succeeded job, completed_at unchanged",
                    first == second and first.startswith("succeeded|") and jobs == "p00-probe:succeeded",
                    f"first={first} second={second} jobs={jobs}")
        self.record("P00-I01", "heartbeat advances between ticks", hb2 > hb1, f"{hb1} -> {hb2}")
        self.probe_completed_at = first
        # Concurrent claim: two workers racing must not double-complete (FOR UPDATE SKIP LOCKED).
        self.sql("INSERT INTO p00_job(id, kind, status) VALUES ('p00-race','probe','queued')")
        procs = [subprocess.Popen([self.a.python, "-m", "app.worker", "--once"], cwd=BACKEND, env=self.env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(4)]
        outputs = [p.communicate(timeout=60)[0] for p in procs]
        claims = sum(o.count('"job_id": "p00-race"') for o in outputs)
        state = self.sql("SELECT status FROM p00_job WHERE id='p00-race'")
        self.record("P00-I01", "4 concurrent workers -> extra probe claimed exactly once",
                    claims == 1 and state == "succeeded", f"claims={claims} state={state}")
        self.sql("DELETE FROM p00_job WHERE id='p00-race'")

    def running_stack(self, tag):
        self.log(f"== Running stack ({tag})")
        self.start_services(worker=True)
        hb_a = self.sql("SELECT last_seen FROM p00_worker_heartbeat WHERE worker_key='main'")
        time.sleep(6.5)
        hb_b = self.sql("SELECT last_seen FROM p00_worker_heartbeat WHERE worker_key='main'")
        self.record("P00-I01", f"continuous worker heartbeat advances (~5 s cadence) [{tag}]", hb_b > hb_a,
                    f"{hb_a} -> {hb_b}")
        status, body, headers = self.http("/health/ready")
        self.record("P00-F01", f"readiness 200 ready/0001_p00 [{tag}]",
                    status == 200 and json.loads(body) == {"status": "ready", "schema_revision": "0001_p00"}, body)
        status, data = self.summary()
        self.envinfo.setdefault("summaries", {})[tag] = data
        ok = (status == 200 and len(data["offerings"]) == 2 and sum(o["total"] for o in data["offerings"]) == 4
              and sum(o["open"] for o in data["offerings"]) == 3 and data["jobs"] == {"succeeded": 1}
              and data["worker"]["state"] == "active" and data["mode"] == "local-synthetic")
        self.record("P00-F01", f"API summary: 2 offerings, 4 records, 3 open, 1 succeeded probe, worker active [{tag}]",
                    ok, json.dumps(data))
        status, _, headers = self.http("/api/v1/foundation/summary")
        corr = headers.get("X-Correlation-ID")  # HTTPMessage lookup is case-insensitive
        time.sleep(0.5)
        api_log = (self.logdir / "api.log").read_text(encoding="utf-8", errors="replace")
        self.record("P00-BASE", f"correlation ID returned and logged with route/status [{tag}]",
                    bool(corr) and corr in api_log and headers.get("Cache-Control") == "no-store",
                    f"X-Correlation-ID={corr}")
        if tag == "initial":
            self.correlation_id = corr
        status, _, _ = self.http("/api/v1/unknown")
        self.record("P00-BASE", f"unknown API route returns 404 [{tag}]", status == 404, status)
        # Baseline regression suite + smoke supplied with v0.2.0.
        rc, out = self.run([self.a.python, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=BACKEND,
                           check=False)
        self.record("P00-BASE", f"baseline unittest suite (2 tests) [{tag}]", rc == 0 and "OK" in out,
                    out.splitlines()[-1] if out else rc)
        rc, out = self.run([self.a.python, ROOT / "scripts" / "smoke.py", "--api", self.api, "--web", self.web],
                           check=False)
        self.record("P00-BASE", f"baseline scripts/smoke.py [{tag}]", rc == 0, out.splitlines()[-1] if out else rc)
        self.ui("data", f"u01-{tag}")
        listeners = self.listeners()
        self.record("P00-BASE", f"listeners bound to loopback only [{tag}]",
                    all(l.startswith("127.0.0.1:") for l in listeners) and len(listeners) >= 3, listeners)

    def listeners(self):
        ports = {str(self.a.pg_port), str(self.a.api_port), str(self.a.web_port)}
        if os.name != "nt":
            return ["UNKNOWN"]
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
        found = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[3] == "LISTENING" and parts[1].rsplit(":", 1)[-1] in ports:
                found.add(parts[1])
        return sorted(found)

    def stale_worker(self):
        self.log("== P00-I01b: worker stopped -> heartbeat ages -> reported stale, not active")
        self.stop("worker")
        self.sql("UPDATE p00_worker_heartbeat SET last_seen = now() - interval '45 seconds' WHERE worker_key='main'")
        status, data = self.summary()
        self.record("P00-I01", "heartbeat older than 30 s reported as worker 'stale'",
                    status == 200 and data["worker"]["state"] == "stale", f"{status} {data.get('worker')}")
        status, page, _ = self.http("/", base=self.web)
        self.record("P00-I01", "SSR workspace shows stale worker state from API", "<dd>stale</dd>" in page,
                    f"HTTP {status}")
        self.start("worker", [self.a.python, "-m", "app.worker"], BACKEND)
        time.sleep(4)
        status, data = self.summary()
        self.record("P00-I01", "worker restart returns state to 'active'; probe still single/succeeded",
                    data["worker"]["state"] == "active" and data["jobs"] == {"succeeded": 1}, f"{data.get('worker')}")

    def outage(self):
        self.log("== P00-N01b: PostgreSQL stopped while API and web are running")
        self.pg_ctl("stop")
        status, body, _ = self.http("/health/live")
        self.record("P00-N01", "liveness still 200 during DB outage", status == 200, body)
        status, body, _ = self.http("/health/ready")
        self.record("P00-N01", "readiness 503 during DB outage", status == 503, f"{status} {body}")
        status, body = self.summary()
        self.record("P00-N01", "summary 503 DATABASE_UNAVAILABLE during outage (no stale data served)",
                    status == 503 and "DATABASE_UNAVAILABLE" in str(body), f"{status} {body}")
        status, page, _ = self.http("/", base=self.web)
        self.record("P00-N01", "SSR workspace shows API-unavailable during outage",
                    status == 200 and "baseline API is unavailable" in page, f"HTTP {status}")
        self.ui("unavailable", "n01-db-outage")
        self.stop_services()

    def restart(self):
        self.log("== P00-R01: restart against the same database")
        self.pg_ctl("start")
        # Compose 'migrate' service equivalent runs on every start.
        self.run([self.a.python, "-m", "alembic", "upgrade", "head"], cwd=BACKEND)
        self.run([self.a.python, "-m", "app.seed"], cwd=BACKEND)
        counts = self.sql("SELECT (SELECT count(*) FROM p00_offering) || '/' || (SELECT count(*) FROM p00_work_item)"
                          " || '/' || (SELECT count(*) FROM p00_work_item WHERE state='open') || '/' ||"
                          " (SELECT count(*) FROM p00_job)")
        after = self.sql("SELECT status || '|' || completed_at FROM p00_job WHERE id='p00-probe'")
        self.record("P00-R01", "restart + re-migrate + re-seed -> still 2/4/3/1, no duplicates",
                    counts == "2/4/3/1", counts)
        self.record("P00-R01", "completed probe not regressed (status and completed_at unchanged)",
                    after == self.probe_completed_at, f"before={self.probe_completed_at} after={after}")
        self.running_stack("after-restart")
        self.stop_services()

    def newer_revision(self):
        self.log("== P00-V01: database marked newer than the baseline migration")
        self.sql("UPDATE alembic_version SET version_num='0002_future_unknown'")
        self.start("api", [self.a.python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port",
                           self.a.api_port, "--no-access-log"], BACKEND)
        self.wait_http(self.api + "/health/live")
        status, body, _ = self.http("/health/ready")
        self.record("P00-V01", "readiness rejects newer/unknown revision with 503", status == 503, f"{status} {body}")
        rc, out = self.run([self.a.python, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=False)
        self.record("P00-V01", "alembic upgrade refuses unknown newer revision (non-zero, no schema change)",
                    rc != 0 and "0002_future_unknown" in out, f"rc={rc}: {out.splitlines()[-1] if out else ''}")
        self.stop("api")
        self.sql("UPDATE alembic_version SET version_num='0001_p00'")
        rc, _ = self.run([self.a.python, "-m", "alembic", "current"], cwd=BACKEND, check=False)
        self.log("   restored revision 0001_p00 for evidence database")

    def finish(self, error=None):
        self.stop_services()
        passed = sum(r["status"] == "PASS" for r in self.results)
        failed = sum(r["status"] == "FAIL" for r in self.results)
        self.log(f"== RESULT: {passed} PASS, {failed} FAIL" + (f", ABORTED: {error}" if error else ""))
        (self.out / "p00-native-transcript.txt").write_text("\n".join(self.transcript) + "\n", encoding="utf-8")
        (self.out / "p00-results.json").write_text(json.dumps(
            {"environment": self.envinfo, "correlation_id": getattr(self, "correlation_id", None),
             "results": self.results, "aborted": str(error) if error else None}, indent=2), encoding="utf-8")
        return 0 if failed == 0 and not error else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pg-bin", required=True)
    parser.add_argument("--pgdata", required=True)
    parser.add_argument("--pg-port", default="55432")
    parser.add_argument("--pg-user", default="ops")
    parser.add_argument("--pg-password", default="local-demo-only")
    parser.add_argument("--database", default="p00_validation")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--node", default=shutil.which("node") or "node")
    parser.add_argument("--api-port", default="8000")
    parser.add_argument("--web-port", default="3000")
    parser.add_argument("--browser", default="")
    parser.add_argument("--playwright-core", default="")
    parser.add_argument("--evidence", default=str(ROOT / "docs" / "evidence" / "p00"))
    args = parser.parse_args()
    h = Harness(args)
    error = None
    try:
        h.environment()
        h.fresh_database()
        h.uninitialised()
        h.migrate_and_seed()
        h.probe()
        h.running_stack("initial")
        h.stale_worker()
        h.outage()
        h.restart()
        h.newer_revision()
    except Exception as exc:  # recorded, never hidden
        error = exc
        h.log(f"ERROR: {exc}")
    return h.finish(error)


if __name__ == "__main__":
    raise SystemExit(main())
