"""P07 · Workforce Intelligence.

Coverage gaps, skills, team workload, specialist dependencies and support/training requests.

* Evidence: the SUPPLIED synthetic coverage fixture plus SUPPLEMENTARY synthetic roster and skills
  fixtures, loaded with provenance by `load_fixtures` (separate from the P02 intake contract).
* Coverage per shift = rostered staff holding a skill that is valid for the whole shift. No roster
  evidence for a shift -> status UNKNOWN (never a guessed diagnosis).
* No staff scoring, ranking or automated allocation. Workload is compared with rostered capacity
  at offering level only.
* Named detail needs `workforce.named` and is removed server-side (API and CSV export). Leadership
  (`workforce.aggregate`) sees aggregates with small-group suppression (policy `workforce_min_group`).
* Every capability is applied FOR the offering (P01-FIND-001/002): detail rows need `workforce.read` for their
  offering and names `workforce.named` for it; an organization-level grant without a workforce capability never
  widens either. Requests need `workforce.request` for the offering and supervisor transitions `workforce.approve`.
* Workload attributes each record to the offering in its as-of observation (P03-FIND-001).
"""
import csv
import hashlib
import io
import uuid
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Body, Header
from fastapi.responses import Response
from sqlalchemy import text

from app.core import ApiError, CurrentCtx, audit, iso, jsonable, not_found, parse_time, utcnow
from app.db import engine
from app.modules.portfolio import load_policy

router = APIRouter(prefix="/api/v1")
FIXTURES = Path(__file__).resolve().parent.parent.parent / "fixtures"
SKILL_NAMES = {"access-specialist": "Access specialist", "platform-specialist": "Platform specialist", "network-specialist": "Network specialist",
               "erp-specialist": "ERP specialist", "workplace-specialist": "Workplace specialist", "endpoint-specialist": "Endpoint specialist"}
KINDS = {"backup": "Backup cover", "mentoring": "Mentoring", "cross_training": "Cross-training", "temporary_pairing": "Temporary pairing"}
TERMINAL = {"declined", "completed", "cancelled"}
TRANSITIONS = {"requested": {"approved", "declined", "cancelled"}, "approved": {"completed", "cancelled"}}
SUPERVISOR = {"approved", "declined", "completed"}
READ, NAMED, AGGREGATE, REQUEST, APPROVE = "workforce.read", "workforce.named", "workforce.aggregate", "workforce.request", "workforce.approve"


# ------------------------------------------------------------------ fixture loading
def _source(conn, org_id, kind, filename, provenance, rows, raw):
    sha = hashlib.sha256(raw).hexdigest()
    existing = conn.execute(text("SELECT id FROM workforce_source WHERE org_id = :o AND filename = :f AND sha256 = :s"),
                            {"o": org_id, "f": filename, "s": sha}).scalar_one_or_none()
    if existing:
        return None
    sid = str(uuid.uuid4())
    conn.execute(text("""INSERT INTO workforce_source(id, org_id, kind, filename, provenance, row_count, sha256)
                         VALUES (:id, :o, :k, :f, :p, :n, :s)"""), {"id": sid, "o": org_id, "k": kind, "f": filename, "p": provenance, "n": len(rows), "s": sha})
    return sid


def _read(name):
    raw = (FIXTURES / name).read_bytes()
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8")))), raw


def _skill(conn, org_id, key):
    return conn.execute(text("""INSERT INTO skill(id, org_id, key, name) VALUES (gen_random_uuid(), :o, :k, :n)
        ON CONFLICT (org_id, key) DO UPDATE SET name = EXCLUDED.name RETURNING id"""), {"o": org_id, "k": key, "n": SKILL_NAMES.get(key, key)}).scalar_one()


def _ids(conn, org_id):
    off = dict(conn.execute(text("SELECT key, id FROM offering WHERE org_id = :o"), {"o": org_id}).all())
    teams = dict(conn.execute(text("SELECT key, id FROM team WHERE org_id = :o"), {"o": org_id}).all())
    return off, teams


def load_fixtures(conn, org_id, org_key):
    """Idempotent (by file checksum). Rows for other organizations in a file are ignored."""
    off, teams = _ids(conn, org_id)
    loaded = {}
    rows, raw = _read("synthetic_skills.csv")
    rows = [r for r in rows if r["organization"] == org_key]
    if rows and (sid := _source(conn, org_id, "skills", "synthetic_skills.csv", "supplementary_synthetic", rows, raw)):
        for r in rows:
            staff = conn.execute(text("""INSERT INTO staff_member(id, org_id, ref, display_name, team_id) VALUES (gen_random_uuid(), :o, :r, :n, :t)
                ON CONFLICT (org_id, ref) DO UPDATE SET display_name = EXCLUDED.display_name RETURNING id"""),
                                 {"o": org_id, "r": r["staff_ref"], "n": r["display_name"], "t": teams[r["team"]]}).scalar_one()
            conn.execute(text("""INSERT INTO member_skill(id, org_id, staff_id, skill_id, offering_id, level, valid, source_id)
                VALUES (gen_random_uuid(), :o, :st, :sk, :off, :lvl, tstzrange(:a, :b, '[)'), :src)"""),
                         {"o": org_id, "st": staff, "sk": _skill(conn, org_id, r["skill"]), "off": off[r["offering"]], "lvl": r["level"],
                          "a": parse_time(r["valid_from"]), "b": parse_time(r["valid_to"]) if r["valid_to"] else None, "src": sid})
        loaded["skills"] = len(rows)
    for name, prov in (("fixture_coverage.csv", "supplied_fixture"), ("synthetic_workforce_coverage.csv", "supplementary_synthetic")):
        rows, raw = _read(name)
        rows = [r for r in rows if r["organization"] == org_key]
        if rows and (sid := _source(conn, org_id, "coverage", name, prov, rows, raw)):
            for r in rows:
                conn.execute(text("""INSERT INTO coverage_shift(id, org_id, offering_id, skill_id, shift, required, declared_available, source_id)
                    VALUES (gen_random_uuid(), :o, :off, :sk, tstzrange(:a, :b, '[)'), :req, :av, :src) ON CONFLICT DO NOTHING"""),
                             {"o": org_id, "off": off[r["offering"]], "sk": _skill(conn, org_id, r["skill"]), "a": parse_time(r["shift_start"]),
                              "b": parse_time(r["shift_end"]), "req": int(r["planned"]), "av": int(r["available"]) if r["available"] != "" else None, "src": sid})
            loaded[name] = len(rows)
    rows, raw = _read("synthetic_roster.csv")
    rows = [r for r in rows if r["organization"] == org_key]
    if rows and (sid := _source(conn, org_id, "roster", "synthetic_roster.csv", "supplementary_synthetic", rows, raw)):
        staff = dict(conn.execute(text("SELECT ref, id FROM staff_member WHERE org_id = :o"), {"o": org_id}).all())
        for r in rows:
            conn.execute(text("""INSERT INTO roster_assignment(id, org_id, staff_id, offering_id, shift, source_id)
                VALUES (gen_random_uuid(), :o, :st, :off, tstzrange(:a, :b, '[)'), :src)"""),
                         {"o": org_id, "st": staff[r["staff_ref"]], "off": off[r["offering"]], "a": parse_time(r["shift_start"]),
                          "b": parse_time(r["shift_end"]), "src": sid})
        loaded["roster"] = len(rows)
    return loaded


# ------------------------------------------------------------------ access helpers
def _access(ctx):
    """'named' | 'team' | 'aggregate': the view served. Detail wherever workforce.read is held FOR an offering;
    otherwise aggregates wherever workforce.aggregate is held. Names are then decided per offering (_named)."""
    if ctx.can(READ):
        return "named" if any(ctx.can(NAMED, o) for o in _read_offerings(ctx)) else "team"
    if ctx.can(AGGREGATE):
        return "aggregate"
    raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability=READ)


def _read_offerings(ctx):
    scope = ctx.scope_for(READ)
    return [None] if scope is None else list(scope)


def _cap(level):
    return AGGREGATE if level == "aggregate" else READ


def _scope(ctx, column, cap):
    """Rows whose offering is in the capability-specific scope (never the union of all grants)."""
    return ctx.scope_sql(column, cap=cap)


def _named(ctx, level, offering_id):
    return level != "aggregate" and ctx.can(NAMED, offering_id)


def _min_group(conn, org_id):
    return int(load_policy(conn, org_id)["rules"].get("workforce_min_group", 3))


def _suppress(n, k):
    return {"value": n, "suppressed": False} if n == 0 or n >= k else {"value": None, "suppressed": True, "label": f"fewer than {k}"}


# ------------------------------------------------------------------ coverage
def compute_coverage(conn, ctx, level, offering=None, start=None, end=None):
    clause, params = _scope(ctx, "c.offering_id", _cap(level))
    shifts = conn.execute(text(f"""
        SELECT c.id, c.offering_id, o.key AS offering_key, o.name AS offering, s.key AS skill_key, s.name AS skill, lower(c.shift) AS start,
               upper(c.shift) AS "end", c.required, c.declared_available, src.provenance, src.filename, src.loaded_at
        FROM coverage_shift c JOIN offering o ON o.id = c.offering_id JOIN skill s ON s.id = c.skill_id JOIN workforce_source src ON src.id = c.source_id
        WHERE c.org_id = :o AND {clause} AND (CAST(:off AS text) IS NULL OR o.key = :off)
          AND (CAST(:a AS timestamptz) IS NULL OR upper(c.shift) > :a) AND (CAST(:b AS timestamptz) IS NULL OR lower(c.shift) < :b)
        ORDER BY lower(c.shift), o.name"""), {"o": ctx.org_id, "off": offering, "a": start, "b": end, **params}).mappings().all()
    roster = conn.execute(text(f"""
        SELECT r.offering_id, lower(r.shift) AS start, upper(r.shift) AS "end", m.id AS staff_id, m.display_name, m.ref, src.loaded_at
        FROM roster_assignment r JOIN staff_member m ON m.id = r.staff_id JOIN workforce_source src ON src.id = r.source_id
        WHERE r.org_id = :o AND {clause.replace('c.offering_id', 'r.offering_id')}"""), {"o": ctx.org_id, **params}).mappings().all()
    skills = conn.execute(text("""SELECT ms.staff_id, ms.offering_id, s.key AS skill_key, lower(ms.valid) AS vfrom, upper(ms.valid) AS vto
        FROM member_skill ms JOIN skill s ON s.id = ms.skill_id WHERE ms.org_id = :o"""), {"o": ctx.org_id}).mappings().all()
    by_staff = defaultdict(list)
    for s in skills:
        by_staff[s["staff_id"]].append(s)
    out = []
    for sh in shifts:
        on = [r for r in roster if r["offering_id"] == sh["offering_id"] and r["start"] < sh["end"] and r["end"] > sh["start"]]
        row = jsonable({k: v for k, v in sh.items() if k not in ("id", "offering_id")}) | {"id": str(sh["id"]), "_named": _named(ctx, level, sh["offering_id"])}
        if not on:
            row.update(status="unknown", available=None, gap=None, reason="No roster evidence for this shift", staff=[], roster_loaded_at=None)
        else:
            staff, valid = [], 0
            for r in on:
                if not (r["start"] <= sh["start"] and r["end"] >= sh["end"]):
                    why = "rostered for part of the shift"
                else:
                    held = [s for s in by_staff[r["staff_id"]] if s["skill_key"] == sh["skill_key"] and s["offering_id"] == sh["offering_id"]]
                    ok = [s for s in held if s["vfrom"] <= sh["start"] and (s["vto"] is None or s["vto"] >= sh["end"])]
                    why = None if ok else ("skill expired " + iso(max(s["vto"] for s in held if s["vto"]))[:10] if any(s["vto"] and s["vto"] < sh["end"] for s in held)
                                           else "skill not held")
                valid += why is None
                staff.append({"name": r["display_name"], "ref": r["ref"], "counts": why is None, "excluded_reason": why})
            row.update(available=valid, gap=max(sh["required"] - valid, 0), status="covered" if valid >= sh["required"] else "gap",
                       reason=None, staff=staff, roster_loaded_at=iso(max(r["loaded_at"] for r in on)))
        row["declared_mismatch"] = sh["declared_available"] is not None and row["available"] is not None and sh["declared_available"] != row["available"]
        out.append(row)
    return out


def _strip(rows, level):
    """Names only where workforce.named is held FOR the row's offering; counts-only detail elsewhere."""
    for r in rows:
        if not r.pop("_named"):
            r["staff"] = [{"counts": s["counts"], "excluded_reason": s["excluded_reason"]} for s in r["staff"]] if level != "aggregate" else []
    return rows


def _daily(rows):
    days = defaultdict(lambda: {"shifts": 0, "gap": 0, "unknown": 0})
    for r in rows:
        d = days[(r["offering"], r["start"][:10])]
        d["shifts"] += 1
        d["gap"] += r["status"] == "gap"
        d["unknown"] += r["status"] == "unknown"
    return [{"offering": o, "day": day, **v} for (o, day), v in sorted(days.items(), key=lambda x: (x[0][1], x[0][0]))]


@router.get("/workforce/coverage")
def coverage(offering: str | None = None, start: str | None = None, end: str | None = None, ctx=CurrentCtx):
    level = _access(ctx)
    with engine.connect() as conn:
        rows = compute_coverage(conn, ctx, level, offering, parse_time(start, "start"), parse_time(end, "end"))
        sources = conn.execute(text("SELECT kind, filename, provenance, row_count, loaded_at FROM workforce_source WHERE org_id = :o ORDER BY kind, filename"),
                               {"o": ctx.org_id}).mappings().all()
    summary = defaultdict(lambda: {"shifts": 0, "covered": 0, "gap": 0, "unknown": 0, "required": 0, "available": 0})
    for r in rows:
        s = summary[r["offering_key"]]
        s["offering"] = r["offering"]
        s["shifts"] += 1
        s[r["status"]] += 1
        if r["status"] != "unknown":
            s["required"] += r["required"]
            s["available"] += r["available"]
    body = {"level": level, "summary": [{"offering_key": k, **v} for k, v in sorted(summary.items())], "sources": [jsonable(s) for s in sources]}
    if level == "aggregate":  # leadership: daily aggregates only, no shift-level staffing detail
        for s in body["summary"]:  # person counts could be isolated with narrow filters (P15-GAP-0008)
            s.pop("required", None)
            s.pop("available", None)
        body["daily"] = _daily(rows)
        return body
    body["shifts"] = _strip(rows, level)
    return body


@router.get("/workforce/export.csv")
def export(ctx=CurrentCtx):
    level = _access(ctx)
    with engine.connect() as conn:
        rows = compute_coverage(conn, ctx, level)
    out = io.StringIO()
    w = csv.writer(out)
    if level == "aggregate":  # the same daily aggregate the API serves: no shift-level detail through the export
        w.writerow(["offering", "day", "shifts", "gap_shifts", "unknown_shifts"])
        for d in _daily(rows):
            w.writerow([d["offering"], d["day"], d["shifts"], d["gap"], d["unknown"]])
    else:
        rows = _strip(rows, level)
        w.writerow(["offering", "skill", "shift_start", "shift_end", "required", "available", "status", "gap"] + (["rostered_staff"] if level == "named" else []))
        for r in rows:
            named = [s for s in r["staff"] if "name" in s]
            w.writerow([r["offering"], r["skill"], r["start"], r["end"], r["required"], "" if r["available"] is None else r["available"], r["status"],
                        "" if r["gap"] is None else r["gap"]] + (["; ".join(s["name"] + ("" if s["counts"] else f" ({s['excluded_reason']})") for s in named)] if level == "named" else []))
    with engine.begin() as conn:
        audit(conn, ctx, "workforce.export", "organization", ctx.org_id, after={"level": level, "rows": len(rows)})
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="workforce-coverage.csv"'})


# ------------------------------------------------------------------ skills and dependencies
def _skill_rows(conn, ctx, at, level):
    clause, params = _scope(ctx, "ms.offering_id", _cap(level))
    return conn.execute(text(f"""
        SELECT ms.offering_id, m.ref, m.display_name, t.name AS team, s.key AS skill_key, s.name AS skill, o.key AS offering_key, o.name AS offering, ms.level,
               lower(ms.valid) AS valid_from, upper(ms.valid) AS valid_to, ms.valid @> CAST(:at AS timestamptz) AS valid_now, src.loaded_at
        FROM member_skill ms JOIN staff_member m ON m.id = ms.staff_id JOIN team t ON t.id = m.team_id JOIN skill s ON s.id = ms.skill_id
        JOIN offering o ON o.id = ms.offering_id JOIN workforce_source src ON src.id = ms.source_id
        WHERE ms.org_id = :o AND {clause} ORDER BY o.name, s.name, m.display_name"""), {"o": ctx.org_id, "at": at, **params}).mappings().all()


def _as_of(conn, ctx, at):
    if at:
        return parse_time(at, "at")
    last = conn.execute(text("SELECT max(upper(shift)) FROM coverage_shift WHERE org_id = :o"), {"o": ctx.org_id}).scalar_one()
    return min(last, utcnow()) if last else utcnow()


@router.get("/workforce/skills")
def skills(at: str | None = None, ctx=CurrentCtx):
    level = _access(ctx)
    with engine.connect() as conn:
        when = _as_of(conn, ctx, at)
        rows = _skill_rows(conn, ctx, when, level)
        k = _min_group(conn, ctx.org_id)
    groups = defaultdict(lambda: {"valid": 0, "expired": 0})
    for r in rows:
        g = groups[(r["offering"], r["skill"])]
        g["valid" if r["valid_now"] else "expired"] += 1
    agg = [{"offering": o, "skill": s, "valid": _suppress(v["valid"], k) if level == "aggregate" else {"value": v["valid"], "suppressed": False},
            "expired": _suppress(v["expired"], k) if level == "aggregate" else {"value": v["expired"], "suppressed": False}}
           for (o, s), v in sorted(groups.items())]
    body = {"level": level, "as_of": iso(when), "min_group": k, "by_skill": agg}
    if level == "named":
        body["matrix"] = [jsonable({k_: v for k_, v in r.items() if k_ != "offering_id"}) for r in rows if _named(ctx, level, r["offering_id"])]
    return body


@router.get("/workforce/dependencies")
def dependencies(at: str | None = None, ctx=CurrentCtx):
    level = _access(ctx)
    with engine.connect() as conn:
        when = _as_of(conn, ctx, at)
        rows = _skill_rows(conn, ctx, when, level)
        k = _min_group(conn, ctx.org_id)
    by = defaultdict(list)
    for r in rows:
        by[(r["offering_key"], r["offering"], r["skill"])].append(r)
    items = []
    for (ok, o, s), rs in sorted(by.items()):
        valid = [r for r in rs if r["valid_now"]]
        count = _suppress(len(valid), k) if level == "aggregate" else {"value": len(valid), "suppressed": False}
        # A suppressed count must not be recoverable from the derived label (no small-group inference).
        risk = ("below_min_group" if count["suppressed"] else
                "critical" if len(valid) <= 1 else "elevated" if len(valid) == 2 else "resilient")
        item = {"offering_key": ok, "offering": o, "skill": s, "risk": risk, "valid_specialists": count}
        if _named(ctx, level, rs[0]["offering_id"]):
            item["specialists"] = [r["display_name"] for r in valid]
            item["lapsed"] = [{"name": r["display_name"], "valid_to": iso(r["valid_to"])} for r in rs if not r["valid_now"]]
        items.append(item)
    return {"level": level, "as_of": iso(when), "min_group": k, "items": items}


# ------------------------------------------------------------------ workload (offering level, never per person)
@router.get("/workforce/workload")
def workload(ctx=CurrentCtx):
    level = _access(ctx)
    clause, params = _scope(ctx, "c.offering_id", _cap(level))
    with engine.connect() as conn:
        span = conn.execute(text("SELECT min(lower(shift)), max(upper(shift)) FROM coverage_shift WHERE org_id = :o"), {"o": ctx.org_id}).one()
        if span[0] is None:
            return {"level": level, "items": [], "window": None}
        a, b = span
        cap = conn.execute(text(f"""
            SELECT o.key, o.name, o.id, count(DISTINCT c.id) AS shifts,
                   count(DISTINCT c.id) FILTER (WHERE NOT EXISTS (SELECT 1 FROM roster_assignment x WHERE x.offering_id = c.offering_id AND x.shift && c.shift)) AS unrostered
            FROM coverage_shift c JOIN offering o ON o.id = c.offering_id
            WHERE c.org_id = :o AND {clause} GROUP BY o.key, o.name, o.id ORDER BY o.name"""), {"o": ctx.org_id, **params}).mappings().all()
        # Each roster assignment's hours inside the window, counted once (not once per skill row sharing its shift).
        hours = dict(conn.execute(text("""
            SELECT r.offering_id, sum(EXTRACT(EPOCH FROM least(upper(r.shift), :b) - greatest(lower(r.shift), :a)) / 3600)
            FROM roster_assignment r WHERE r.org_id = :o AND r.shift && tstzrange(:a, :b, '[)') GROUP BY r.offering_id"""),
                                  {"o": ctx.org_id, "a": a, "b": b}).all())
        work = {r[0]: (r[1], r[2]) for r in conn.execute(text("""
            SELECT COALESCE(f.id, r.offering_id) AS offering_id,
                   count(*) FILTER (WHERE CAST(o.payload->>'opened_at' AS timestamptz) >= :a AND CAST(o.payload->>'opened_at' AS timestamptz) < :b),
                   count(*) FILTER (WHERE CAST(o.payload->>'closed_at' AS timestamptz) >= :a AND CAST(o.payload->>'closed_at' AS timestamptz) < :b)
            FROM (SELECT DISTINCT ON (record_id) record_id, payload FROM record_observation WHERE org_id = :o AND disposition = 'accepted'
                  AND provider_version < :b ORDER BY record_id, provider_version DESC) o JOIN source_record r ON r.id = o.record_id
            LEFT JOIN offering f ON f.org_id = r.org_id AND f.key = o.payload->>'offering_key'  -- offering as observed (P03-FIND-001)
            GROUP BY 1"""), {"o": ctx.org_id, "a": a, "b": b})}
    hours_by = hours
    items = []
    for c in cap:
        opened, closed = work.get(c["id"], (0, 0))
        hours = float(hours_by.get(c["id"]) or 0)
        items.append({"offering_key": c["key"], "offering": c["name"], "opened": opened, "closed": closed, "rostered_hours": round(hours, 1),
                      "items_per_rostered_hour": round(opened / hours, 2) if hours else None, "shifts": c["shifts"], "unrostered_shifts": c["unrostered"],
                      "note": "Roster evidence missing for some shifts; capacity is understated." if c["unrostered"] else None})
    return {"level": level, "window": {"start": iso(a), "end": iso(b)}, "items": items,
            "principle": "Workload is compared with rostered specialist capacity per offering. Individuals are never scored or ranked."}


# ------------------------------------------------------------------ support requests
def _request_rows(conn, ctx, rid=None, lock=False):
    clause, params = _scope(ctx, "q.offering_id", REQUEST)
    return conn.execute(text(f"""
        SELECT q.*, o.key AS offering_key, o.name AS offering, t.name AS owner_team, s.name AS skill, m.display_name AS staff_name,
               p.display_name AS requested_by_name, p.subject AS requested_by_subject
        FROM support_request q JOIN offering o ON o.id = q.offering_id JOIN team t ON t.id = q.owner_team_id JOIN principal p ON p.id = q.requested_by
        LEFT JOIN skill s ON s.id = q.skill_id LEFT JOIN staff_member m ON m.id = q.staff_id
        WHERE q.org_id = :o AND {clause} {"AND q.id = :id" if rid else ""} ORDER BY q.created_at DESC {"FOR UPDATE OF q" if lock else ""}"""),
                        {"o": ctx.org_id, "id": rid, **params}).mappings().all()


def _request_public(r, ctx):
    out = jsonable(r)
    if not ctx.can(NAMED, r["offering_id"]):
        out.pop("staff_name", None)
    out.pop("staff_id", None)
    out["kind_label"] = KINDS[r["kind"]]
    return out


@router.get("/workforce/support-requests")
def requests_list(ctx=CurrentCtx):
    if not ctx.can(REQUEST):
        raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability=REQUEST)
    with engine.connect() as conn:
        rows = _request_rows(conn, ctx)
        clause, params = _scope(ctx, "ms.offering_id", NAMED)
        staff = [s for s in conn.execute(text(f"""SELECT DISTINCT m.ref, m.display_name, o.key AS offering_key, o.id AS offering_id FROM member_skill ms
            JOIN staff_member m ON m.id = ms.staff_id JOIN offering o ON o.id = ms.offering_id WHERE ms.org_id = :o AND {clause} ORDER BY m.display_name"""),
                                         {"o": ctx.org_id, **params}).mappings().all() if ctx.can(REQUEST, s["offering_id"])]
        skills_ = conn.execute(text("SELECT key, name FROM skill WHERE org_id = :o ORDER BY name"), {"o": ctx.org_id}).mappings().all()
    return {"items": [_request_public(r, ctx) for r in rows], "kinds": KINDS, "skills": [dict(s) for s in skills_],
            "staff": [{k: v for k, v in s.items() if k != "offering_id"} for s in staff], "can_approve": ctx.can(APPROVE)}


@router.post("/workforce/support-requests", status_code=201)
def create_request(body: dict = Body(...), idempotency_key: str | None = Header(default=None), ctx=CurrentCtx):
    ctx.require(REQUEST)
    if not idempotency_key:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "An Idempotency-Key header is required.")
    kind, reason = body.get("kind"), (body.get("reason") or "").strip()
    if kind not in KINDS:
        raise ApiError(422, "INVALID_KIND", "kind must be backup, mentoring, cross_training or temporary_pairing.", field="kind")
    if len(reason) < 10:
        raise ApiError(422, "REASON_REQUIRED", "Describe the support need.", field="reason")
    with engine.begin() as conn:
        off = conn.execute(text("SELECT id FROM offering WHERE org_id = :o AND key = :k"), {"o": ctx.org_id, "k": body.get("offering")}).scalar_one_or_none()
        if off is None or not ctx.can(REQUEST, off):
            raise not_found("offering")
        prior = conn.execute(text("SELECT id, offering_id, requested_by FROM support_request WHERE org_id = :o AND idempotency_key = :k"),
                             {"o": ctx.org_id, "k": idempotency_key}).mappings().one_or_none()
        if prior:
            if str(prior["requested_by"]) != ctx.principal_id or str(prior["offering_id"]) != str(off):
                raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was already used for a different request.")
            return {"id": str(prior["id"]), "replayed": True}
        owner = conn.execute(text("SELECT owner_team_id FROM offering_version WHERE offering_id = :o AND valid @> now()"), {"o": off}).scalar_one()
        skill_id = conn.execute(text("SELECT id FROM skill WHERE org_id = :o AND key = :k"), {"o": ctx.org_id, "k": body.get("skill")}).scalar_one_or_none() if body.get("skill") else None
        staff_id = None
        if body.get("staff_ref"):
            if not ctx.can(NAMED, off):
                raise ApiError(403, "FORBIDDEN", "Naming staff requires named workforce access for this offering.", capability=NAMED)
            staff_id = conn.execute(text("""SELECT m.id FROM staff_member m JOIN member_skill ms ON ms.staff_id = m.id
                WHERE m.org_id = :o AND m.ref = :r AND ms.offering_id = :off LIMIT 1"""), {"o": ctx.org_id, "r": body["staff_ref"], "off": off}).scalar_one_or_none()
            if staff_id is None:
                raise ApiError(422, "INVALID_STAFF", "The named person must hold a skill for this offering.", field="staff_ref")
        a, b = parse_time(body.get("window_start"), "window_start"), parse_time(body.get("window_end"), "window_end")
        if a and b and b <= a:
            raise ApiError(422, "INVALID_WINDOW", "The end must be after the start.", field="window_end")
        rid = str(uuid.uuid4())
        conn.execute(text("""INSERT INTO support_request(id, org_id, offering_id, kind, skill_id, staff_id, reason, window_start, window_end, owner_team_id,
                                requested_by, idempotency_key) VALUES (:id, :o, :off, :k, :sk, :st, :r, :a, :b, :t, :by, :key)"""),
                     {"id": rid, "o": ctx.org_id, "off": off, "k": kind, "sk": skill_id, "st": staff_id, "r": reason[:600], "a": a, "b": b, "t": owner,
                      "by": ctx.principal_id, "key": idempotency_key})
        conn.execute(text("""INSERT INTO support_request_transition(org_id, request_id, version, from_status, to_status, reason, actor_id, actor_role)
                             VALUES (:o, :r, 1, NULL, 'requested', :why, :a, :role)"""),
                     {"o": ctx.org_id, "r": rid, "why": reason[:600], "a": ctx.principal_id, "role": ",".join(ctx.roles)})
        audit(conn, ctx, "workforce.request.create", "support_request", rid, after={"kind": kind, "offering": body.get("offering")})
    return {"id": rid, "replayed": False}


@router.get("/workforce/support-requests/{rid}")
def request_detail(rid: str, ctx=CurrentCtx):
    ctx.require(REQUEST)
    try:
        uuid.UUID(rid)
    except ValueError:
        raise not_found("support request")
    with engine.connect() as conn:
        rows = _request_rows(conn, ctx, rid)
        if not rows:
            raise not_found("support request")
        trail = conn.execute(text("""SELECT t.version, t.from_status, t.to_status, t.reason, t.actor_role, t.at, p.display_name AS actor
            FROM support_request_transition t JOIN principal p ON p.id = t.actor_id WHERE t.request_id = :r ORDER BY t.version DESC"""), {"r": rid}).mappings().all()
    r = rows[0]
    allowed = sorted(s for s in TRANSITIONS.get(r["status"], set())
                     if (s in SUPERVISOR and ctx.can(APPROVE, r["offering_id"]))
                     or (s == "cancelled" and (ctx.can(APPROVE, r["offering_id"]) or str(r["requested_by"]) == ctx.principal_id)))
    return {"request": _request_public(r, ctx), "transitions": [jsonable(t) for t in trail], "allowed": allowed, "terminal": r["status"] in TERMINAL}


@router.post("/workforce/support-requests/{rid}/transitions")
def request_transition(rid: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require(REQUEST)
    to, reason = body.get("to"), (body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Every change needs a reason.", field="reason")
    try:
        uuid.UUID(rid)
    except ValueError:
        raise not_found("support request")
    with engine.begin() as conn:
        rows = _request_rows(conn, ctx, rid, lock=True)  # workforce.request scope re-checked against CURRENT grants
        if not rows:
            raise not_found("support request")
        r = rows[0]
        if r["status"] in TERMINAL:
            raise ApiError(409, "TERMINAL_STATE", f"This request is {r['status']}.")
        if body.get("expected_version") != r["version"]:
            raise ApiError(409, "STALE_VERSION", "This request changed since you loaded it. Reload to see the current state.", current_version=r["version"])
        if to not in TRANSITIONS[r["status"]]:
            raise ApiError(409, "INVALID_TRANSITION", f"Cannot move from {r['status']} to {to}.")
        if to in SUPERVISOR and not ctx.can(APPROVE, r["offering_id"]):
            raise ApiError(403, "FORBIDDEN", "Only a supervisor for this offering can approve, decline or complete.", capability=APPROVE)
        if to == "cancelled" and not (ctx.can(APPROVE, r["offering_id"]) or str(r["requested_by"]) == ctx.principal_id):
            raise ApiError(403, "FORBIDDEN", "Only the requester or a supervisor for this offering can cancel.", capability=APPROVE)
        conn.execute(text("UPDATE support_request SET status = :s, version = version + 1, updated_at = now() WHERE id = :id"), {"s": to, "id": rid})
        conn.execute(text("""INSERT INTO support_request_transition(org_id, request_id, version, from_status, to_status, reason, actor_id, actor_role)
                             VALUES (:o, :r, :v, :f, :t, :why, :a, :role)"""),
                     {"o": ctx.org_id, "r": rid, "v": r["version"] + 1, "f": r["status"], "t": to, "why": reason[:600], "a": ctx.principal_id,
                      "role": ",".join(ctx.roles)})
        audit(conn, ctx, f"workforce.request.{to}", "support_request", rid, before={"status": r["status"]}, after={"status": to, "version": r["version"] + 1})
    return {"id": rid, "status": to, "version": r["version"] + 1}
