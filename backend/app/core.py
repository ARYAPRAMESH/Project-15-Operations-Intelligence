"""Shared identity, authorization, audit, error and pagination contracts.

The API owns all authority (ADR-02/03): organization and actor are resolved from
a server-issued session, never from caller input. Capabilities are derived from
active role grants; offering-scoped grants narrow visibility. Denied foreign
objects return 404 (existence is not disclosed); known resources with a
disallowed action return 403.
"""
import base64
import hashlib
import json
import os
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db import engine

EXPECTED_REVISION = "0010_p09"
POLICY_VERSION = "rbac-v1"
SEED_NS = uuid.UUID("7b0c6c2e-15a1-4c1e-9f15-000000000015")

ROLE_CAPS = {
    "org_admin": {"admin.manage", "registry.read", "registry.manage", "audit.read", "records.read",
                  "portfolio.read", "system.read", "policy.manage"},
    "data_steward": {"registry.read", "records.read", "intake.manage", "quality.read", "integrations.manage",
                     "integrations.read", "portfolio.read", "system.read"},
    "operations_manager": {"registry.read", "records.read", "portfolio.read", "briefs.manage", "policy.manage",
                           "investigations.run", "findings.read", "findings.review", "decisions.make",
                           "interventions.read", "interventions.manage", "improvement.read",
                           "improvement.manage", "outcomes.approve", "workforce.read", "workforce.named",
                           "workforce.request", "workforce.approve", "scenarios.manage", "scenarios.read", "reviews.read",
                           "reviews.manage", "quality.read", "ai.status", "integrations.read"},
    "offering_lead": {"registry.read", "records.read", "portfolio.read", "findings.read", "interventions.read",
                      "interventions.update", "improvement.read", "workforce.read", "workforce.named",
                      "workforce.request"},
    "leadership": {"portfolio.read", "reviews.read", "reviews.approve", "reviews.export", "workforce.aggregate",
                   "scenarios.read", "improvement.read"},
    "auditor": {"audit.read", "registry.read", "records.read", "portfolio.read", "findings.read",
                "interventions.read", "improvement.read", "reviews.read", "quality.read", "integrations.read",
                "ai.status", "system.read"},
}
ROLE_LABELS = {"org_admin": "Organization administrator", "data_steward": "Data steward",
               "operations_manager": "Operations manager", "offering_lead": "Offering lead",
               "leadership": "Leadership reviewer", "auditor": "Auditor"}


def seed_id(*parts):
    return str(uuid.uuid5(SEED_NS, ":".join(parts)))


def utcnow():
    return datetime.now(timezone.utc)


def parse_time(value, field_name="time"):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(422, "INVALID_TIME", f"{field_name} must be an ISO-8601 timestamp", field=field_name)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def iso(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if value else None


class ApiError(Exception):
    def __init__(self, status, code, message, **extra):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def error_response(request: Request, exc: ApiError):
    body = {"code": exc.code, "message": exc.message,
            "correlation_id": getattr(request.state, "correlation_id", None)}
    body.update(exc.extra)
    return JSONResponse({"error": body}, status_code=exc.status)


def not_found(kind="resource"):
    return ApiError(404, "NOT_FOUND", f"The requested {kind} was not found in your scope.")


@dataclass
class Ctx:
    principal_id: str
    org_id: str
    org_key: str
    org_name: str
    display_name: str
    subject: str
    roles: list
    caps: set
    offering_scope: set | None  # None = every offering in the organization
    correlation_id: str
    grants: list = field(default_factory=list)

    def can(self, cap):
        return cap in self.caps

    def require(self, cap):
        if cap not in self.caps:
            raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability=cap)

    def sees(self, offering_id):
        return self.offering_scope is None or str(offering_id) in self.offering_scope

    def scope_sql(self, column="offering_id"):
        """SQL fragment + params restricting rows to visible offerings."""
        if self.offering_scope is None:
            return "TRUE", {}
        return f"{column} = ANY(CAST(:scope_ids AS uuid[]))", {"scope_ids": list(self.offering_scope)}


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(conn, principal_id, org_id, hours=12):
    token = secrets.token_urlsafe(32)
    conn.execute(text("INSERT INTO app_session(token_hash, principal_id, org_id, expires_at) "
                      "VALUES (:h, :p, :o, now() + make_interval(hours => :hrs))"),
                 {"h": hash_token(token), "p": principal_id, "o": org_id, "hrs": hours})
    return token


def load_ctx(conn, token, correlation_id):
    row = conn.execute(text("""
        SELECT s.principal_id, s.org_id FROM app_session s
        WHERE s.token_hash = :h AND s.revoked_at IS NULL AND s.expires_at > now()
    """), {"h": hash_token(token)}).mappings().one_or_none()
    if row is None:
        return None
    return principal_ctx(conn, row["org_id"], row["principal_id"], correlation_id)


def principal_ctx(conn, org_id, principal_id, correlation_id=None):
    """Resolve a principal's CURRENT authority in an organization (used per request and by workers before publishing)."""
    row = conn.execute(text("""
        SELECT m.principal_id, m.org_id, o.key AS org_key, o.name AS org_name, p.display_name, p.subject
        FROM membership m JOIN principal p ON p.id = m.principal_id JOIN organization o ON o.id = m.org_id
        WHERE m.org_id = :o AND m.principal_id = :p AND m.status = 'active'
    """), {"o": str(org_id), "p": str(principal_id)}).mappings().one_or_none()
    if row is None:
        return None
    grants = conn.execute(text("""
        SELECT g.id, g.role, g.scope_type, g.scope_id, g.version, o.key AS scope_key
        FROM role_grant g LEFT JOIN offering o ON o.org_id = g.org_id AND o.id = g.scope_id
        WHERE g.org_id = :o AND g.principal_id = :p AND g.valid_from <= now()
          AND (g.valid_to IS NULL OR g.valid_to > now())
    """), {"o": row["org_id"], "p": row["principal_id"]}).mappings().all()
    caps, roles, scope = set(), [], set()
    org_wide = False
    for g in grants:
        caps |= ROLE_CAPS.get(g["role"], set())
        roles.append(g["role"])
        if g["scope_type"] == "org":
            org_wide = True
        else:
            scope.add(str(g["scope_id"]))
    return Ctx(str(row["principal_id"]), str(row["org_id"]), row["org_key"], row["org_name"],
               row["display_name"], row["subject"], sorted(set(roles)), caps,
               None if org_wide else scope, correlation_id,
               [{"id": str(g["id"]), "role": g["role"], "scope_type": g["scope_type"],
                 "scope_key": g["scope_key"], "version": g["version"]} for g in grants])


def current(request: Request, authorization: str | None = Header(default=None)) -> Ctx:
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, "UNAUTHENTICATED", "Sign in to continue.")
    with engine.connect() as conn:
        ctx = load_ctx(conn, authorization[7:], getattr(request.state, "correlation_id", None))
    if ctx is None:
        raise ApiError(401, "UNAUTHENTICATED", "Your session has expired or was revoked.")
    return ctx


CurrentCtx = Depends(current)


def audit(conn, ctx, action, target_type, target_id, result="success", before=None, after=None,
          actor_kind="principal"):
    conn.execute(text("""
        INSERT INTO audit_event(org_id, actor_id, actor_kind, action, target_type, target_id, result,
                                correlation_id, policy_version, before_ref, after_ref)
        VALUES (:org, :actor, :kind, :action, :tt, :tid, :result, :cid, :pv,
                CAST(:before AS jsonb), CAST(:after AS jsonb))
    """), {"org": ctx.org_id if ctx else None, "actor": ctx.principal_id if ctx else None, "kind": actor_kind,
           "action": action, "tt": target_type, "tid": str(target_id) if target_id else None, "result": result,
           "cid": ctx.correlation_id if ctx else None, "pv": POLICY_VERSION,
           "before": json.dumps(before, default=str) if before is not None else None,
           "after": json.dumps(after, default=str) if after is not None else None})


def audit_denied(ctx, action, target_type, target_id, reason):
    """Record a scope-safe denial in its own transaction (business state unchanged)."""
    with engine.begin() as conn:
        audit(conn, ctx, action, target_type, target_id, result=f"denied:{reason}")


def encode_cursor(value):
    return base64.urlsafe_b64encode(json.dumps(value, default=str).encode()).decode()


def decode_cursor(cursor):
    if not cursor:
        return None
    try:
        return json.loads(base64.urlsafe_b64decode(cursor.encode()))
    except (ValueError, json.JSONDecodeError):
        raise ApiError(422, "INVALID_CURSOR", "The pagination cursor is not valid.")


def clamp_limit(limit, default=50, maximum=200):
    try:
        value = int(limit or default)
    except ValueError:
        raise ApiError(422, "INVALID_LIMIT", "limit must be an integer")
    return max(1, min(value, maximum))


def jsonable(row):
    out = {}
    for key, value in dict(row).items():
        if isinstance(value, datetime):
            out[key] = iso(value)
        elif isinstance(value, uuid.UUID):
            out[key] = str(value)
        else:
            out[key] = value
    return out


def identity_adapter():
    return os.getenv("IDENTITY_ADAPTER", "synthetic")
