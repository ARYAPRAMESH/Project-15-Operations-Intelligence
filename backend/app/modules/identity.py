"""P01 · Organization, identity, administration, service registry and audit."""
import uuid

from fastapi import APIRouter, Body, Request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core import (ROLE_CAPS, ROLE_LABELS, ApiError, CurrentCtx, audit, audit_denied, clamp_limit,
                      create_session, decode_cursor, encode_cursor, hash_token, identity_adapter, iso, jsonable,
                      not_found, parse_time, utcnow)
from app.db import engine

router = APIRouter(prefix="/api/v1")
SYNTHETIC_ISSUER = "synthetic-local"


# ---------------------------------------------------------------- session
@router.get("/auth/personas")
def personas():
    if identity_adapter() != "synthetic":
        raise ApiError(404, "NOT_FOUND", "Synthetic identity is disabled.")
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT p.subject, p.display_name, o.key AS org_key, o.name AS org_name, m.title,
                   array_agg(DISTINCT g.role) FILTER (WHERE g.role IS NOT NULL) AS roles
            FROM principal p JOIN membership m ON m.principal_id = p.id AND m.status = 'active'
            JOIN organization o ON o.id = m.org_id
            LEFT JOIN role_grant g ON g.org_id = m.org_id AND g.principal_id = p.id
                 AND (g.valid_to IS NULL OR g.valid_to > now())
            WHERE p.issuer = :iss GROUP BY p.subject, p.display_name, o.key, o.name, m.title
            ORDER BY o.key, p.display_name
        """), {"iss": SYNTHETIC_ISSUER}).mappings().all()
    return {"adapter": "synthetic", "personas": [dict(r) for r in rows]}


@router.post("/auth/synthetic-login")
def synthetic_login(body: dict = Body(...)):
    """Local synthetic identity adapter (ADR-02). Disabled outside local-synthetic mode."""
    if identity_adapter() != "synthetic":
        raise ApiError(404, "NOT_FOUND", "Synthetic identity is disabled.")
    subject, org_key = body.get("subject"), body.get("org")
    with engine.begin() as conn:
        row = conn.execute(text("""
            SELECT p.id AS principal_id, o.id AS org_id FROM principal p
            JOIN membership m ON m.principal_id = p.id AND m.status = 'active'
            JOIN organization o ON o.id = m.org_id
            WHERE p.issuer = :iss AND p.subject = :s AND (CAST(:o AS text) IS NULL OR o.key = :o)
            ORDER BY o.key LIMIT 1
        """), {"iss": SYNTHETIC_ISSUER, "s": subject, "o": org_key}).mappings().one_or_none()
        if row is None:
            raise ApiError(401, "UNAUTHENTICATED", "Unknown synthetic identity.")
        token = create_session(conn, row["principal_id"], row["org_id"])
    return {"token": token, "expires_in": 12 * 3600}


@router.post("/auth/logout")
def logout(request: Request):
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        with engine.begin() as conn:
            conn.execute(text("UPDATE app_session SET revoked_at = now() WHERE token_hash = :h"),
                         {"h": hash_token(header[7:])})
    return {"status": "signed_out"}


@router.get("/session")
def session(ctx=CurrentCtx):
    return {"principal": {"id": ctx.principal_id, "display_name": ctx.display_name, "subject": ctx.subject},
            "organization": {"id": ctx.org_id, "key": ctx.org_key, "name": ctx.org_name},
            "roles": [{"role": r, "label": ROLE_LABELS[r]} for r in ctx.roles],
            "grants": ctx.grants,
            "offering_scope": "organization" if ctx.offering_scope is None else "restricted",
            "capabilities": sorted(ctx.caps),
            "org_capabilities": sorted(c for c in ctx.caps if ctx.can_org(c))}


# ---------------------------------------------------------------- helpers
def offering_by_key(conn, ctx, key, action="read", cap="registry.read"):
    """Resolve an offering the caller may read. When `cap` is not the read capability it must ALSO be held for
    THIS offering: 403 for a visible offering without it, 404 for anything not visible (P01-FIND-001)."""
    row = conn.execute(text("SELECT id, key, name, ownership_version FROM offering WHERE org_id=:o AND key=:k"),
                       {"o": ctx.org_id, "k": key}).mappings().one_or_none()
    if row is None or not ctx.can("registry.read", row["id"]):
        if row is None:
            audit_denied(ctx, f"offering.{action}", "offering", key, "not_found_or_foreign")
        else:
            audit_denied(ctx, f"offering.{action}", "offering", key, "out_of_scope")
        raise not_found("offering")
    if cap != "registry.read" and not ctx.can(cap, row["id"]):
        audit_denied(ctx, f"offering.{action}", "offering", key, "capability_not_granted_for_offering")
        raise ApiError(403, "FORBIDDEN", "Your grants do not permit this action for this offering.", capability=cap)
    return row


def team_by_key(conn, ctx, key):
    row = conn.execute(text("SELECT id, key, name FROM team WHERE org_id=:o AND key=:k"),
                       {"o": ctx.org_id, "k": key}).mappings().one_or_none()
    if row is None:
        raise ApiError(422, "UNKNOWN_TEAM", "The team does not exist in your organization.", field="team")
    return row


def team_from_body(conn, ctx, body):
    """Owner team by `owner_team_id` (contract field, team UUID) or `owner_team` (team key), always within the
    caller's organization: a team id from another organization is indistinguishable from an unknown team."""
    tid = body.get("owner_team_id")
    if tid:
        try:
            uuid.UUID(str(tid))
        except ValueError:
            raise ApiError(422, "UNKNOWN_TEAM", "The team does not exist in your organization.", field="owner_team_id")
        row = conn.execute(text("SELECT id, key, name FROM team WHERE org_id=:o AND id=:id"),
                           {"o": ctx.org_id, "id": str(tid)}).mappings().one_or_none()
        if row is None:
            raise ApiError(422, "UNKNOWN_TEAM", "The team does not exist in your organization.", field="owner_team_id")
        return row
    return team_by_key(conn, ctx, body.get("owner_team"))


def owner_as_of(conn, org_id, offering_id, as_of):
    return conn.execute(text("""
        SELECT v.id, t.key AS owner_team, t.name AS owner_team_name, v.criticality, v.calendar_key,
               lower(v.valid) AS valid_from, upper(v.valid) AS valid_to
        FROM offering_version v JOIN team t ON t.org_id = v.org_id AND t.id = v.owner_team_id
        WHERE v.org_id = :o AND v.offering_id = :f AND v.valid @> CAST(:t AS timestamptz)
    """), {"o": org_id, "f": offering_id, "t": as_of}).mappings().one_or_none()


def resolvers_as_of(conn, org_id, offering_id, as_of):
    return conn.execute(text("""
        SELECT r.id, t.key AS team, t.name AS team_name, lower(r.valid) AS valid_from, upper(r.valid) AS valid_to
        FROM resolver_relation r JOIN team t ON t.org_id = r.org_id AND t.id = r.resolver_team_id
        WHERE r.org_id = :o AND r.offering_id = :f AND r.valid @> CAST(:t AS timestamptz) ORDER BY t.name
    """), {"o": org_id, "f": offering_id, "t": as_of}).mappings().all()


# ---------------------------------------------------------------- administration
@router.get("/admin/memberships")
def memberships(ctx=CurrentCtx):
    ctx.require_org("admin.manage")
    with engine.connect() as conn:
        members = conn.execute(text("""
            SELECT p.id, p.display_name, p.subject, m.status, m.title, m.version FROM membership m
            JOIN principal p ON p.id = m.principal_id WHERE m.org_id = :o ORDER BY p.display_name
        """), {"o": ctx.org_id}).mappings().all()
        grants = conn.execute(text("""
            SELECT g.id, g.principal_id, g.role, g.scope_type, o.key AS scope_key, o.name AS scope_name,
                   g.valid_from, g.valid_to, g.version,
                   (g.valid_from <= now() AND (g.valid_to IS NULL OR g.valid_to > now())) AS active
            FROM role_grant g LEFT JOIN offering o ON o.org_id = g.org_id AND o.id = g.scope_id
            WHERE g.org_id = :o ORDER BY g.created_at
        """), {"o": ctx.org_id}).mappings().all()
    out = []
    for m in members:
        item = jsonable(m)
        item["grants"] = [jsonable(g) | {"label": ROLE_LABELS[g["role"]]} for g in grants
                          if g["principal_id"] == m["id"]]
        out.append(item)
    return {"items": out, "roles": [{"role": r, "label": ROLE_LABELS[r]} for r in ROLE_CAPS]}


@router.post("/admin/memberships", status_code=201)
def add_membership(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("admin.manage")
    subject = (body.get("subject") or "").strip().lower()
    name = (body.get("display_name") or "").strip()
    if not subject or not name or len(subject) > 120 or len(name) > 120:
        raise ApiError(422, "INVALID_MEMBER", "subject and display_name are required (max 120 chars).")
    with engine.begin() as conn:
        pid = conn.execute(text("""
            INSERT INTO principal(id, issuer, subject, display_name) VALUES (:id, :iss, :s, :n)
            ON CONFLICT (issuer, subject) DO UPDATE SET display_name = principal.display_name RETURNING id
        """), {"id": str(uuid.uuid4()), "iss": SYNTHETIC_ISSUER, "s": subject, "n": name}).scalar_one()
        created = conn.execute(text("""
            INSERT INTO membership(org_id, principal_id, title) VALUES (:o, :p, :t)
            ON CONFLICT DO NOTHING RETURNING principal_id
        """), {"o": ctx.org_id, "p": pid, "t": body.get("title")}).scalar_one_or_none()
        if created is None:
            raise ApiError(409, "ALREADY_MEMBER", "This identity is already a member.")
        audit(conn, ctx, "membership.create", "principal", pid, after={"subject": subject})
        if body.get("role"):
            _create_grant(conn, ctx, str(pid), body["role"], body.get("scope_key"))
    return {"id": str(pid)}


def _create_grant(conn, ctx, principal_id, role, scope_key):
    if role not in ROLE_CAPS:
        raise ApiError(422, "INVALID_ROLE", "Unknown role.", field="role")
    scope_id = None
    if scope_key:
        scope_id = offering_by_key(conn, ctx, scope_key)["id"]
    member = conn.execute(text("SELECT 1 FROM membership WHERE org_id=:o AND principal_id=:p"),
                          {"o": ctx.org_id, "p": principal_id}).scalar_one_or_none()
    if member is None:
        raise not_found("member")
    gid = str(uuid.uuid4())
    conn.execute(text("""
        INSERT INTO role_grant(id, org_id, principal_id, role, scope_type, scope_id, created_by)
        VALUES (:id, :o, :p, :r, :st, :sid, :by)
    """), {"id": gid, "o": ctx.org_id, "p": principal_id, "r": role,
           "st": "offering" if scope_id else "org", "sid": scope_id, "by": ctx.principal_id})
    audit(conn, ctx, "grant.create", "role_grant", gid, after={"role": role, "scope": scope_key or "org"})
    return gid


@router.post("/admin/grants", status_code=201)
def create_grant(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("admin.manage")
    with engine.begin() as conn:
        gid = _create_grant(conn, ctx, body.get("principal_id"), body.get("role"), body.get("scope_key"))
    return {"id": gid}


@router.put("/admin/grants/{grant_id}")
def update_grant(grant_id: str, body: dict = Body(...), ctx=CurrentCtx):
    """Version-bound grant change. action=revoke ends the grant now (takes effect on the next request)."""
    ctx.require_org("admin.manage")
    expected = body.get("expected_version")
    if not isinstance(expected, int):
        raise ApiError(422, "EXPECTED_VERSION_REQUIRED", "expected_version is required.", field="expected_version")
    try:
        uuid.UUID(grant_id)
    except ValueError:
        raise not_found("grant")
    with engine.begin() as conn:
        row = conn.execute(text("SELECT * FROM role_grant WHERE id=:id AND org_id=:o FOR UPDATE"),
                           {"id": grant_id, "o": ctx.org_id}).mappings().one_or_none()
        if row is None:
            raise not_found("grant")
        if row["version"] != expected:
            raise ApiError(409, "STALE_VERSION", "The grant changed since you loaded it. Refresh and retry.",
                           current_version=row["version"])
        if body.get("action") == "revoke":
            if row["valid_to"] is not None and row["valid_to"] <= utcnow():
                raise ApiError(409, "ALREADY_REVOKED", "The grant is no longer active.")
            conn.execute(text("UPDATE role_grant SET valid_to = greatest(now(), valid_from + interval '1 microsecond'),"
                              " version = version + 1 WHERE id = :id"), {"id": grant_id})
            audit(conn, ctx, "grant.revoke", "role_grant", grant_id, before={"role": row["role"]},
                  after={"valid_to": "now"})
        else:
            valid_to = parse_time(body.get("valid_to"), "valid_to")
            conn.execute(text("UPDATE role_grant SET valid_to = :vt, version = version + 1 WHERE id = :id"),
                         {"vt": valid_to, "id": grant_id})
            audit(conn, ctx, "grant.update", "role_grant", grant_id, after={"valid_to": iso(valid_to)})
        version = conn.execute(text("SELECT version FROM role_grant WHERE id=:id"), {"id": grant_id}).scalar_one()
    return {"id": grant_id, "version": version}


# ---------------------------------------------------------------- teams
@router.get("/teams")
def teams(ctx=CurrentCtx):
    """Team directory. Without organization-level read, both the listed teams and the owned_offerings /
    resolver_links aggregates are limited to offerings in the caller's registry.read scope (P01-FIND-002)."""
    ctx.require("registry.read")
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT t.id, t.key, t.name, t.kind,
              (SELECT count(*) FROM team_member tm WHERE tm.org_id = t.org_id AND tm.team_id = t.id) AS members,
              (SELECT count(*) FROM offering_version v WHERE v.org_id = t.org_id AND v.owner_team_id = t.id
                 AND v.valid @> now()
                 AND (CAST(:org_wide AS boolean) OR v.offering_id = ANY(CAST(:scope_ids AS uuid[])))) AS owned_offerings,
              (SELECT count(*) FROM resolver_relation r WHERE r.org_id = t.org_id AND r.resolver_team_id = t.id
                 AND r.valid @> now()
                 AND (CAST(:org_wide AS boolean) OR r.offering_id = ANY(CAST(:scope_ids AS uuid[])))) AS resolver_links
            FROM team t WHERE t.org_id = :o AND (CAST(:org_wide AS boolean) OR EXISTS (
                SELECT 1 FROM offering_version v WHERE v.org_id = t.org_id AND v.owner_team_id = t.id
                  AND v.offering_id = ANY(CAST(:scope_ids AS uuid[]))
                UNION ALL SELECT 1 FROM resolver_relation r WHERE r.org_id = t.org_id AND r.resolver_team_id = t.id
                  AND r.offering_id = ANY(CAST(:scope_ids AS uuid[]))))
            ORDER BY t.name
        """), {"o": ctx.org_id, "org_wide": ctx.can_org("registry.read"),
               "scope_ids": list(ctx.scope_for("registry.read") or [])}).mappings().all()
    return {"items": [jsonable(r) for r in rows]}


@router.post("/teams", status_code=201)
def create_team(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("registry.manage")
    key, name, kind = (body.get("key") or "").strip().lower(), (body.get("name") or "").strip(), body.get("kind")
    if not key.replace("-", "").isalnum() or not name or kind not in ("support", "resolver"):
        raise ApiError(422, "INVALID_TEAM", "key (letters, digits, dashes), name and kind are required.")
    with engine.begin() as conn:
        tid = str(uuid.uuid4())
        try:
            conn.execute(text("INSERT INTO team(id, org_id, key, name, kind) VALUES (:id,:o,:k,:n,:kind)"),
                         {"id": tid, "o": ctx.org_id, "k": key, "n": name, "kind": kind})
        except IntegrityError:
            raise ApiError(409, "DUPLICATE_KEY", "A team with this key already exists.")
        audit(conn, ctx, "team.create", "team", tid, after={"key": key})
    return {"id": tid}


# ---------------------------------------------------------------- offerings
@router.get("/offerings")
def offerings(as_of: str | None = None, ctx=CurrentCtx):
    ctx.require("registry.read")
    at = parse_time(as_of, "as_of") or utcnow()
    clause, params = ctx.scope_sql("f.id", cap="registry.read")
    with engine.connect() as conn:
        rows = conn.execute(text(f"""
            SELECT f.id, f.key, f.name, f.ownership_version, t.key AS owner_team, t.name AS owner_team_name,
                   v.criticality, v.calendar_key, lower(v.valid) AS owner_since,
                   (SELECT count(*) FROM resolver_relation r WHERE r.org_id=f.org_id AND r.offering_id=f.id
                      AND r.valid @> CAST(:t AS timestamptz)) AS resolver_count,
                   (SELECT min(lower(v2.valid)) FROM offering_version v2 WHERE v2.org_id=f.org_id
                      AND v2.offering_id=f.id AND lower(v2.valid) > CAST(:t AS timestamptz)) AS next_change_at
            FROM offering f
            LEFT JOIN offering_version v ON v.org_id=f.org_id AND v.offering_id=f.id AND v.valid @> CAST(:t AS timestamptz)
            LEFT JOIN team t ON t.org_id=v.org_id AND t.id=v.owner_team_id
            WHERE f.org_id = :o AND {clause} ORDER BY f.name
        """), {"o": ctx.org_id, "t": at, **params}).mappings().all()
    return {"as_of": iso(at), "items": [jsonable(r) for r in rows]}


@router.post("/offerings", status_code=201)
def create_offering(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("registry.manage")
    key, name = (body.get("key") or "").strip().lower(), (body.get("name") or "").strip()
    criticality = body.get("criticality", "medium")
    if not key.replace("-", "").isalnum() or not name or criticality not in ("critical", "high", "medium", "low"):
        raise ApiError(422, "INVALID_OFFERING", "key, name and a valid criticality are required.")
    effective = parse_time(body.get("effective_at"), "effective_at") or utcnow()
    with engine.begin() as conn:
        team = team_from_body(conn, ctx, body)
        oid = str(uuid.uuid4())
        try:
            conn.execute(text("INSERT INTO offering(id, org_id, key, name) VALUES (:id,:o,:k,:n)"),
                         {"id": oid, "o": ctx.org_id, "k": key, "n": name})
        except IntegrityError:
            raise ApiError(409, "DUPLICATE_KEY", "An offering with this key already exists.")
        conn.execute(text("""
            INSERT INTO offering_version(id, org_id, offering_id, owner_team_id, criticality, calendar_key, valid,
                                         created_by)
            VALUES (:id, :o, :f, :t, :c, :cal, tstzrange(:from, NULL, '[)'), :by)
        """), {"id": str(uuid.uuid4()), "o": ctx.org_id, "f": oid, "t": team["id"], "c": criticality,
               "cal": body.get("calendar_key") or "standard", "from": effective, "by": ctx.principal_id})
        audit(conn, ctx, "offering.create", "offering", oid, after={"key": key, "owner": team["key"]})
    return {"id": oid, "key": key}


@router.get("/offerings/{key}")
def offering_detail(key: str, as_of: str | None = None, ctx=CurrentCtx):
    ctx.require("registry.read")
    at = parse_time(as_of, "as_of") or utcnow()
    with engine.connect() as conn:
        off = offering_by_key(conn, ctx, key)
        owner = owner_as_of(conn, ctx.org_id, off["id"], at)
        resolvers = resolvers_as_of(conn, ctx.org_id, off["id"], at)
    return {"as_of": iso(at), "offering": jsonable(off), "owner": jsonable(owner) if owner else None,
            "resolvers": [jsonable(r) for r in resolvers],
            "can_manage": ctx.can("registry.manage", off["id"]), "can_audit": ctx.can("audit.read", off["id"])}


@router.get("/offerings/{key}/history")
def offering_history(key: str, as_of: str | None = None, ctx=CurrentCtx):
    ctx.require("registry.read")
    at = parse_time(as_of, "as_of") or utcnow()
    with engine.connect() as conn:
        off = offering_by_key(conn, ctx, key)
        versions = conn.execute(text("""
            SELECT v.id, t.key AS owner_team, t.name AS owner_team_name, v.criticality, v.calendar_key,
                   lower(v.valid) AS valid_from, upper(v.valid) AS valid_to, v.created_at,
                   p.display_name AS created_by, v.valid @> CAST(:t AS timestamptz) AS effective_at_cutoff
            FROM offering_version v JOIN team t ON t.org_id=v.org_id AND t.id=v.owner_team_id
            LEFT JOIN principal p ON p.id = v.created_by
            WHERE v.org_id=:o AND v.offering_id=:f ORDER BY lower(v.valid)
        """), {"o": ctx.org_id, "f": off["id"], "t": at}).mappings().all()
        relations = conn.execute(text("""
            SELECT r.id, t.key AS team, t.name AS team_name, lower(r.valid) AS valid_from, upper(r.valid) AS valid_to,
                   r.version, r.valid @> CAST(:t AS timestamptz) AS effective_at_cutoff
            FROM resolver_relation r JOIN team t ON t.org_id=r.org_id AND t.id=r.resolver_team_id
            WHERE r.org_id=:o AND r.offering_id=:f ORDER BY lower(r.valid), t.name
        """), {"o": ctx.org_id, "f": off["id"], "t": at}).mappings().all()
    return {"as_of": iso(at), "offering": jsonable(off), "ownership": [jsonable(v) for v in versions],
            "resolver_relations": [jsonable(r) for r in relations]}


@router.put("/offerings/{key}/ownership")
def transfer_ownership(key: str, body: dict = Body(...), ctx=CurrentCtx):
    """Append a new effective-dated ownership version; the prior version is closed at effective_at."""
    ctx.require("registry.manage")
    expected = body.get("expected_version")
    if not isinstance(expected, int):
        raise ApiError(422, "EXPECTED_VERSION_REQUIRED", "expected_version is required.", field="expected_version")
    effective = parse_time(body.get("effective_at"), "effective_at")
    if effective is None:
        raise ApiError(422, "EFFECTIVE_AT_REQUIRED", "effective_at is required.", field="effective_at")
    with engine.begin() as conn:
        off = offering_by_key(conn, ctx, key, "transfer", cap="registry.manage")
        locked = conn.execute(text("SELECT ownership_version FROM offering WHERE id=:id FOR UPDATE"),
                              {"id": off["id"]}).scalar_one()
        if locked != expected:
            raise ApiError(409, "STALE_VERSION", "Ownership changed since you loaded it. Refresh and retry.",
                           current_version=locked)
        team = team_from_body(conn, ctx, body)
        later = conn.execute(text("""SELECT count(*) FROM offering_version WHERE org_id=:o AND offering_id=:f
                                     AND lower(valid) >= :e"""),
                             {"o": ctx.org_id, "f": off["id"], "e": effective}).scalar_one()
        if later:
            raise ApiError(409, "OVERLAPPING_PERIOD",
                           "A later ownership version already exists; effective dates cannot overlap.")
        prior = conn.execute(text("""SELECT id, criticality, calendar_key, owner_team_id FROM offering_version
                                     WHERE org_id=:o AND offering_id=:f AND valid @> CAST(:e AS timestamptz)"""),
                             {"o": ctx.org_id, "f": off["id"], "e": effective}).mappings().one_or_none()
        if prior is None:
            raise ApiError(409, "NO_PRIOR_VERSION", "No ownership version is effective at that time.")
        conn.execute(text("UPDATE offering_version SET valid = tstzrange(lower(valid), :e, '[)') WHERE id=:id"),
                     {"e": effective, "id": prior["id"]})
        new_id = str(uuid.uuid4())
        conn.execute(text("""
            INSERT INTO offering_version(id, org_id, offering_id, owner_team_id, criticality, calendar_key, valid,
                                         created_by)
            VALUES (:id, :o, :f, :t, :c, :cal, tstzrange(:e, NULL, '[)'), :by)
        """), {"id": new_id, "o": ctx.org_id, "f": off["id"], "t": team["id"],
               "c": body.get("criticality") or prior["criticality"], "cal": prior["calendar_key"],
               "e": effective, "by": ctx.principal_id})
        conn.execute(text("UPDATE offering SET ownership_version = ownership_version + 1 WHERE id=:id"),
                     {"id": off["id"]})
        audit(conn, ctx, "offering.ownership.transfer", "offering", off["id"],
              before={"version_id": str(prior["id"])},
              after={"version_id": new_id, "owner": team["key"], "effective_at": iso(effective)})
    return {"offering": key, "ownership_version": expected + 1, "version_id": new_id,
            "effective_at": iso(effective), "correlation_id": ctx.correlation_id}


@router.get("/offerings/{key}/resolver-relations")
def resolver_relations(key: str, as_of: str | None = None, ctx=CurrentCtx):
    ctx.require("registry.read")
    at = parse_time(as_of, "as_of") or utcnow()
    with engine.connect() as conn:
        off = offering_by_key(conn, ctx, key)
        return {"as_of": iso(at), "items": [jsonable(r) for r in resolvers_as_of(conn, ctx.org_id, off["id"], at)]}


@router.post("/offerings/{key}/resolver-relations", status_code=201)
def add_resolver(key: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require("registry.manage")
    start = parse_time(body.get("effective_from"), "effective_from") or utcnow()
    end = parse_time(body.get("effective_to"), "effective_to")
    if end and end <= start:
        raise ApiError(422, "INVALID_RANGE", "effective_to must be after effective_from.")
    with engine.begin() as conn:
        off = offering_by_key(conn, ctx, key, "resolver", cap="registry.manage")
        team = team_by_key(conn, ctx, body.get("resolver_team"))
        rid = str(uuid.uuid4())
        try:
            with conn.begin_nested():
                conn.execute(text("""
                    INSERT INTO resolver_relation(id, org_id, offering_id, resolver_team_id, valid, created_by)
                    VALUES (:id, :o, :f, :t, tstzrange(:s, :e, '[)'), :by)
                """), {"id": rid, "o": ctx.org_id, "f": off["id"], "t": team["id"], "s": start, "e": end,
                       "by": ctx.principal_id})
        except IntegrityError:
            raise ApiError(409, "OVERLAPPING_PERIOD", "This resolver link overlaps an existing period.")
        audit(conn, ctx, "offering.resolver.add", "offering", off["id"],
              after={"relation_id": rid, "team": team["key"], "from": iso(start), "to": iso(end)})
    return {"id": rid}


@router.put("/offerings/{key}/resolver-relations/{relation_id}")
def end_resolver(key: str, relation_id: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require("registry.manage")
    end = parse_time(body.get("effective_to"), "effective_to") or utcnow()
    with engine.begin() as conn:
        off = offering_by_key(conn, ctx, key, "resolver", cap="registry.manage")
        row = conn.execute(text("""SELECT id, version, lower(valid) AS s, upper(valid) AS e FROM resolver_relation
                                   WHERE id=CAST(:id AS uuid) AND org_id=:o AND offering_id=:f FOR UPDATE"""),
                           {"id": relation_id, "o": ctx.org_id, "f": off["id"]}).mappings().one_or_none()
        if row is None:
            raise not_found("resolver relation")
        if row["version"] != body.get("expected_version"):
            raise ApiError(409, "STALE_VERSION", "The relation changed since you loaded it.")
        if end <= row["s"]:
            raise ApiError(422, "INVALID_RANGE", "End must be after the start of the relation.")
        conn.execute(text("UPDATE resolver_relation SET valid = tstzrange(lower(valid), :e, '[)'),"
                          " version = version + 1 WHERE id = :id"), {"e": end, "id": row["id"]})
        audit(conn, ctx, "offering.resolver.end", "offering", off["id"],
              after={"relation_id": relation_id, "to": iso(end)})
    return {"id": relation_id, "version": row["version"] + 1}


# ---------------------------------------------------------------- audit
@router.get("/audit/events")
def audit_events(target_type: str | None = None, action: str | None = None, target_id: str | None = None,
                 limit: str | None = None,
                 cursor: str | None = None, ctx=CurrentCtx):
    ctx.require("audit.read")
    lim = clamp_limit(limit)
    after = decode_cursor(cursor)
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT a.id, a.at, a.action, a.target_type, a.target_id, a.result, a.correlation_id, a.policy_version,
                   a.actor_kind, p.display_name AS actor, a.after_ref
            FROM audit_event a LEFT JOIN principal p ON p.id = a.actor_id
            WHERE a.org_id = :o AND (CAST(:org_wide AS boolean) OR (a.target_type = 'offering'
                  AND (a.target_id = ANY(CAST(:scope_ids AS text[])) OR a.target_id IN (
                       SELECT key FROM offering WHERE org_id = :o AND id = ANY(CAST(:scope_uuid AS uuid[]))))))
              AND (CAST(:tt AS text) IS NULL OR a.target_type = :tt)
              AND (CAST(:ac AS text) IS NULL OR a.action LIKE :ac || '%')
              AND (CAST(:tid AS text) IS NULL OR a.target_id = :tid)
              AND (CAST(:after AS bigint) IS NULL OR a.id < :after)
            ORDER BY a.id DESC LIMIT :lim
        """), {"o": ctx.org_id, "tt": target_type, "ac": action, "tid": target_id, "after": after, "lim": lim + 1,
               "org_wide": ctx.can_org("audit.read"), "scope_ids": [str(x) for x in (ctx.scope_for("audit.read") or [])],
               "scope_uuid": list(ctx.scope_for("audit.read") or [])}).mappings().all()
    items = [jsonable(r) for r in rows[:lim]]
    return {"items": items, "next_cursor": encode_cursor(rows[lim - 1]["id"]) if len(rows) > lim else None}
