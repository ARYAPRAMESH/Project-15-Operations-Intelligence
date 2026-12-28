"""P09 · Enterprise Integration Centre (read-only).

* Adapters expose ONE operation: a bounded, keyset-paginated GET of a table. There is no write
  path; the HTTP adapter refuses any method other than GET. External write-back (P10) is not
  authorized and does not exist.
* `scripted`: a deterministic synthetic ServiceNow-shaped table (display values) built from the same
  synthetic history as the uploads, so equivalent records land on the SAME identities
  (namespace `synthetic`) and replay. Scenarios simulate late data, throttling, expired auth and
  a worker interruption. `servicenow_http`: generic GET client; live use requires separate
  approval (`P15_LIVE_INTEGRATIONS_APPROVED=1`) plus an allow-listed endpoint and env credential.
* Each page's canonical ingest (shared with P02) and its watermark checkpoint commit in one
  transaction under the job fence, so the checkpoint advances only for committed records. Every change
  to the user-visible sync job (start, retries, final state) is also made under the fence (P02-FIND-002).
* Connections ingest records for every offering of the organization, so reading and managing them needs
  an ORGANIZATION-level grant, as data intake does (P01-FIND-001/002).
* A credential reference resolves only names in the deployment allow-list `INTEGRATION_CREDENTIAL_REFS`,
  and the HTTP adapter never follows redirects, so a secret is sent only to the allow-listed endpoint.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from fastapi import APIRouter, Body
from sqlalchemy import text

from app import jobs
from app.core import ApiError, CurrentCtx, audit, iso, jsonable, not_found, parse_time, utcnow
from app.db import engine
from app.modules.intake import ingest_record, lookup_maps, map_row
from app.modules.portfolio import load_policy

router = APIRouter(prefix="/api/v1")
ALLOWED_FIELDS = ["sys_id", "number", "sys_class_name", "sys_updated_on", "opened_at", "closed_at", "state", "priority",
                  "assignment_group", "short_description", "category", "u_offering", "u_organization", "u_instance"]
REQUIRED_FIELDS = {"sys_id", "number", "sys_updated_on", "opened_at", "state", "u_offering"}
MAX_FIELDS = 20
CANON = {"version": {"mapping": {f: f for f in ("organization", "instance", "record_type", "source_id", "offering", "opened_at", "source_updated_at",
                                                "status", "resolver", "priority", "closed_at", "title", "category")}, "status_map": {}, "priority_map": {}}}
PRIORITY_DISPLAY = {"P1": "1 - Critical", "P2": "2 - High", "P3": "3 - Moderate", "P4": "4 - Low"}
TABLE_TYPES = {"incident": "incident", "sn_customerservice_case": "case"}
HTTP_TIMEOUT = 15.0  # seconds per source request
BACKOFF_SECONDS = 1.0  # base of the bounded exponential back-off for transient source failures
TRANSIENT_HTTP = (500, 502, 503, 504)


class Transient(Exception):
    """A source failure that may clear by itself (HTTP 5xx, network interruption, timeout): retried with bounded back-off."""

    def __init__(self, code, detail, retry_after=None):
        super().__init__(code)
        self.code, self.detail, self.retry_after = code, detail, retry_after


class Throttled(Transient):
    def __init__(self, retry_after=1.0):
        super().__init__("RATE_LIMITED", "The source is throttling requests.", retry_after)


class AuthExpired(Exception):
    pass


class ConnectorError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code, self.detail = code, detail


class WorkerInterrupted(Exception):
    """Simulated worker crash in the middle of a page (scripted `interrupt` scenario)."""


# ------------------------------------------------------------------ adapters (GET only)
@lru_cache(maxsize=1)
def scripted_dataset():
    from app.synthetic_data import ANCHOR, generate
    records, _ = generate()
    rows = []
    for r in records:
        rows.append({"sys_id": uuid.uuid5(uuid.NAMESPACE_URL, f"p15/{r['record_type']}/{r['source_id']}").hex, "number": r["source_id"],
                     "sys_class_name": "incident" if r["record_type"] == "incident" else "sn_customerservice_case",
                     "sys_updated_on": r["source_updated_at"], "opened_at": r["opened_at"], "closed_at": r["closed_at"], "state": r["status"],
                     "priority": PRIORITY_DISPLAY.get(r["priority"], ""), "assignment_group": r["resolver"], "short_description": r["title"],
                     "category": r.get("category", ""), "u_offering": r["offering"], "u_organization": r["organization"], "u_instance": r["instance"]})
    # A record for another organization that must never be admitted here.
    rows.append({**rows[0], "sys_id": "f" * 32, "number": "INC9902", "u_organization": "other", "sys_updated_on": rows[0]["sys_updated_on"]})
    late = []
    for r in [x for x in rows if x["state"] not in ("Closed", "Resolved") and x["sys_class_name"] == "incident"][:15]:
        upd = (ANCHOR + timedelta(hours=2 + len(late))).strftime("%Y-%m-%dT%H:%M:%SZ")
        late.append({**r, "state": "Resolved", "closed_at": upd, "sys_updated_on": upd})
    return tuple(rows), tuple(late)


class ScriptedAdapter:
    def __init__(self, conn_row, attempt):
        self.table, self.scenario, self.attempt, self.calls = conn_row["table_name"], conn_row["scenario"], attempt, 0
        base, late = scripted_dataset()
        rows = [r for r in base if r["sys_class_name"] == self.table]
        if self.scenario == "late_data":
            late_ids = {r["sys_id"] for r in late}
            rows = [r for r in rows if r["sys_id"] not in late_ids] + [r for r in late if r["sys_class_name"] == self.table]
        self.rows = sorted(rows, key=lambda r: (r["sys_updated_on"], r["sys_id"]))
        self.fields = list(conn_row["fields"])

    def describe(self):
        return {"table": self.table, "fields_available": ALLOWED_FIELDS, "estimated_rows": len(self.rows), "read_only": True}

    def fetch(self, after, limit):
        self.calls += 1
        if self.scenario == "throttle" and self.calls <= 2:
            raise Throttled(retry_after=0.05)
        if self.scenario == "expired_auth" and self.calls >= 2:
            raise AuthExpired()
        ts, tid = after
        page = [r for r in self.rows if (r["sys_updated_on"], r["sys_id"]) > (ts, tid)][:limit]
        return [{k: r.get(k, "") for k in self.fields} for r in page]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects: a redirect would carry the Authorization header to a host outside the allow-list."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class HttpTableAdapter:
    """Generic ServiceNow Table API reader. Only GET requests can be constructed."""

    def __init__(self, conn_row, attempt):
        if os.getenv("P15_LIVE_INTEGRATIONS_APPROVED") != "1":
            raise ConnectorError("LIVE_NOT_APPROVED", "Live source access requires separate approval.")
        endpoints = json.loads(os.getenv("INTEGRATION_ENDPOINTS") or "{}")
        base = endpoints.get(conn_row["endpoint_ref"] or "")
        if not base:
            raise ConnectorError("ENDPOINT_NOT_ALLOWED", "The endpoint reference is not in the deployment allowlist.")
        parsed = urllib.parse.urlparse(base)
        if not (parsed.scheme == "https" or (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost"))):
            raise ConnectorError("ENDPOINT_NOT_ALLOWED", "Only HTTPS endpoints (or loopback for tests) are allowed.")
        name = credential_name(conn_row["credential_ref"])
        if not name:
            raise ConnectorError("CREDENTIAL_NOT_ALLOWED", "The credential reference is not in the deployment credential allow-list.")
        self.secret = os.getenv(name)
        if not self.secret:
            raise ConnectorError("CREDENTIAL_UNAVAILABLE", "The credential reference does not resolve in this environment.")
        self.base, self.table, self.fields = base.rstrip("/"), conn_row["table_name"], list(conn_row["fields"])

    def _get(self, url):
        req = urllib.request.Request(url, method="GET", headers={"Authorization": f"Bearer {self.secret}", "Accept": "application/json"})
        assert req.get_method() == "GET"
        try:
            with _OPENER.open(req, timeout=HTTP_TIMEOUT) as resp:  # allow-listed endpoint; redirects refused
                body = resp.read()
        except urllib.error.HTTPError as e:
            if 300 <= e.code < 400:
                raise ConnectorError("REDIRECT_REFUSED", f"The source answered HTTP {e.code} (redirect); redirects are not followed.")
            if e.code == 429:
                raise Throttled(float(e.headers.get("Retry-After") or 1))
            if e.code in (401, 403):
                raise AuthExpired()
            if e.code in TRANSIENT_HTTP:
                raise Transient("SOURCE_UNAVAILABLE", f"The source answered HTTP {e.code}.")
            raise ConnectorError("SOURCE_ERROR", f"HTTP {e.code}")
        except OSError:  # URLError, connection reset or refused, timeout: the request may succeed if repeated
            raise Transient("SOURCE_UNREACHABLE", "The source could not be reached or did not answer in time.")
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise ConnectorError("MALFORMED_RESPONSE", "The source answered with something other than a Table API JSON object.")
        return data

    def describe(self):
        meta = self._get(f"{self.base}/{self.table}?sysparm_limit=1&sysparm_fields=sys_id")
        return {"table": self.table, "fields_available": ALLOWED_FIELDS, "estimated_rows": meta.get("total"), "read_only": True}

    def fetch(self, after, limit):
        ts, tid = after
        # (updated > ts) OR (updated = ts AND sys_id > tid). "^OR" binds before "^" (AND) in an encoded query, so the
        # second branch is a separate query joined with "^NQ"; otherwise rows equal to ts with a smaller sys_id are skipped.
        q = f"sys_updated_on>{ts}^NQsys_updated_on={ts}^sys_id>{tid}^ORDERBYsys_updated_on^ORDERBYsys_id"
        params = urllib.parse.urlencode({"sysparm_query": q, "sysparm_fields": ",".join(self.fields), "sysparm_limit": limit, "sysparm_display_value": "true"})
        result = self._get(f"{self.base}/{self.table}?{params}").get("result")
        if not isinstance(result, list) or not all(isinstance(r, dict) for r in result):
            raise ConnectorError("MALFORMED_RESPONSE", "The source response has no list of records.")
        return result


ADAPTERS = {"scripted": ScriptedAdapter, "servicenow_http": HttpTableAdapter}


def credential_name(ref):
    """The environment variable a credential reference may resolve, or None if it is not in the deployment allow-list."""
    name = (ref or "")[4:] if (ref or "").startswith("env:") else ""
    allowed = {n.strip() for n in (os.getenv("INTEGRATION_CREDENTIAL_REFS") or "").split(",") if n.strip()}
    return name if name and name in allowed else None


def to_raw(row, table):
    pr = (row.get("priority") or "")[:1]
    return {"organization": row.get("u_organization"), "instance": row.get("u_instance"), "record_type": TABLE_TYPES[table],
            "source_id": row.get("number"), "offering": row.get("u_offering"), "opened_at": row.get("opened_at"),
            "source_updated_at": row.get("sys_updated_on"), "status": row.get("state"), "resolver": row.get("assignment_group"),
            "priority": f"P{pr}" if pr.isdigit() else "", "closed_at": row.get("closed_at"), "title": row.get("short_description"),
            "category": row.get("category")}


# ------------------------------------------------------------------ sync execution
def _check_fence(conn, job_id, fence):
    cur = conn.execute(text("SELECT fence, state FROM job WHERE id = :id FOR UPDATE"), {"id": job_id}).mappings().one()
    if cur["fence"] != fence or cur["state"] != "running":
        raise jobs.StaleFence(f"job {job_id} fence {fence} is no longer current")


def _cursor_key(ts, tid):
    try:
        return parse_time(ts), tid
    except Exception:
        return None, tid


def _page_problem(rows, cursor):
    """Why a fetched page cannot be committed, or None. Every row needs a parseable sys_updated_on and a sys_id; the
    page must be strictly ordered by (sys_updated_on, sys_id) and start after the cursor, so every page progresses."""
    keys = []
    for r in rows:
        ts, tid = r.get("sys_updated_on"), r.get("sys_id")
        key = _cursor_key(ts, tid) if isinstance(ts, str) and isinstance(tid, str) and tid else (None, None)
        if key[0] is None:
            return "MALFORMED_SOURCE_RECORD", f"Record {r.get('number') or '?'} has a missing or malformed sys_updated_on or sys_id."
        keys.append(key)
    if any(a >= b for a, b in zip(keys, keys[1:])):
        return "UNORDERED_PAGE", "The source returned a page that is not ordered by (sys_updated_on, sys_id)."
    if keys[0] <= _cursor_key(*cursor):
        return "NON_PROGRESSING_SOURCE", "The source returned records at or before the current cursor; the sync stopped instead of looping."
    return None


def _finish(sync_id, state, job_id, fence, code=None, detail=None):
    with engine.begin() as c:
        _check_fence(c, job_id, fence)  # a stale worker cannot change the user-visible outcome
        c.execute(text("""UPDATE sync_job SET state = :s, error_code = :c, error_detail = :d, finished_at = now(),
                          watermark_end = (SELECT jsonb_build_object('updated_at', updated_at, 'tiebreaker', tiebreaker)
                                           FROM source_watermark w WHERE w.connection_id = sync_job.connection_id)
                          WHERE id = :id"""), {"s": state, "c": code, "d": (detail or "")[:300] or None, "id": sync_id})
        c.execute(text("""INSERT INTO audit_event(org_id, actor_kind, action, target_type, target_id, result, after_ref)
                          SELECT org_id, 'job', 'integration.sync.' || :s, 'sync_job', CAST(id AS text), CASE WHEN :s = 'succeeded' THEN 'success' ELSE 'failure' END,
                                 jsonb_build_object('error_code', CAST(:c AS text)) FROM sync_job WHERE id = :id"""),
                  {"s": state, "c": code, "id": sync_id})


def run_sync(sync_id, job_id, fence, attempt):
    with engine.begin() as c:
        s = c.execute(text("""SELECT j.*, ic.org_id AS ic_org, ic.provider, ic.table_name, ic.fields, ic.page_size, ic.overlap_minutes, ic.max_retries,
                   ic.scenario, ic.enabled, ic.endpoint_ref, ic.credential_ref, ic.source_connection_id, ic.version AS ic_version, sc.namespace, o.key AS org_key
            FROM sync_job j JOIN integration_connection ic ON ic.id = j.connection_id JOIN source_connection sc ON sc.id = ic.source_connection_id
            JOIN organization o ON o.id = ic.org_id WHERE j.id = :id"""), {"id": sync_id}).mappings().one()
        if s["state"] in ("succeeded", "failed", "blocked"):
            return {"skipped": s["state"]}
        _check_fence(c, job_id, fence)
        wm = c.execute(text("SELECT updated_at, tiebreaker FROM source_watermark WHERE connection_id = :c"), {"c": s["connection_id"]}).mappings().one_or_none()
        c.execute(text("""UPDATE sync_job SET state = 'running', started_at = coalesce(started_at, now()), attempts = :a,
                          watermark_start = coalesce(watermark_start, CAST(:w AS jsonb)) WHERE id = :id"""),
                  {"a": attempt, "w": json.dumps({"updated_at": iso(wm["updated_at"]), "tiebreaker": wm["tiebreaker"]} if wm else None), "id": sync_id})
    if s["connection_version"] is not None and s["ic_version"] != s["connection_version"]:
        _finish(sync_id, "blocked", job_id, fence, "CONFIGURATION_CHANGED",
                f"The connection changed from version {s['connection_version']} to {s['ic_version']} after this sync was requested. Request a new sync.")
        return {"state": "blocked", "code": "CONFIGURATION_CHANGED"}
    if not s["enabled"]:
        _finish(sync_id, "blocked", job_id, fence, "CONNECTION_DISABLED", "The connection is disabled.")
        return {"state": "blocked"}
    try:
        adapter = ADAPTERS[s["provider"]](s, attempt)
    except ConnectorError as e:
        _finish(sync_id, "blocked", job_id, fence, e.code, e.detail)
        return {"state": "blocked", "code": e.code}
    if wm:
        cursor = ((wm["updated_at"] - timedelta(minutes=s["overlap_minutes"])).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "")
    else:
        cursor = ("1970-01-01T00:00:00Z", "")
    with engine.connect() as c:
        page_no = c.execute(text("SELECT coalesce(max(page_no), 0) FROM sync_page WHERE sync_job_id = :id"), {"id": sync_id}).scalar_one()
        offerings, teams = lookup_maps(c, s["org_id"])
    cutoff = utcnow()
    while True:
        tries = 0
        while True:
            try:
                rows = adapter.fetch(cursor, s["page_size"])
                break
            except Transient as t:  # throttling, HTTP 5xx, network interruption, timeout: bounded retry
                tries += 1
                with engine.begin() as c:
                    _check_fence(c, job_id, fence)
                    c.execute(text("UPDATE sync_job SET retries = retries + 1 WHERE id = :id"), {"id": sync_id})
                if tries > s["max_retries"]:
                    _finish(sync_id, "failed", job_id, fence, t.code, f"{t.detail} Still failing after {s['max_retries']} retries.")
                    return {"state": "failed", "code": t.code}
                base = BACKOFF_SECONDS if t.retry_after is None else t.retry_after
                time.sleep(min(base, 2.0) * (2 ** (tries - 1)))
            except AuthExpired:
                _finish(sync_id, "blocked", job_id, fence, "AUTH_EXPIRED", "The source rejected the credential. A steward must renew it; no retry is attempted.")
                return {"state": "blocked", "code": "AUTH_EXPIRED"}
            except ConnectorError as e:
                _finish(sync_id, "failed", job_id, fence, e.code, e.detail)
                return {"state": "failed", "code": e.code}
        if not rows:
            break
        problem = _page_problem(rows, cursor)
        if problem:  # nothing from this page is committed; earlier pages and their checkpoint stay valid
            _finish(sync_id, "failed", job_id, fence, *problem)
            return {"state": "failed", "code": problem[0]}
        page_no += 1
        counts = {"seen": 0, "accepted": 0, "replayed": 0, "historical": 0, "conflicting": 0, "rejected": 0}
        with engine.begin() as c:  # page ingest + checkpoint: one transaction, under the fence
            _check_fence(c, job_id, fence)
            for i, row in enumerate(rows):
                if s["scenario"] == "interrupt" and attempt == 1 and page_no == 2 and i == len(rows) // 2:
                    raise WorkerInterrupted("simulated crash mid-page")
                counts["seen"] += 1
                mapped, reason = map_row(to_raw(row, s["table_name"]), CANON["version"], "work_item", s["org_key"], offerings, teams, cutoff, s["namespace"])
                if mapped is None:
                    counts["rejected"] += 1
                    c.execute(text("""INSERT INTO integration_discrepancy(org_id, sync_job_id, source_id, kind, reason, detail)
                                      VALUES (:o, :j, :sid, 'rejected', :r, CAST(:d AS jsonb))"""),
                              {"o": s["org_id"], "j": sync_id, "sid": row.get("number"), "r": reason, "d": json.dumps({"sys_id": row.get("sys_id")})})
                    continue
                disposition, _ = ingest_record(c, s["org_id"], s["source_connection_id"], s["namespace"], mapped["record_type"], mapped,
                                               {"sync_job": sync_id, "sys_id": row.get("sys_id")}, None)
                counts[disposition] += 1
                if disposition == "conflicting":
                    c.execute(text("""INSERT INTO integration_discrepancy(org_id, sync_job_id, source_id, kind, reason)
                                      VALUES (:o, :j, :sid, 'conflict_held', 'EQUAL_VERSION_DIFFERENT_CONTENT')"""),
                              {"o": s["org_id"], "j": sync_id, "sid": row.get("number")})
            last = rows[-1]
            to_cursor = (last["sys_updated_on"], last["sys_id"])
            c.execute(text("""INSERT INTO sync_page(sync_job_id, page_no, from_cursor, to_cursor, rows, counts, attempt)
                              VALUES (:j, :p, CAST(:f AS jsonb), CAST(:t AS jsonb), :n, CAST(:c AS jsonb), :a)"""),
                      {"j": sync_id, "p": page_no, "f": json.dumps(list(cursor)), "t": json.dumps(list(to_cursor)), "n": len(rows),
                       "c": json.dumps(counts), "a": attempt})
            c.execute(text("""INSERT INTO source_watermark(connection_id, org_id, updated_at, tiebreaker, sync_job_id)
                              VALUES (:c, :o, :u, :t, :j)
                              ON CONFLICT (connection_id) DO UPDATE SET
                                 updated_at = CASE WHEN (EXCLUDED.updated_at, EXCLUDED.tiebreaker) > (source_watermark.updated_at, source_watermark.tiebreaker)
                                                   THEN EXCLUDED.updated_at ELSE source_watermark.updated_at END,
                                 tiebreaker = CASE WHEN (EXCLUDED.updated_at, EXCLUDED.tiebreaker) > (source_watermark.updated_at, source_watermark.tiebreaker)
                                                   THEN EXCLUDED.tiebreaker ELSE source_watermark.tiebreaker END,
                                 sync_job_id = EXCLUDED.sync_job_id, version = source_watermark.version + 1, advanced_at = now()"""),
                      {"c": s["connection_id"], "o": s["org_id"], "u": parse_time(to_cursor[0]), "t": to_cursor[1], "j": sync_id})
            c.execute(text("""UPDATE sync_job SET pages = pages + 1, counts = (SELECT jsonb_object_agg(k, coalesce((counts->>k)::int, 0) + coalesce((CAST(:c AS jsonb)->>k)::int, 0))
                              FROM jsonb_object_keys(counts) k) WHERE id = :id"""), {"c": json.dumps(counts), "id": sync_id})
        cursor = to_cursor
        if len(rows) < s["page_size"]:
            break
    _finish(sync_id, "succeeded", job_id, fence)
    return {"state": "succeeded", "pages": page_no}


@jobs.handler("integration_sync")
def handle_sync(conn, job):
    sid = job["input_ref"]["sync_job_id"]
    try:
        return run_sync(sid, job["id"], job["fence"], job["attempt"])
    except jobs.StaleFence:
        raise
    except Exception as exc:
        if job["attempt"] >= job["max_attempts"]:  # retry budget exhausted: the sync record must not stay "running"
            try:
                _finish(sid, "failed", job["id"], job["fence"], "WORKER_ERROR",
                        f"Unexpected worker error ({type(exc).__name__}) on the final attempt {job['attempt']} of {job['max_attempts']}.")
            except jobs.StaleFence:
                pass
        raise


# A sync whose worker stopped on its final attempt (lease expired, attempts exhausted) is never re-claimed.
_ABANDONED = """jb.state = 'failed' OR (jb.state = 'running' AND jb.lease_until < now() AND jb.attempt >= jb.max_attempts)"""


def _settle_abandoned(c, cid):
    c.execute(text(f"""UPDATE sync_job j SET state = 'failed', error_code = 'WORKER_LOST', finished_at = now(),
                          error_detail = 'The worker stopped on its final attempt; committed pages and the checkpoint are kept.'
                       FROM job jb WHERE jb.id = j.job_id AND j.connection_id = :c AND j.state IN ('queued','running') AND ({_ABANDONED})"""),
              {"c": cid})


# ------------------------------------------------------------------ API
def _read(ctx):
    """Connections and their results span every offering: an organization-level grant is required."""
    if not (ctx.can_org("integrations.read") or ctx.can_org("integrations.manage")):
        raise ApiError(403, "FORBIDDEN", "Integrations need organization-wide integration access.", capability="integrations.read", scope="organization")


def _conn(c, ctx, cid, lock=False):
    try:
        uuid.UUID(cid)
    except ValueError:
        raise not_found("connection")
    row = c.execute(text(f"""SELECT ic.*, sc.namespace FROM integration_connection ic JOIN source_connection sc ON sc.id = ic.source_connection_id
        WHERE ic.id = :id AND ic.org_id = :o {"FOR UPDATE OF ic" if lock else ""}"""), {"id": cid, "o": ctx.org_id}).mappings().one_or_none()
    if row is None:
        raise not_found("connection")
    return row


def _public(row):
    out = jsonable(row)
    name = credential_name(row["credential_ref"])
    out["credential"] = {"ref": row["credential_ref"], "allowed": bool(name), "configured": bool(name and os.getenv(name))} if row["credential_ref"] else None
    out.pop("credential_ref", None)
    return out


def _validate_config(body, current=None):
    cfg = dict(current or {})
    for k in ("name", "provider", "endpoint_ref", "credential_ref", "table_name", "fields", "page_size", "overlap_minutes", "max_retries", "schedule", "scenario", "enabled"):
        if k in body:
            cfg[k] = body[k]
    if cfg.get("provider") not in ADAPTERS:
        raise ApiError(422, "INVALID_PROVIDER", "provider must be scripted or servicenow_http.", field="provider")
    if cfg.get("table_name") not in TABLE_TYPES:
        raise ApiError(422, "INVALID_TABLE", "Only the incident and customer service case tables are approved.", field="table_name")
    fields = cfg.get("fields") or ALLOWED_FIELDS
    if not isinstance(fields, list) or len(fields) > MAX_FIELDS or not set(fields) <= set(ALLOWED_FIELDS):
        raise ApiError(422, "FIELD_NOT_ALLOWED", "Requested fields must come from the approved projection.", field="fields",
                       not_allowed=sorted(set(fields or []) - set(ALLOWED_FIELDS)) if isinstance(fields, list) else None)
    if not REQUIRED_FIELDS <= set(fields):
        raise ApiError(422, "MISSING_REQUIRED_FIELD", "The projection must include the fields needed for canonical identity.",
                       missing=sorted(REQUIRED_FIELDS - set(fields)))
    cfg["fields"] = [f for f in ALLOWED_FIELDS if f in fields]
    cref = cfg.get("credential_ref")
    if cref and not (isinstance(cref, str) and cref.startswith("env:") and cref[4:].replace("_", "").isalnum() and cref[4:].isupper()):
        raise ApiError(422, "PLAINTEXT_SECRET_REJECTED", "Give a credential REFERENCE (env:NAME), never a secret value.", field="credential_ref")
    if cfg["provider"] == "servicenow_http" and not (cfg.get("endpoint_ref") and cref):
        raise ApiError(422, "REFERENCES_REQUIRED", "A live connection needs an approved endpoint reference and a credential reference.")
    if str(body.get("method", "GET")).upper() != "GET" or body.get("write_back") or body.get("operations"):
        raise ApiError(422, "WRITE_NOT_PERMITTED", "Integrations are read-only. External write-back (P10) is not authorized.")
    if cfg["provider"] != "scripted":
        cfg["scenario"] = "normal"
    return cfg


@router.get("/integrations/connections")
def connections(ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as c:
        rows = c.execute(text("""SELECT ic.*, sc.namespace, w.updated_at AS watermark, w.advanced_at,
                   (SELECT jsonb_build_object('id', j.id, 'state', j.state, 'error_code', j.error_code, 'finished_at', j.finished_at, 'counts', j.counts)
                    FROM sync_job j WHERE j.connection_id = ic.id ORDER BY j.created_at DESC LIMIT 1) AS last_job
            FROM integration_connection ic JOIN source_connection sc ON sc.id = ic.source_connection_id
            LEFT JOIN source_watermark w ON w.connection_id = ic.id WHERE ic.org_id = :o ORDER BY ic.name"""), {"o": ctx.org_id}).mappings().all()
        namespaces = c.execute(text("SELECT namespace, name, kind FROM source_connection WHERE org_id = :o ORDER BY namespace"), {"o": ctx.org_id}).mappings().all()
        items = [{**_public(r), "health": {k: h[k] for k in ("state", "source_lag_hours", "freshness_threshold_hours")}}
                 for r in rows for h in [_health(c, ctx.org_id, r)]]
    return {"items": items, "namespaces": [dict(n) for n in namespaces], "allowed_fields": ALLOWED_FIELDS,
            "required_fields": sorted(REQUIRED_FIELDS), "can_manage": ctx.can_org("integrations.manage"),
            "live_approved": os.getenv("P15_LIVE_INTEGRATIONS_APPROVED") == "1", "write_back": "disabled (P10 not authorized)"}


@router.post("/integrations/connections", status_code=201)
def create_connection(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("integrations.manage")
    cfg = _validate_config({"page_size": 200, "table_name": "incident", "provider": "scripted", **body})
    if len((cfg.get("name") or "").strip()) < 3:
        raise ApiError(422, "NAME_REQUIRED", "Name the connection.", field="name")
    with engine.begin() as c:
        sc = c.execute(text("SELECT id FROM source_connection WHERE org_id = :o AND namespace = :ns"),
                       {"o": ctx.org_id, "ns": body.get("namespace") or "synthetic"}).scalar_one_or_none()
        if sc is None:
            raise ApiError(422, "UNKNOWN_NAMESPACE", "Choose an existing source namespace so equivalent records share identities.", field="namespace")
        if c.execute(text("SELECT 1 FROM integration_connection WHERE org_id = :o AND name = :n"), {"o": ctx.org_id, "n": cfg["name"]}).first():
            raise ApiError(409, "NAME_TAKEN", "A connection with that name exists.")
        cid = str(uuid.uuid4())
        c.execute(text("""INSERT INTO integration_connection(id, org_id, source_connection_id, name, provider, endpoint_ref, credential_ref, table_name,
                             fields, page_size, overlap_minutes, max_retries, schedule, scenario, enabled)
                          VALUES (:id, :o, :sc, :n, :p, :e, :cr, :t, :f, :ps, :ov, :mr, :sch, :scn, :en)"""),
                  {"id": cid, "o": ctx.org_id, "sc": sc, "n": cfg["name"].strip()[:120], "p": cfg["provider"], "e": cfg.get("endpoint_ref"),
                   "cr": cfg.get("credential_ref"), "t": cfg["table_name"], "f": cfg["fields"], "ps": int(cfg["page_size"]),
                   "ov": int(cfg.get("overlap_minutes", 10)), "mr": int(cfg.get("max_retries", 3)), "sch": cfg.get("schedule", "manual"),
                   "scn": cfg.get("scenario", "normal"), "en": bool(cfg.get("enabled", True))})
        audit(c, ctx, "integration.connection.create", "integration_connection", cid, after={"provider": cfg["provider"], "table": cfg["table_name"]})
    return {"id": cid}


@router.put("/integrations/connections/{cid}/configuration")
def configure(cid: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("integrations.manage")
    with engine.begin() as c:
        cur = _conn(c, ctx, cid, lock=True)
        if body.get("expected_version") != cur["version"]:
            raise ApiError(409, "STALE_VERSION", "The configuration changed since you loaded it.", current_version=cur["version"])
        if "provider" in body and body["provider"] != cur["provider"]:
            raise ApiError(422, "PROVIDER_IMMUTABLE", "The provider of a connection cannot change. Create a new connection instead.", field="provider")
        cfg = _validate_config(body, dict(cur))
        moved = [k for k in ("table_name", "endpoint_ref") if cfg.get(k) != cur[k]]
        if moved and c.execute(text("SELECT 1 FROM source_watermark WHERE connection_id = :c"), {"c": cid}).first():
            raise ApiError(409, "CHECKPOINT_BOUND", "This connection has a checkpoint for its current table and source. "
                           "Create a new connection for another table or source.", fields=moved)
        c.execute(text("""UPDATE integration_connection SET endpoint_ref = :e, credential_ref = :cr, table_name = :t, fields = :f, page_size = :ps,
                             overlap_minutes = :ov, max_retries = :mr, schedule = :sch, scenario = :scn, enabled = :en, version = version + 1, updated_at = now()
                          WHERE id = :id"""),
                  {"e": cfg.get("endpoint_ref"), "cr": cfg.get("credential_ref"), "t": cfg["table_name"], "f": cfg["fields"], "ps": int(cfg["page_size"]),
                   "ov": int(cfg["overlap_minutes"]), "mr": int(cfg["max_retries"]), "sch": cfg["schedule"], "scn": cfg["scenario"], "en": bool(cfg["enabled"]), "id": cid})
        audit(c, ctx, "integration.connection.configure", "integration_connection", cid, before={"version": cur["version"]},
              after={"version": cur["version"] + 1, "fields": cfg["fields"], "page_size": cfg["page_size"], "enabled": cfg["enabled"]})
    return {"id": cid, "version": cur["version"] + 1}


@router.post("/integrations/connections/{cid}/test")
def test_connection(cid: str, ctx=CurrentCtx):
    ctx.require_org("integrations.manage")
    with engine.connect() as c:
        row = _conn(c, ctx, cid)
    try:
        meta = ADAPTERS[row["provider"]](row, 0).describe()
        result = {"ok": True, "metadata": meta}
    except ConnectorError as e:
        result = {"ok": False, "code": e.code, "detail": e.detail}
    except AuthExpired:
        result = {"ok": False, "code": "AUTH_EXPIRED", "detail": "The source rejected the credential."}
    except Transient as e:
        result = {"ok": False, "code": e.code, "detail": e.detail}
    with engine.begin() as c:
        audit(c, ctx, "integration.connection.test", "integration_connection", cid, result="success" if result["ok"] else "failure",
              after={"code": result.get("code")})
    return result


def start_sync(c, ctx, cid, trigger="manual"):
    row = _conn(c, ctx, cid, lock=True)
    _settle_abandoned(c, cid)
    if c.execute(text("SELECT 1 FROM sync_job WHERE connection_id = :c AND state IN ('queued','running')"), {"c": cid}).first():
        raise ApiError(409, "SYNC_IN_PROGRESS", "A sync for this connection is already queued or running.")
    sid = str(uuid.uuid4())
    c.execute(text("""INSERT INTO sync_job(id, org_id, connection_id, trigger, requested_by, connection_version) VALUES (:id, :o, :c, :t, :by, :v)"""),
              {"id": sid, "o": ctx.org_id, "c": cid, "t": trigger, "by": ctx.principal_id, "v": row["version"]})
    job = jobs.enqueue(c, ctx.org_id, "integration_sync", {"sync_job_id": sid}, ctx.principal_id, max_attempts=2)
    c.execute(text("UPDATE sync_job SET job_id = :j WHERE id = :id"), {"j": job, "id": sid})
    audit(c, ctx, "integration.sync.request", "integration_connection", cid, after={"sync_job_id": sid})
    return sid


@router.post("/integrations/connections/{cid}/sync", status_code=202)
def sync(cid: str, ctx=CurrentCtx):
    ctx.require_org("integrations.manage")
    with engine.begin() as c:
        return {"sync_job_id": start_sync(c, ctx, cid)}


@router.get("/integrations/sync-jobs/{sid}")
def sync_job(sid: str, ctx=CurrentCtx):
    _read(ctx)
    try:
        uuid.UUID(sid)
    except ValueError:
        raise not_found("sync job")
    with engine.connect() as c:
        j = c.execute(text("""SELECT j.*, ic.name AS connection, ic.page_size, p.display_name AS requested_by_name, jb.attempt, jb.state AS job_state
            FROM sync_job j JOIN integration_connection ic ON ic.id = j.connection_id LEFT JOIN principal p ON p.id = j.requested_by
            LEFT JOIN job jb ON jb.id = j.job_id WHERE j.id = :id AND j.org_id = :o"""), {"id": sid, "o": ctx.org_id}).mappings().one_or_none()
        if j is None:
            raise not_found("sync job")
        pages = c.execute(text("SELECT page_no, from_cursor, to_cursor, rows, counts, attempt, committed_at FROM sync_page WHERE sync_job_id = :id ORDER BY page_no"),
                          {"id": sid}).mappings().all()
        disc = c.execute(text("SELECT source_id, kind, reason, created_at FROM integration_discrepancy WHERE sync_job_id = :id ORDER BY id LIMIT 200"),
                         {"id": sid}).mappings().all()
    out = jsonable(j)
    out["reconciles"] = j["counts"]["seen"] == sum(v for k, v in j["counts"].items() if k != "seen")
    return {"job": out, "pages": [jsonable(p) for p in pages], "discrepancies": [jsonable(d) for d in disc]}


@router.get("/integrations/connections/{cid}/reconciliation")
def reconciliation(cid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as c:
        row = _conn(c, ctx, cid)
        jobs_ = c.execute(text("""SELECT id, state, trigger, counts, pages, retries, error_code, created_at, finished_at, watermark_start, watermark_end
            FROM sync_job WHERE connection_id = :c ORDER BY created_at DESC LIMIT 25"""), {"c": cid}).mappings().all()
        by_reason = c.execute(text("""SELECT d.kind, d.reason, count(*) AS n FROM integration_discrepancy d JOIN sync_job j ON j.id = d.sync_job_id
            WHERE j.connection_id = :c GROUP BY d.kind, d.reason ORDER BY n DESC"""), {"c": cid}).mappings().all()
        records = c.execute(text("SELECT count(*) FROM source_record WHERE org_id = :o AND namespace = :ns AND record_type = :rt"),
                            {"o": ctx.org_id, "ns": row["namespace"], "rt": TABLE_TYPES[row["table_name"]]}).scalar_one()
    items = []
    for j in jobs_:
        x = jsonable(j)
        x["reconciles"] = j["counts"]["seen"] == sum(v for k, v in j["counts"].items() if k != "seen")
        items.append(x)
    return {"connection": _public(row), "jobs": items, "discrepancies": [dict(d) for d in by_reason], "canonical_records": records,
            "namespace": row["namespace"]}


@router.get("/integrations/connections/{cid}/health")
def health(cid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as c:
        return _health(c, ctx.org_id, _conn(c, ctx, cid))


def _health(c, org_id, row):
    """One definition of connection health, used by the health view and the connection list."""
    cid = row["id"]
    wm = c.execute(text("SELECT updated_at, advanced_at FROM source_watermark WHERE connection_id = :c"), {"c": cid}).mappings().one_or_none()
    last = c.execute(text(f"""SELECT CASE WHEN j.state IN ('queued','running') AND ({_ABANDONED}) THEN 'failed' ELSE j.state END AS state,
               CASE WHEN j.state IN ('queued','running') AND ({_ABANDONED}) THEN 'WORKER_LOST' ELSE j.error_code END AS error_code, j.finished_at, j.retries
        FROM sync_job j LEFT JOIN job jb ON jb.id = j.job_id WHERE j.connection_id = :c ORDER BY j.created_at DESC LIMIT 1"""),
                     {"c": cid}).mappings().one_or_none()
    ok = c.execute(text("SELECT max(finished_at) FROM sync_job WHERE connection_id = :c AND state = 'succeeded'"), {"c": cid}).scalar_one()
    fh = float(load_policy(c, org_id)["rules"].get("freshness_hours", 48))
    lag = round((utcnow() - wm["updated_at"]).total_seconds() / 3600, 1) if wm else None
    if not row["enabled"]:
        state = "disabled"
    elif last is None:
        state = "never_synced"
    elif last["state"] in ("blocked", "failed"):
        state = last["state"]
    elif lag is not None and lag > fh:
        state = "stale"
    elif last["state"] in ("queued", "running"):
        state = "syncing"
    else:
        state = "healthy"
    return {"state": state, "source_lag_hours": lag, "freshness_threshold_hours": fh, "watermark": iso(wm["updated_at"]) if wm else None,
            "last_success": iso(ok), "last_job": jsonable(last) if last else None}
