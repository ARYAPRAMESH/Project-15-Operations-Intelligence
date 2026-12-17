"""P11-P01 · observed performance baseline (no targets are asserted; none have been approved).

Runs against a live local stack on synthetic data:
  1. read workload: role-appropriate GET paths, N concurrent clients, R rounds each;
  2. staged concurrent write workload: an investigation request, an operating review preparation and
     a connector sync issued together while reads continue.
Records p50/p95/max latency, error counts, dataset size and API/worker process memory where available.
Usage: python tools/qualify_performance.py [--api http://127.0.0.1:8000] [--clients 8] [--rounds 15] [--out file.json]
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

READS = {
    "manager@demo": ["/api/v1/portfolio/summary", "/api/v1/portfolio/signals", "/api/v1/decisions/inbox", "/api/v1/interventions",
                     "/api/v1/improvements", "/api/v1/workforce/coverage", "/api/v1/leadership/reviews", "/api/v1/incidents?limit=50"],
    "leader@demo": ["/api/v1/portfolio/summary", "/api/v1/leadership/reviews", "/api/v1/leadership/scenarios"],
    "steward@demo": ["/api/v1/intake/batches", "/api/v1/integrations/connections", "/api/v1/intake/reconciliation"],
    "auditor@demo": ["/api/v1/audit/events?limit=50", "/api/v1/findings"],
}


def call(api, method, path, token=None, body=None):
    req = urllib.request.Request(api + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        data, status = e.read(), e.code
    return status, (time.perf_counter() - t0) * 1000, data


def login(api, subject, org="demo"):
    s, _, d = call(api, "POST", "/api/v1/auth/synthetic-login", body={"subject": subject, "org": org})
    assert s == 200, d
    return json.loads(d)["token"]


def pct(values, p):
    v = sorted(values)
    return round(v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))], 1) if v else None


def summarize(samples):
    out = {}
    for path in sorted({s[0] for s in samples}):
        lat = [s[2] for s in samples if s[0] == path]
        out[path] = {"n": len(lat), "errors": sum(1 for s in samples if s[0] == path and s[1] >= 500 or (s[0] == path and s[1] in (0,))),
                     "non_2xx": sum(1 for s in samples if s[0] == path and not 200 <= s[1] < 300),
                     "p50_ms": pct(lat, 50), "p95_ms": pct(lat, 95), "max_ms": round(max(lat), 1)}
    all_lat = [s[2] for s in samples]
    out["_all"] = {"n": len(all_lat), "non_2xx": sum(1 for s in samples if not 200 <= s[1] < 300), "p50_ms": pct(all_lat, 50),
                   "p95_ms": pct(all_lat, 95), "max_ms": round(max(all_lat), 1), "mean_ms": round(statistics.mean(all_lat), 1)}
    return out


def process_memory():
    """Working set of python/node processes (Windows tasklist; best effort)."""
    try:
        txt = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return None
    procs = {}
    for line in txt.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 5 and parts[0].lower() in ("python.exe", "node.exe", "postgres.exe"):
            kb = int("".join(ch for ch in parts[4] if ch.isdigit()) or 0)
            procs.setdefault(parts[0].lower(), []).append(kb)
    return {k: {"processes": len(v), "working_set_mb_total": round(sum(v) / 1024, 1)} for k, v in procs.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--clients", type=int, default=8)
    ap.add_argument("--rounds", type=int, default=15)
    ap.add_argument("--out", default="performance-baseline.json")
    a = ap.parse_args()
    tokens = {s: login(a.api, s) for s in READS}
    _, _, ready = call(a.api, "GET", "/health/ready")
    plan = [(s, p) for s in READS for p in READS[s]]

    def client(i):
        out = []
        for r in range(a.rounds):
            s, p = plan[(i + r) % len(plan)]
            status, ms, _ = call(a.api, "GET", p, tokens[s])
            out.append((p.split("?")[0], status, ms))
        return out

    call(a.api, "GET", "/api/v1/portfolio/summary", tokens["manager@demo"])  # warm-up
    t0 = time.perf_counter()
    with ThreadPoolExecutor(a.clients) as ex:
        reads = [x for chunk in ex.map(client, range(a.clients)) for x in chunk]
    read_secs = time.perf_counter() - t0

    # Staged concurrent writes while reads continue.
    conns = json.loads(call(a.api, "GET", "/api/v1/integrations/connections", tokens["steward@demo"])[2])["items"]
    inc = next(c["id"] for c in conns if c["table_name"] == "incident" and c["enabled"])
    offering = json.loads(call(a.api, "GET", "/api/v1/portfolio/summary", tokens["manager@demo"])[2])
    writes = [("POST", "/api/v1/integrations/connections/{}/sync".format(inc), "steward@demo", None),
              ("POST", "/api/v1/leadership/reviews", "manager@demo", {"cadence": "daily", "title": "P11 load-test review"}),
              ("POST", "/api/v1/investigations", "manager@demo", {"offering": "collaboration", "question": "P11 qualification: why did reassignment rise?"})]
    with ThreadPoolExecutor(a.clients + len(writes)) as ex:
        wf = [ex.submit(call, a.api, m, p, tokens[s], b) for m, p, s, b in writes]
        rf = [ex.submit(client, i) for i in range(a.clients)]
        mixed = [x for f in rf for x in f.result()]
        wres = [{"path": w[1].split("/")[3] + "/" + w[1].split("/")[-1], "status": f.result()[0], "ms": round(f.result()[1], 1)} for w, f in zip(writes, wf)]
    # wait for the background jobs to finish (sync and investigation)
    job_wait = None
    t1 = time.perf_counter()
    for _ in range(120):
        c = json.loads(call(a.api, "GET", "/api/v1/integrations/connections", tokens["steward@demo"])[2])["items"]
        lj = next(x for x in c if x["id"] == inc)["last_job"]
        if lj and lj["state"] not in ("queued", "running"):
            job_wait = {"sync_state": lj["state"], "rows": lj["counts"]["seen"], "seconds_to_complete": round(time.perf_counter() - t1, 1)}
            break
        time.sleep(1)
    sizes = {}
    for s, path, key in (("manager@demo", "/api/v1/incidents?limit=1", "total"), ("manager@demo", "/api/v1/cases?limit=1", "total")):
        d = json.loads(call(a.api, "GET", path, tokens[s])[2])
        sizes[path.split("?")[0]] = d.get(key) or d.get("count") or len(d.get("items", []))
    result = {"captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "environment": "local single-host, synthetic data, Windows; API + worker + Next.js + PostgreSQL 17 on one machine",
              "ready": json.loads(ready) if ready else None, "targets": "none approved; values are observations only",
              "read_workload": {"clients": a.clients, "rounds_per_client": a.rounds, "seconds": round(read_secs, 2),
                                "throughput_rps": round(len(reads) / read_secs, 1), "latency": summarize(reads)},
              "mixed_workload": {"writes": wres, "reads_latency": summarize(mixed)["_all"], "background": job_wait},
              "dataset": {**sizes, "offerings": len(offering.get("offerings", offering.get("rows", [])))},
              "process_memory": process_memory(), "python": sys.version.split()[0], "cpu_count": os.cpu_count()}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps({"read_p50": result["read_workload"]["latency"]["_all"]["p50_ms"], "read_p95": result["read_workload"]["latency"]["_all"]["p95_ms"],
                      "non_2xx": result["read_workload"]["latency"]["_all"]["non_2xx"], "mixed_p95": result["mixed_workload"]["reads_latency"]["p95_ms"],
                      "writes": wres, "background": job_wait}))


if __name__ == "__main__":
    main()
