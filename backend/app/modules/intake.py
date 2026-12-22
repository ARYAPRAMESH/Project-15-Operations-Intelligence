"""P02 · Reusable CSV/XLSX intake, canonical ingest pipeline, reconciliation and explorers.

The canonical ingest functions (ingest_record / ingest_event) are shared by uploads
(P02) and the read-only connector (P09) so equivalent histories produce identical
identities and metrics (ADR-04).
"""
import csv
import hashlib
import io
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Body, File, Form, Header, UploadFile
from sqlalchemy import text

from app import jobs
from app.core import (ApiError, CurrentCtx, audit, clamp_limit, decode_cursor, encode_cursor, iso, jsonable,
                      not_found, parse_time, principal_holds_org_capability, utcnow)
from app.db import engine

router = APIRouter(prefix="/api/v1")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20000
MAX_COLUMNS = 64
MAX_XLSX_EXPANDED_BYTES = 50 * 1024 * 1024  # total uncompressed size of all workbook parts
MAX_XLSX_RATIO = 200  # per-member compression ratio (valid workbooks measured at about 16)
MAX_XLSX_MEMBERS = 500

RECORD_FIELDS = {
    "source_id": True, "offering": True, "opened_at": True, "source_updated_at": True, "status": True,
    "priority": False, "resolver": False, "closed_at": False, "title": False, "category": False, "organization": False,
    "record_type": False, "instance": False,
}
EVENT_FIELDS = {
    "source_id": True, "record_type": True, "event_id": True, "event_at": True, "event_type": True,
    "from_value": False, "to_value": False, "organization": False, "instance": False,
}
DEFAULT_STATUS_MAP = {
    "new": "open", "open": "open", "assigned": "open", "in progress": "in_progress", "work in progress": "in_progress",
    "on hold": "on_hold", "pending": "on_hold", "awaiting customer": "on_hold", "awaiting info": "on_hold",
    "resolved": "resolved", "closed": "closed", "cancelled": "cancelled", "canceled": "cancelled",
}
STATE_CLASS = {"open": "open", "in_progress": "open", "on_hold": "open", "resolved": "closed", "closed": "closed",
               "cancelled": "closed"}
DEFAULT_PRIORITY_MAP = {"1": "P1", "p1": "P1", "critical": "P1", "1 - critical": "P1", "2": "P2", "p2": "P2",
                        "high": "P2", "2 - high": "P2", "3": "P3", "p3": "P3", "moderate": "P3", "medium": "P3",
                        "3 - moderate": "P3", "4": "P4", "p4": "P4", "low": "P4", "4 - low": "P4", "5": "P4"}


# ------------------------------------------------------------------ parsing & mapping
def _cell(v):
    return "" if v is None else (v.isoformat() if isinstance(v, datetime) else str(v))


def _check_xlsx_container(data: bytes):
    """Bound decompression before any XML is parsed (P02-FIND-001): the 5 MB upload limit applies to the compressed
    file, so the declared expanded size and compression ratio of every member are checked first."""
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            names = {i.filename for i in infos}
    except (zipfile.BadZipFile, ValueError, OSError):
        raise ApiError(422, "MALFORMED_SPREADSHEET", "The spreadsheet could not be read as XLSX.")
    if "xl/workbook.xml" not in names or len(infos) > MAX_XLSX_MEMBERS:
        raise ApiError(422, "MALFORMED_SPREADSHEET", "The spreadsheet could not be read as XLSX.")
    expanded = sum(i.file_size for i in infos)
    ratio = max((i.file_size / max(i.compress_size, 1) for i in infos), default=0)
    if expanded > MAX_XLSX_EXPANDED_BYTES or ratio > MAX_XLSX_RATIO:
        raise ApiError(413, "SPREADSHEET_TOO_LARGE",
                       f"The spreadsheet expands beyond the {MAX_XLSX_EXPANDED_BYTES // (1024 * 1024)} MB processing limit.")


def _too_many_rows():
    return ApiError(413, "TOO_MANY_ROWS", f"Uploads are limited to {MAX_ROWS} rows.")


def parse_upload(data: bytes, filename: str):
    """Parse a CSV or XLSX upload into (header, rows). Limits are enforced while reading (P02-FIND-001): parsing
    stops at the first row beyond MAX_ROWS (or 2 * MAX_ROWS rows read including blank rows), only the first
    MAX_COLUMNS columns are read or kept, and any
    malformed content gives a controlled 422. Nothing is written to the database here."""
    name = (filename or "").lower()
    if name.endswith(".xlsx"):
        _check_xlsx_container(data)
        from openpyxl import load_workbook  # data_only: cached values only, formulas never evaluated
        wb = None
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            rows_iter = wb.worksheets[0].iter_rows(values_only=True, max_col=MAX_COLUMNS)
            first = next(rows_iter, None)
            if first is None:
                raise ApiError(422, "EMPTY_FILE", "The file has no header row.")
            header = [str(h).strip() if h is not None else "" for h in first]
            out, scanned = [], 0
            for r in rows_iter:
                scanned += 1
                if scanned > 2 * MAX_ROWS:
                    raise _too_many_rows()
                if r is None or all(v is None or str(v).strip() == "" for v in r):
                    continue
                if len(out) >= MAX_ROWS:
                    raise _too_many_rows()
                out.append({header[i]: _cell(v) for i, v in enumerate(r) if i < len(header) and header[i]})
            return header, out
        except ApiError:
            raise
        except Exception:  # corrupt XML, broken archive member, unexpected structure
            raise ApiError(422, "MALFORMED_SPREADSHEET", "The spreadsheet could not be read as XLSX.")
        finally:
            if wb is not None:
                wb.close()
    if name.endswith(".csv") or name.endswith(".txt"):
        try:
            content = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ApiError(422, "ENCODING", "CSV files must be UTF-8 encoded.")
        try:
            reader = csv.DictReader(io.StringIO(content))
            if not reader.fieldnames:
                raise ApiError(422, "EMPTY_FILE", "The file has no header row.")
            names = reader.fieldnames[:MAX_COLUMNS]
            header = [h.strip() for h in names]
            out = []
            for row in reader:
                if len(out) >= MAX_ROWS:
                    raise _too_many_rows()
                out.append({h.strip(): (row.get(h) or "") for h in names})
            return header, out
        except csv.Error:
            raise ApiError(422, "MALFORMED_CSV", "The CSV file could not be parsed.")
    raise ApiError(422, "UNSUPPORTED_FILE", "Upload a .csv or .xlsx file.")


def _time(value):
    if value in (None, ""):
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00").replace(" ", "T", 1))
    except ValueError:
        return "INVALID"
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def map_row(raw, version, record_type, ctx_org_key, offerings, teams, cutoff, namespace="synthetic"):
    """Return (mapped payload, None) or (None, reason)."""
    mapping = version["mapping"]
    fields = EVENT_FIELDS if record_type == "event" else RECORD_FIELDS
    values = {}
    for target, required in fields.items():
        column = mapping.get(target)
        value = (raw.get(column) if column else None)
        value = value.strip() if isinstance(value, str) else value
        if required and not value:
            return None, f"MISSING_{target.upper()}"
        if isinstance(value, str) and value.startswith("="):
            return None, "FORMULA_LIKE_VALUE"
        if isinstance(value, str) and len(value) > 500:
            return None, f"TOO_LONG_{target.upper()}"
        values[target] = value or None
    if values.get("organization") and values["organization"].lower() != ctx_org_key:
        return None, "FOREIGN_ORGANIZATION"
    if values.get("instance") and values["instance"].lower() != namespace.lower():
        return None, "FOREIGN_INSTANCE"
    if record_type == "event":
        at = _time(values["event_at"])
        if at in (None, "INVALID"):
            return None, "INVALID_EVENT_AT"
        if at > cutoff:
            return None, "AFTER_CUTOFF"
        etype = values["event_type"].lower()
        if etype not in ("assignment", "status", "priority", "comment"):
            return None, "UNKNOWN_EVENT_TYPE"
        rtype = values["record_type"].lower()
        if rtype not in ("incident", "case"):
            return None, "UNKNOWN_RECORD_TYPE"
        return {"source_id": values["source_id"], "record_type": rtype, "event_key": values["event_id"],
                "event_at": iso(at), "event_type": etype, "from_value": values.get("from_value"),
                "to_value": values.get("to_value")}, None
    rtype = (values.get("record_type") or ("" if record_type == "work_item" else record_type)).lower()
    if rtype not in ("incident", "case"):
        return None, "UNKNOWN_RECORD_TYPE"
    if record_type in ("incident", "case") and rtype != record_type:
        return None, "WRONG_RECORD_TYPE"
    opened, updated, closed = _time(values["opened_at"]), _time(values["source_updated_at"]), _time(values.get("closed_at"))
    if opened == "INVALID":
        return None, "INVALID_OPENED_AT"
    if updated == "INVALID":
        return None, "INVALID_SOURCE_UPDATED_AT"
    if closed == "INVALID":
        return None, "INVALID_CLOSED_AT"
    if updated > cutoff:
        return None, "AFTER_CUTOFF"
    if updated < opened:
        return None, "UPDATED_BEFORE_OPENED"
    offering = offerings.get(values["offering"].lower())
    if offering is None:
        return None, "UNKNOWN_OFFERING"
    status_map = {**DEFAULT_STATUS_MAP, **{k.lower(): v for k, v in version["status_map"].items()}}
    status = status_map.get(values["status"].lower())
    if status is None:
        return None, "UNMAPPED_STATUS"
    priority_map = {**DEFAULT_PRIORITY_MAP, **{k.lower(): v for k, v in version["priority_map"].items()}}
    priority = priority_map.get((values.get("priority") or "").lower()) if values.get("priority") else None
    state_class = STATE_CLASS[status]
    closed_inferred = False
    if state_class == "closed" and closed is None:
        closed, closed_inferred = updated, True
    if state_class == "open":
        closed = None
    resolver_raw = values.get("resolver")
    return {"source_id": values["source_id"], "record_type": rtype, "offering_key": offering["key"], "opened_at": iso(opened),
            "source_updated_at": iso(updated), "status": status, "status_raw": values["status"],
            "state_class": state_class, "priority": priority, "priority_raw": values.get("priority"),
            "closed_at": iso(closed), "closed_at_inferred": closed_inferred, "resolver_raw": resolver_raw,
            "resolver_team_key": teams.get((resolver_raw or "").lower()), "title": values.get("title"),
            "category": values.get("category")}, None


def payload_hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


# ------------------------------------------------------------------ canonical ingest (shared with P09)
def ingest_record(conn, org_id, connection_id, namespace, record_type, payload, raw, batch_id):
    """Apply one observation. Returns accepted | replayed | historical | conflicting."""
    h = payload_hash(payload)
    version = parse_time(payload["source_updated_at"])
    current = conn.execute(text("""
        SELECT r.id, r.provider_version, o.payload_hash FROM source_record r
        LEFT JOIN record_observation o ON o.id = r.current_observation_id
        WHERE r.org_id = :o AND r.namespace = :ns AND r.record_type = :rt AND r.source_id = :sid FOR UPDATE OF r
    """), {"o": org_id, "ns": namespace, "rt": record_type, "sid": payload["source_id"]}).mappings().one_or_none()
    ids = conn.execute(text("""SELECT (SELECT id FROM offering WHERE org_id = :o AND key = :ok) AS offering_id,
                               (SELECT id FROM team WHERE org_id = :o AND key = :tk) AS team_id"""),
                       {"o": org_id, "ok": payload["offering_key"], "tk": payload.get("resolver_team_key")}).mappings().one()
    obs_id = str(uuid.uuid4())

    def add_observation(disposition, record_id):
        inserted = conn.execute(text("""
            INSERT INTO record_observation(id, org_id, record_id, batch_id, provider_version, payload, raw,
                                           payload_hash, disposition)
            VALUES (:id, :o, :r, :b, :v, CAST(:p AS jsonb), CAST(:raw AS jsonb), :h, :d)
            ON CONFLICT (record_id, provider_version, payload_hash) DO NOTHING RETURNING id
        """), {"id": obs_id, "o": org_id, "r": record_id, "b": batch_id, "v": version, "p": json.dumps(payload),
               "raw": json.dumps(raw), "h": h, "d": disposition}).scalar_one_or_none()
        return inserted is not None

    projection = {"offering_id": ids["offering_id"], "pv": version, "status": payload["status"],
                  "status_raw": payload.get("status_raw"), "sc": payload["state_class"], "pr": payload.get("priority"),
                  "opened": parse_time(payload["opened_at"]), "closed": parse_time(payload.get("closed_at")),
                  "team": ids["team_id"], "rr": payload.get("resolver_raw"), "title": payload.get("title"),
                  "cat": payload.get("category"), "obs": obs_id}
    if current is None:
        rid = str(uuid.uuid4())
        conn.execute(text("""
            INSERT INTO source_record(id, org_id, connection_id, namespace, record_type, source_id, offering_id,
                provider_version, status, status_raw, state_class, priority, opened_at, closed_at, resolver_team_id,
                resolver_raw, title, category)
            VALUES (:id, :o, :c, :ns, :rt, :sid, :offering_id, :pv, :status, :status_raw, :sc, :pr, :opened, :closed,
                    :team, :rr, :title, :cat)
        """), {"id": rid, "o": org_id, "c": connection_id, "ns": namespace, "rt": record_type,
               "sid": payload["source_id"], **{k: v for k, v in projection.items() if k != "obs"}})
        add_observation("accepted", rid)
        conn.execute(text("UPDATE source_record SET current_observation_id = :obs WHERE id = :id"),
                     {"obs": obs_id, "id": rid})
        return "accepted", rid
    rid = current["id"]
    if version > current["provider_version"]:
        add_observation("accepted", rid)
        conn.execute(text("""
            UPDATE source_record SET offering_id = :offering_id, provider_version = :pv, status = :status,
                status_raw = :status_raw, state_class = :sc, priority = :pr, opened_at = :opened, closed_at = :closed,
                resolver_team_id = :team, resolver_raw = :rr, title = :title, category = :cat,
                current_observation_id = :obs, updated_at = now() WHERE id = :id
        """), {**projection, "id": rid})
        return "accepted", rid
    if version == current["provider_version"]:
        if h == current["payload_hash"]:
            return "replayed", rid
        # Equal provider version, different content: hold for steward review, keep accepted projection.
        return ("conflicting" if add_observation("conflict_held", rid) else "replayed"), rid
    return ("historical" if add_observation("historical", rid) else "replayed"), rid


def ingest_event(conn, org_id, connection_id, namespace, payload, batch_id):
    inserted = conn.execute(text("""
        INSERT INTO record_event(id, org_id, connection_id, namespace, record_type, source_id, event_key, event_at,
                                 event_type, from_value, to_value, batch_id)
        VALUES (gen_random_uuid(), :o, :c, :ns, :rt, :sid, :k, :at, :et, :f, :t, :b)
        ON CONFLICT (org_id, namespace, record_type, source_id, event_key) DO NOTHING RETURNING id
    """), {"o": org_id, "c": connection_id, "ns": namespace, "rt": payload["record_type"], "sid": payload["source_id"],
           "k": payload["event_key"], "at": parse_time(payload["event_at"]), "et": payload["event_type"],
           "f": payload.get("from_value"), "t": payload.get("to_value"), "b": batch_id}).scalar_one_or_none()
    return "accepted" if inserted else "replayed"


# ------------------------------------------------------------------ profiles
def _profile(conn, ctx, profile_id):
    try:
        uuid.UUID(str(profile_id))
    except ValueError:
        raise not_found("import profile")
    row = conn.execute(text("""
        SELECT p.id, p.name, p.record_type, p.current_version, p.connection_id, c.namespace, c.name AS connection_name,
               v.id AS version_id, v.mapping, v.status_map, v.priority_map, v.created_at AS version_created_at
        FROM import_profile p JOIN source_connection c ON c.id = p.connection_id
        JOIN import_profile_version v ON v.profile_id = p.id AND v.version = p.current_version
        WHERE p.id = :id AND p.org_id = :o
    """), {"id": str(profile_id), "o": ctx.org_id}).mappings().one_or_none()
    if row is None:
        raise not_found("import profile")
    return row


def _validate_mapping(record_type, mapping):
    fields = EVENT_FIELDS if record_type == "event" else RECORD_FIELDS
    if not isinstance(mapping, dict):
        raise ApiError(422, "INVALID_MAPPING", "mapping must be an object of target field → source column.")
    missing = [f for f, req in fields.items() if req and not mapping.get(f)]
    unknown = [f for f in mapping if f not in fields]
    if missing or unknown:
        raise ApiError(422, "INVALID_MAPPING", "Mapping is incomplete or names unknown fields.",
                       missing=missing, unknown=unknown)


@router.get("/intake/profiles")
def profiles(ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT p.id, p.name, p.record_type, p.current_version, c.namespace, v.mapping, v.status_map,
                   v.created_at AS version_created_at,
                   (SELECT count(*) FROM import_batch b JOIN import_profile_version pv ON pv.id = b.profile_version_id
                    WHERE pv.profile_id = p.id) AS batches
            FROM import_profile p JOIN source_connection c ON c.id = p.connection_id
            JOIN import_profile_version v ON v.profile_id = p.id AND v.version = p.current_version
            WHERE p.org_id = :o ORDER BY p.name
        """), {"o": ctx.org_id}).mappings().all()
    return {"items": [jsonable(r) for r in rows],
            "fields": {"record": RECORD_FIELDS, "event": EVENT_FIELDS}}


@router.get("/intake/profiles/{profile_id}")
def profile_detail(profile_id: str, ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    with engine.connect() as conn:
        p = _profile(conn, ctx, profile_id)
        versions = conn.execute(text("""SELECT v.version, v.mapping, v.status_map, v.created_at, pr.display_name AS created_by
            FROM import_profile_version v LEFT JOIN principal pr ON pr.id = v.created_by
            WHERE v.profile_id = :p ORDER BY v.version DESC"""), {"p": p["id"]}).mappings().all()
    return {"profile": jsonable(p), "versions": [jsonable(v) for v in versions],
            "fields": EVENT_FIELDS if p["record_type"] == "event" else RECORD_FIELDS}


@router.post("/intake/profiles", status_code=201)
def create_profile(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    name, rtype, mapping = (body.get("name") or "").strip(), body.get("record_type"), body.get("mapping")
    if not name or rtype not in ("incident", "case", "work_item", "event"):
        raise ApiError(422, "INVALID_PROFILE", "name and record_type (incident, case, work_item, event) are required.")
    _validate_mapping(rtype, mapping)
    with engine.begin() as conn:
        conn_id = conn.execute(text("SELECT id FROM source_connection WHERE org_id=:o AND namespace=:ns"),
                               {"o": ctx.org_id, "ns": body.get("namespace") or "synthetic"}).scalar_one_or_none()
        if conn_id is None:
            raise ApiError(422, "UNKNOWN_NAMESPACE", "Unknown source namespace.")
        pid = str(uuid.uuid4())
        if conn.execute(text("SELECT 1 FROM import_profile WHERE org_id=:o AND name=:n"),
                        {"o": ctx.org_id, "n": name}).scalar_one_or_none():
            raise ApiError(409, "DUPLICATE_NAME", "A profile with this name already exists.")
        conn.execute(text("INSERT INTO import_profile(id, org_id, connection_id, name, record_type) VALUES (:id,:o,:c,:n,:rt)"),
                     {"id": pid, "o": ctx.org_id, "c": conn_id, "n": name, "rt": rtype})
        conn.execute(text("""INSERT INTO import_profile_version(id, org_id, profile_id, version, mapping, status_map,
                             priority_map, created_by) VALUES (gen_random_uuid(), :o, :p, 1, CAST(:m AS jsonb),
                             CAST(:s AS jsonb), CAST(:pm AS jsonb), :by)"""),
                     {"o": ctx.org_id, "p": pid, "m": json.dumps(mapping), "s": json.dumps(body.get("status_map") or {}),
                      "pm": json.dumps(body.get("priority_map") or {}), "by": ctx.principal_id})
        audit(conn, ctx, "intake.profile.create", "import_profile", pid, after={"name": name, "record_type": rtype})
    return {"id": pid}


@router.post("/intake/profiles/{profile_id}/versions", status_code=201)
def new_profile_version(profile_id: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    with engine.begin() as conn:
        p = _profile(conn, ctx, profile_id)
        if body.get("expected_version") != p["current_version"]:
            raise ApiError(409, "STALE_VERSION", "The profile changed since you loaded it.")
        mapping = body.get("mapping") or p["mapping"]
        _validate_mapping(p["record_type"], mapping)
        nv = p["current_version"] + 1
        conn.execute(text("""INSERT INTO import_profile_version(id, org_id, profile_id, version, mapping, status_map,
                             priority_map, created_by) VALUES (gen_random_uuid(), :o, :p, :v, CAST(:m AS jsonb),
                             CAST(:s AS jsonb), CAST(:pm AS jsonb), :by)"""),
                     {"o": ctx.org_id, "p": p["id"], "v": nv, "m": json.dumps(mapping),
                      "s": json.dumps(body.get("status_map", p["status_map"])),
                      "pm": json.dumps(body.get("priority_map", p["priority_map"])), "by": ctx.principal_id})
        conn.execute(text("UPDATE import_profile SET current_version = :v WHERE id = :id"), {"v": nv, "id": p["id"]})
        audit(conn, ctx, "intake.profile.version", "import_profile", p["id"], after={"version": nv})
    return {"id": str(p["id"]), "version": nv}


# ------------------------------------------------------------------ staging & preview
def lookup_maps(conn, org_id):
    offerings = {r["key"].lower(): dict(r) for r in conn.execute(
        text("SELECT id, key, name FROM offering WHERE org_id = :o"), {"o": org_id}).mappings()}
    teams = {}
    for r in conn.execute(text("SELECT key, name FROM team WHERE org_id = :o"), {"o": org_id}).mappings():
        teams[r["key"].lower()] = r["key"]
        teams[r["name"].lower()] = r["key"]
    return offerings, teams


def stage_rows(conn, ctx, profile, rows, filename, cutoff, digest, source_kind="upload", coverage_from=None):
    offerings, teams = lookup_maps(conn, ctx.org_id)
    batch_id = str(uuid.uuid4())
    conn.execute(text("""
        INSERT INTO import_batch(id, org_id, profile_version_id, connection_id, record_type, source_kind, filename,
                                 cutoff, digest, row_count, coverage_from, created_by)
        VALUES (:id, :o, :pv, :c, :rt, :sk, :fn, :cut, :d, :n, :cf, :by)
    """), {"id": batch_id, "o": ctx.org_id, "pv": profile["version_id"], "c": profile["connection_id"],
           "rt": profile["record_type"], "sk": source_kind, "fn": filename, "cut": cutoff, "d": digest, "n": len(rows),
           "cf": coverage_from, "by": ctx.principal_id})
    version = {"mapping": profile["mapping"], "status_map": profile["status_map"], "priority_map": profile["priority_map"]}
    valid = 0
    for i, raw in enumerate(rows, start=2):  # line 1 is the header
        mapped, reason = map_row(raw, version, profile["record_type"], ctx.org_key, offerings, teams, cutoff,
                                 profile["namespace"])
        valid += mapped is not None
        conn.execute(text("""INSERT INTO staged_row(batch_id, line_ref, raw, mapped, status, reason)
                             VALUES (:b, :l, CAST(:raw AS jsonb), CAST(:m AS jsonb), :s, :r)"""),
                     {"b": batch_id, "l": i, "raw": json.dumps(raw), "m": json.dumps(mapped) if mapped else None,
                      "s": "valid" if mapped else "invalid", "r": reason})
    return batch_id, valid


@router.post("/intake/batches", status_code=201)
def upload(profile_id: str = Form(...), cutoff: str = Form(...), coverage_from: str | None = Form(default=None),
           file: UploadFile = File(...), ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "FILE_TOO_LARGE", f"Files are limited to {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    cut = parse_time(cutoff, "cutoff")
    if cut is None or cut > utcnow():
        raise ApiError(422, "INVALID_CUTOFF", "cutoff is required and cannot be in the future.", field="cutoff")
    _, rows = parse_upload(data, file.filename)  # bounded while parsing; raises before any database write
    with engine.begin() as conn:
        profile = _profile(conn, ctx, profile_id)
        digest = hashlib.sha256(data + str(profile["version_id"]).encode()).hexdigest()
        batch_id, valid = stage_rows(conn, ctx, profile, rows, (file.filename or "upload")[:200], cut, digest,
                                     coverage_from=parse_time(coverage_from, "coverage_from"))
        audit(conn, ctx, "intake.batch.stage", "import_batch", batch_id,
              after={"rows": len(rows), "valid": valid, "digest": digest[:16]})
    return {"id": batch_id, "rows": len(rows), "valid": valid, "invalid": len(rows) - valid}


def _batch(conn, ctx, batch_id, lock=False):
    try:
        uuid.UUID(batch_id)
    except ValueError:
        raise not_found("batch")
    row = conn.execute(text(f"""
        SELECT b.*, v.version AS profile_version, p.current_version AS profile_current_version, p.name AS profile_name,
               p.id AS profile_id, c.namespace, pr.display_name AS created_by_name, j.state AS job_state
        FROM import_batch b JOIN import_profile_version v ON v.id = b.profile_version_id
        JOIN import_profile p ON p.id = v.profile_id JOIN source_connection c ON c.id = b.connection_id
        LEFT JOIN principal pr ON pr.id = b.created_by LEFT JOIN job j ON j.id = b.job_id
        WHERE b.id = :id AND b.org_id = :o {"FOR UPDATE OF b" if lock else ""}
    """), {"id": batch_id, "o": ctx.org_id}).mappings().one_or_none()
    if row is None:
        raise not_found("batch")
    return row


def _predict(conn, org_id, batch):
    if batch["record_type"] == "event":
        return dict(conn.execute(text("""
            SELECT count(*) FILTER (WHERE e.id IS NULL) AS new, count(*) FILTER (WHERE e.id IS NOT NULL) AS replay
            FROM staged_row s LEFT JOIN record_event e ON e.org_id = :o AND e.namespace = :ns
              AND e.record_type = s.mapped->>'record_type' AND e.source_id = s.mapped->>'source_id'
              AND e.event_key = s.mapped->>'event_key'
            WHERE s.batch_id = :b AND s.status = 'valid'
        """), {"o": org_id, "ns": batch["namespace"], "b": batch["id"]}).mappings().one())
    return dict(conn.execute(text("""
        WITH v AS (
          SELECT s.mapped, r.provider_version AS cur, o.payload_hash AS cur_hash,
                 CAST(s.mapped->>'source_updated_at' AS timestamptz) AS ver
          FROM staged_row s
          LEFT JOIN source_record r ON r.org_id = :o AND r.namespace = :ns AND r.record_type = s.mapped->>'record_type'
               AND r.source_id = s.mapped->>'source_id'
          LEFT JOIN record_observation o ON o.id = r.current_observation_id
          WHERE s.batch_id = :b AND s.status = 'valid')
        SELECT count(*) FILTER (WHERE cur IS NULL) AS new,
               count(*) FILTER (WHERE ver > cur) AS update,
               count(*) FILTER (WHERE ver = cur) AS same_version,
               count(*) FILTER (WHERE ver < cur) AS older
        FROM v
    """), {"o": org_id, "ns": batch["namespace"], "rt": batch["record_type"], "b": batch["id"]}).mappings().one())


@router.get("/intake/batches")
def batches(limit: str | None = None, ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT b.id, b.filename, b.record_type, b.source_kind, b.state, b.row_count, b.counts, b.cutoff,
                   b.created_at, b.committed_at, p.name AS profile_name, v.version AS profile_version,
                   pr.display_name AS created_by
            FROM import_batch b JOIN import_profile_version v ON v.id = b.profile_version_id
            JOIN import_profile p ON p.id = v.profile_id LEFT JOIN principal pr ON pr.id = b.created_by
            WHERE b.org_id = :o ORDER BY b.created_at DESC LIMIT :lim
        """), {"o": ctx.org_id, "lim": clamp_limit(limit, 25, 100)}).mappings().all()
    return {"items": [jsonable(r) for r in rows]}


@router.get("/intake/batches/{batch_id}")
def batch_detail(batch_id: str, ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    with engine.connect() as conn:
        b = _batch(conn, ctx, batch_id)
        stats = conn.execute(text("""SELECT count(*) FILTER (WHERE status='valid') AS valid,
                                     count(*) FILTER (WHERE status='invalid') AS invalid FROM staged_row WHERE batch_id=:b"""),
                             {"b": b["id"]}).mappings().one()
        reasons = conn.execute(text("""SELECT reason, count(*) AS n FROM staged_row WHERE batch_id=:b AND status='invalid'
                                       GROUP BY reason ORDER BY n DESC"""), {"b": b["id"]}).mappings().all()
        predicted = _predict(conn, ctx.org_id, b) if b["state"] == "staged" else None
    out = jsonable(b)
    out.pop("request_key", None)
    stale = b["state"] == "staged" and b["profile_version"] != b["profile_current_version"]
    return {"batch": out, "valid": stats["valid"], "invalid": stats["invalid"],
            "reasons": [dict(r) for r in reasons], "predicted": predicted, "preview_stale": stale,
            "status_url": f"/api/v1/intake/batches/{b['id']}"}


@router.get("/intake/batches/{batch_id}/preview")
def batch_preview(batch_id: str, ctx=CurrentCtx):
    return batch_detail(batch_id, ctx)


@router.get("/intake/batches/{batch_id}/rows")
def batch_rows(batch_id: str, status: str | None = None, cursor: str | None = None, limit: str | None = None,
               ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    lim = clamp_limit(limit, 50, 200)
    after = decode_cursor(cursor) or 0
    with engine.connect() as conn:
        b = _batch(conn, ctx, batch_id)
        rows = conn.execute(text("""SELECT line_ref, raw, mapped, status, reason, disposition FROM staged_row
            WHERE batch_id = :b AND line_ref > :after AND (CAST(:st AS text) IS NULL OR status = :st
                  OR disposition = :st) ORDER BY line_ref LIMIT :lim"""),
                            {"b": b["id"], "after": after, "st": status, "lim": lim + 1}).mappings().all()
    return {"items": [dict(r) for r in rows[:lim]],
            "next_cursor": encode_cursor(rows[lim - 1]["line_ref"]) if len(rows) > lim else None}


@router.post("/intake/batches/{batch_id}/commit", status_code=202)
def commit(batch_id: str, body: dict = Body(...), idempotency_key: str | None = Header(default=None),
           ctx=CurrentCtx):
    ctx.require_org("intake.manage")
    if not idempotency_key or len(idempotency_key) > 120:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "An Idempotency-Key header is required.")
    with engine.begin() as conn:
        b = _batch(conn, ctx, batch_id, lock=True)
        if b["state"] != "staged":
            if b["request_key"] == idempotency_key:  # exact replay returns the prior result
                return {"batch_id": str(b["id"]), "job_id": str(b["job_id"]), "state": b["state"], "replayed": True,
                        "status_url": f"/api/v1/intake/batches/{b['id']}"}
            raise ApiError(409, "BATCH_ALREADY_COMMITTED", "This batch was already committed by another request.")
        if body.get("preview_version") != b["preview_version"]:
            raise ApiError(409, "PREVIEW_MISMATCH", "The preview you reviewed is not the current preview.")
        if b["profile_version"] != b["profile_current_version"]:
            raise ApiError(409, "PREVIEW_STALE", "The mapping changed after this preview. Upload the file again.")
        if conn.execute(text("SELECT 1 FROM import_batch WHERE org_id=:o AND request_key=:k"),
                        {"o": ctx.org_id, "k": idempotency_key}).scalar_one_or_none():
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different request.")
        job_id = jobs.enqueue(conn, ctx.org_id, "intake_commit", {"batch_id": str(b["id"])}, ctx.principal_id)
        conn.execute(text("UPDATE import_batch SET state='committing', request_key=:k, job_id=:j WHERE id=:id"),
                     {"k": idempotency_key, "j": job_id, "id": b["id"]})
        audit(conn, ctx, "intake.batch.commit_requested", "import_batch", b["id"], after={"job_id": job_id})
    return {"batch_id": str(b["id"]), "job_id": job_id, "state": "committing", "replayed": False,
            "status_url": f"/api/v1/intake/batches/{b['id']}"}


def apply_batch(conn, batch_id):
    b = conn.execute(text("""SELECT b.*, c.namespace FROM import_batch b JOIN source_connection c ON c.id = b.connection_id
                             WHERE b.id = :id FOR UPDATE OF b"""), {"id": batch_id}).mappings().one()
    if b["state"] == "committed":
        return b["counts"]
    counts = {"accepted": 0, "replayed": 0, "historical": 0, "conflicting": 0, "rejected": 0}
    rows = conn.execute(text("SELECT line_ref, mapped, status, reason FROM staged_row WHERE batch_id = :b ORDER BY line_ref"),
                        {"b": batch_id}).mappings().all()
    for row in rows:
        if row["status"] != "valid":
            disposition, rid = "rejected", None
        elif b["record_type"] == "event":
            disposition, rid = ingest_event(conn, b["org_id"], b["connection_id"], b["namespace"], row["mapped"], batch_id), None
        else:
            disposition, rid = ingest_record(conn, b["org_id"], b["connection_id"], b["namespace"],
                                             row["mapped"]["record_type"], row["mapped"], {"line": row["line_ref"]},
                                             batch_id)
        counts[disposition] += 1
        conn.execute(text("UPDATE staged_row SET disposition = :d, record_id = :r WHERE batch_id = :b AND line_ref = :l"),
                     {"d": disposition, "r": rid, "b": batch_id, "l": row["line_ref"]})
    if b["record_type"] == "event":
        conn.execute(text("""INSERT INTO event_coverage(id, org_id, connection_id, covered, batch_id)
            SELECT gen_random_uuid(), :o, :c, tstzrange(coalesce(:cf, min(CAST(mapped->>'event_at' AS timestamptz))),
                   :cut, '[]'), :b FROM staged_row WHERE batch_id = :b AND status = 'valid' HAVING count(*) > 0"""),
                     {"o": b["org_id"], "c": b["connection_id"], "cf": b["coverage_from"], "cut": b["cutoff"], "b": batch_id})
    assert sum(counts.values()) == b["row_count"], "reconciliation mismatch"
    conn.execute(text("UPDATE import_batch SET state='committed', counts=CAST(:c AS jsonb), committed_at=now() WHERE id=:id"),
                 {"c": json.dumps(counts), "id": batch_id})
    conn.execute(text("""INSERT INTO audit_event(org_id, actor_kind, action, target_type, target_id, result, after_ref)
                         VALUES (:o, 'job', 'intake.batch.committed', 'import_batch', :id, 'success', CAST(:c AS jsonb))"""),
                 {"o": b["org_id"], "id": str(batch_id), "c": json.dumps(counts)})
    return counts


@jobs.handler("intake_commit")
def handle_commit(conn, job):
    # Authorization is re-evaluated when the job runs, not only when it was queued (P01-FIND-001 carried into
    # background work). Every write below happens in the job's own transaction after `jobs.hold` has confirmed this
    # worker still owns the current lease; the final job update is fenced too, so a stale worker that lost the
    # lease changes nothing (P02-FIND-002).
    jobs.hold(conn, job)
    batch_id = str(job["input_ref"]["batch_id"])
    if not principal_holds_org_capability(conn, job["org_id"], job.get("created_by"), "intake.manage"):
        conn.execute(text("""INSERT INTO audit_event(org_id, actor_id, actor_kind, action, target_type, target_id,
                             result) VALUES (:o, :a, 'job', 'intake.batch.commit', 'import_batch', :id, 'denied')"""),
                     {"o": job["org_id"], "a": job.get("created_by"), "id": batch_id})
        # Return the batch to 'staged' only while this job still owns it, so an authorized steward can commit it.
        conn.execute(text("""UPDATE import_batch SET state = 'staged', request_key = NULL, job_id = NULL
                             WHERE id = :b AND job_id = :j AND state = 'committing'"""), {"b": batch_id, "j": str(job["id"])})
        return jobs.Rejected("CommitNotAuthorized", {"batch_id": batch_id, "reason": "requester lacks organization-level intake.manage"})
    return apply_batch(conn, job["input_ref"]["batch_id"])


# ------------------------------------------------------------------ reconciliation & data quality
@router.get("/intake/reconciliation")
def reconciliation(ctx=CurrentCtx):
    ctx.require("quality.read")
    org_wide = ctx.can_org("quality.read")
    with engine.connect() as conn:
        batches = [] if not org_wide else conn.execute(text("""
            SELECT b.id, b.filename, b.record_type, b.source_kind, b.state, b.row_count, b.counts, b.cutoff,
                   b.committed_at, p.name AS profile_name
            FROM import_batch b JOIN import_profile_version v ON v.id = b.profile_version_id
            JOIN import_profile p ON p.id = v.profile_id
            WHERE b.org_id = :o ORDER BY b.created_at DESC LIMIT 50"""), {"o": ctx.org_id}).mappings().all()
        clause, params = ctx.scope_sql("r.offering_id", cap="quality.read")
        conflicts = conn.execute(text(f"""
            SELECT o.id, r.id AS record_id, r.source_id, r.record_type, f.name AS offering, o.provider_version,
                   o.payload->>'status' AS held_status, r.status AS accepted_status, o.ingested_at, o.batch_id
            FROM record_observation o JOIN source_record r ON r.id = o.record_id
            LEFT JOIN offering f ON f.id = r.offering_id
            WHERE o.org_id = :o AND o.disposition = 'conflict_held' AND {clause}
            ORDER BY o.ingested_at DESC LIMIT 100"""), {"o": ctx.org_id, **params}).mappings().all()
        quality = conn.execute(text(f"""
            SELECT count(*) FILTER (WHERE r.priority IS NULL) AS missing_priority,
                   count(*) FILTER (WHERE r.resolver_raw IS NOT NULL AND r.resolver_team_id IS NULL) AS unmapped_resolver,
                   count(*) FILTER (WHERE r.resolver_raw IS NULL) AS missing_resolver,
                   count(*) FILTER (WHERE (SELECT (o.payload->>'closed_at_inferred')::boolean FROM record_observation o
                                    WHERE o.id = r.current_observation_id)) AS closed_at_inferred,
                   count(*) AS records
            FROM source_record r WHERE r.org_id = :o AND {clause}"""), {"o": ctx.org_id, **params}).mappings().one()
        orphans = None if not org_wide else conn.execute(text("""SELECT count(*) FROM record_event e WHERE e.org_id = :o AND NOT EXISTS (
            SELECT 1 FROM source_record r WHERE r.org_id = e.org_id AND r.namespace = e.namespace
              AND r.record_type = e.record_type AND r.source_id = e.source_id)"""), {"o": ctx.org_id}).scalar_one()
        coverage = [] if not org_wide else conn.execute(text("""SELECT c.namespace, lower(v.covered) AS covered_from, upper(v.covered) AS covered_to
            FROM event_coverage v JOIN source_connection c ON c.id = v.connection_id WHERE v.org_id = :o
            ORDER BY lower(v.covered)"""), {"o": ctx.org_id}).mappings().all()
    items = []
    for b in batches:
        counts = b["counts"] or {}
        item = jsonable(b)
        item["reconciled"] = b["state"] != "committed" or sum(counts.values()) == b["row_count"]
        items.append(item)
    return {"as_of": iso(utcnow()), "scope": "organization" if org_wide else "offering", "batches": items, "conflicts": [jsonable(c) for c in conflicts],
            "quality": dict(quality) | {"orphan_events": orphans}, "event_coverage": [jsonable(c) for c in coverage]}


# ------------------------------------------------------------------ explorers
def _list_records(ctx, record_type, offering, state, status, priority, q, resolver, cursor, limit):
    ctx.require("records.read")
    lim = clamp_limit(limit, 50, 200)
    after = decode_cursor(cursor)
    clause, params = ctx.scope_sql("r.offering_id", cap="records.read")
    filters = """r.org_id = :o AND r.record_type = :rt AND {scope}
        AND (CAST(:off AS text) IS NULL OR f.key = :off) AND (CAST(:state AS text) IS NULL OR r.state_class = :state)
        AND (CAST(:status AS text) IS NULL OR r.status = :status) AND (CAST(:pri AS text) IS NULL OR r.priority = :pri)
        AND (CAST(:res AS text) IS NULL OR t.key = :res)
        AND (CAST(:q AS text) IS NULL OR r.source_id ILIKE '%' || :q || '%' OR r.title ILIKE '%' || :q || '%')""".format(scope=clause)
    args = {"o": ctx.org_id, "rt": record_type, "off": offering, "state": state, "status": status, "pri": priority,
            "res": resolver, "q": q, **params}
    with engine.connect() as conn:
        total = conn.execute(text(f"""SELECT count(*) FROM source_record r LEFT JOIN offering f ON f.id = r.offering_id
                                     LEFT JOIN team t ON t.id = r.resolver_team_id WHERE {filters}"""), args).scalar_one()
        rows = conn.execute(text(f"""
            SELECT r.id, r.source_id, r.title, r.category, r.status, r.status_raw, r.state_class, r.priority,
                   r.opened_at, r.closed_at, r.provider_version, f.key AS offering_key, f.name AS offering,
                   t.name AS resolver, r.resolver_raw, r.namespace,
                   (SELECT count(*) FROM record_observation o WHERE o.record_id = r.id) AS observations,
                   EXISTS (SELECT 1 FROM record_observation o WHERE o.record_id = r.id AND o.disposition='conflict_held') AS has_conflict
            FROM source_record r LEFT JOIN offering f ON f.id = r.offering_id LEFT JOIN team t ON t.id = r.resolver_team_id
            WHERE {filters} AND (CAST(:after_t AS timestamptz) IS NULL OR (r.opened_at, r.id) < (CAST(:after_t AS timestamptz), CAST(:after_id AS uuid)))
            ORDER BY r.opened_at DESC, r.id DESC LIMIT :lim
        """), {**args, "after_t": after[0] if after else None, "after_id": after[1] if after else None,
               "lim": lim + 1}).mappings().all()
        facets = conn.execute(text(f"""SELECT r.state_class, count(*) AS n FROM source_record r
            LEFT JOIN offering f ON f.id = r.offering_id LEFT JOIN team t ON t.id = r.resolver_team_id
            WHERE {filters} GROUP BY r.state_class"""), args).mappings().all()
    items = [jsonable(r) for r in rows[:lim]]
    nxt = encode_cursor([iso(rows[lim - 1]["opened_at"]), str(rows[lim - 1]["id"])]) if len(rows) > lim else None
    return {"as_of": iso(utcnow()), "total": total, "by_state": {f["state_class"]: f["n"] for f in facets},
            "items": items, "next_cursor": nxt}


@router.get("/incidents")
def incidents(offering: str | None = None, state: str | None = None, status: str | None = None,
              priority: str | None = None, q: str | None = None, resolver: str | None = None,
              cursor: str | None = None, limit: str | None = None, ctx=CurrentCtx):
    return _list_records(ctx, "incident", offering, state, status, priority, q, resolver, cursor, limit)


@router.get("/cases")
def cases(offering: str | None = None, state: str | None = None, status: str | None = None,
          priority: str | None = None, q: str | None = None, resolver: str | None = None,
          cursor: str | None = None, limit: str | None = None, ctx=CurrentCtx):
    return _list_records(ctx, "case", offering, state, status, priority, q, resolver, cursor, limit)


CURRENT_FIELDS = ("offering_id", "offering_key", "offering", "provider_version", "status", "status_raw", "state_class",
                  "priority", "opened_at", "closed_at", "resolver_team_id", "resolver", "resolver_raw", "title",
                  "category", "current_observation_id", "updated_at")


@router.get("/work-items/{record_id}/history")
def work_item_history(record_id: str, ctx=CurrentCtx):
    """Record history under the approved scope rule: restricted viewers see their own offering scope, including the
    periods when their offering owned the record (historical owner). Each observation is visible by the offering it
    records; each lifecycle event by the offering that owned the record at that time; the current projection only
    when the current offering is in scope. Organization-level readers see everything."""
    ctx.require("records.read")
    try:
        uuid.UUID(record_id)
    except ValueError:
        raise not_found("work item")
    org_wide = ctx.can_org("records.read")
    with engine.connect() as conn:
        r = conn.execute(text("""
            SELECT r.*, f.key AS offering_key, f.name AS offering, t.name AS resolver, c.name AS connection_name
            FROM source_record r LEFT JOIN offering f ON f.id = r.offering_id LEFT JOIN team t ON t.id = r.resolver_team_id
            JOIN source_connection c ON c.id = r.connection_id WHERE r.id = :id AND r.org_id = :o
        """), {"id": record_id, "o": ctx.org_id}).mappings().one_or_none()
        if r is None:
            raise not_found("work item")
        observations = conn.execute(text("""
            SELECT o.id, o.provider_version, o.ingested_at, o.disposition, o.payload, o.batch_id, b.filename, b.source_kind,
                   o.id = :cur AS is_current, f.id AS obs_offering_id
            FROM record_observation o LEFT JOIN import_batch b ON b.id = o.batch_id
            LEFT JOIN offering f ON f.org_id = o.org_id AND f.key = o.payload->>'offering_key'
            WHERE o.record_id = :r ORDER BY o.provider_version DESC, o.ingested_at DESC"""),
                                    {"r": r["id"], "cur": r["current_observation_id"]}).mappings().all()
        events = conn.execute(text("""SELECT event_key, event_at, event_type, from_value, to_value, ingested_at
            FROM record_event WHERE org_id = :o AND namespace = :ns AND record_type = :rt AND source_id = :sid
            ORDER BY event_at"""), {"o": ctx.org_id, "ns": r["namespace"], "rt": r["record_type"],
                                    "sid": r["source_id"]}).mappings().all()

    def visible(offering_id):
        return org_wide or (offering_id is not None and ctx.can("records.read", offering_id))

    current_visible = visible(r["offering_id"])
    seen_obs = [o for o in observations if visible(o["obs_offering_id"])]
    if not current_visible and not seen_obs:
        raise not_found("work item")
    # Ownership timeline from accepted and historical observations (held conflicts never change ownership).
    timeline = sorted(((o["provider_version"], o["obs_offering_id"]) for o in observations
                       if o["disposition"] != "conflict_held"), key=lambda t: t[0])

    def owner_at(at):
        owner = timeline[0][1] if timeline else r["offering_id"]
        for version, offering_id in timeline:
            if version <= at:
                owner = offering_id
        return owner

    seen_events = [e for e in events if visible(owner_at(e["event_at"]))]
    record = jsonable(r)
    if not current_visible:
        record = {k: (None if k in CURRENT_FIELDS else v) for k, v in record.items()}
    return {"record": record, "current_visible": current_visible,
            "observations": [jsonable({k: v for k, v in o.items() if k != "obs_offering_id"}) for o in seen_obs],
            "events": [jsonable(e) for e in seen_events],
            "scope": "organization" if org_wide else "offering"}
