"""P10 Governed Automation: one governed publication flow (BR-025, VA-15).

The single bounded action is `add_work_note`: publish a reviewed note about an intervention to one
source work item through an approved connection. The whole capability is DISABLED unless the
deployment sets P15_PUBLICATION_ENABLED=1, and the only target adapter is SYNTHETIC: a connection
whose provider is not `scripted` is refused (live external write-back is not authorized).

Invariant: a single approved effect is attributable and repeat dispatch remains safe.
- Approval binds intent version, canonical payload hash, target, credential identity, connection
  version, policy version and expiry; it is given by a second person (never the requester).
- Dispatch revalidates everything, at request time and again in the worker under the job fence.
- The effect key is derived from the intent and payload; the target stores it, so a resend can never
  create a second effect, and read-back proves what the target holds.
- A lost acknowledgement (or a worker that lost its lease after sending) is UNKNOWN, never retried:
  another dispatch is refused until reconciliation (read-back or a recorded manual check).
"""
import hashlib
import json
import os
import uuid
from datetime import timedelta

from fastapi import APIRouter, Body, Header
from sqlalchemy import text

from app import jobs
from app.core import ApiError, CurrentCtx, audit, iso, jsonable, not_found, principal_holds_org_capability, utcnow
from app.db import engine

router = APIRouter(prefix="/api/v1", tags=["publication"])

POLICY = "publication-v1"          # reviewed publication policy version bound into every approval
MAX_APPROVAL_HOURS = 72
MAX_NOTE = 1000


def enabled():
    return os.getenv("P15_PUBLICATION_ENABLED") == "1"


def _require_enabled():
    if not enabled():
        raise ApiError(409, "PUBLICATION_DISABLED", "Governed publication is disabled in this deployment. Nothing can be sent to a source system.")


# ------------------------------------------------------------------ synthetic target (the only adapter)
class AckLost(Exception):
    """The request may have reached the target, but no acknowledgement came back."""


class TargetRejected(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


FAULT = {"mode": None}  # test and demo hook: None | "drop_ack" | "lost_before_write" | "reject"


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(payload):
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


class SyntheticTarget:
    """Stand-in for a source system's write API with a client-supplied correlation (effect) key.
    Writing the same effect key twice stores one record: the target is idempotent by effect key."""

    def publish(self, conn_factory, effect_key, payload):
        mode = FAULT["mode"]
        if mode == "reject":
            raise TargetRejected("TARGET_REJECTED")
        if mode == "lost_before_write":
            raise AckLost()
        with conn_factory() as c:
            c.execute(text("""INSERT INTO synthetic_publication_sink(effect_key, source_id, target_id, action, body, digest)
                              VALUES (:k, :sid, :t, :a, CAST(:b AS jsonb), :d) ON CONFLICT (effect_key) DO NOTHING"""),
                      {"k": effect_key, "sid": "SYN-" + effect_key[:12], "t": payload["target"]["number"], "a": payload["action"],
                       "b": canonical(payload), "d": digest(payload)})
            row = c.execute(text("SELECT source_id, digest FROM synthetic_publication_sink WHERE effect_key = :k"), {"k": effect_key}).one()
        if mode == "drop_ack":
            raise AckLost()
        return {"source_id": row[0], "digest": row[1]}

    def read_back(self, conn, effect_key):
        row = conn.execute(text("SELECT source_id, digest FROM synthetic_publication_sink WHERE effect_key = :k"), {"k": effect_key}).one_or_none()
        return {"source_id": row[0], "digest": row[1]} if row else None


TARGET = SyntheticTarget()


# ------------------------------------------------------------------ shared checks
def _intent(c, org_id, iid, lock=False):
    try:
        uuid.UUID(iid)
    except ValueError:
        raise not_found("publication intent")
    row = c.execute(text(f"""SELECT pi.*, ic.provider, ic.enabled AS connection_enabled, ic.version AS live_connection_version,
               ic.credential_ref AS live_credential_ref, ic.name AS connection_name, i.title AS intervention_title
        FROM publication_intent pi JOIN integration_connection ic ON ic.id = pi.connection_id JOIN intervention i ON i.id = pi.intervention_id
        WHERE pi.id = :id AND pi.org_id = :o {"FOR UPDATE OF pi" if lock else ""}"""), {"id": iid, "o": org_id}).mappings().one_or_none()
    if row is None:
        raise not_found("publication intent")
    return row


def _live_approval(c, iid):
    return c.execute(text("SELECT * FROM publication_approval WHERE intent_id = :i AND revoked_at IS NULL"), {"i": iid}).mappings().one_or_none()


def effect_key(intent):
    return hashlib.sha256(f"p15-publication:{intent['org_id']}:{intent['id']}:{intent['canonical_payload_hash']}".encode()).hexdigest()


def problems(c, intent, approval, dispatcher_id):
    """Why this intent may not be sent now (None if it may). Used at request time and in the worker."""
    if not enabled():
        return "PUBLICATION_DISABLED"
    if approval is None:
        return "APPROVAL_REVOKED" if intent["status"] == "revoked" else "APPROVAL_REQUIRED"
    if approval["expires_at"] <= utcnow():
        return "APPROVAL_EXPIRED"
    if approval["policy_version"] != POLICY:
        return "POLICY_CHANGED"
    if approval["intent_version"] != intent["version"]:
        return "APPROVAL_STALE"
    if digest(intent["payload"]) != intent["canonical_payload_hash"] or approval["payload_hash"] != intent["canonical_payload_hash"]:
        return "CONTENT_CHANGED"
    if approval["target_id"] != intent["target_id"] or intent["payload"]["target"]["number"] != intent["target_id"]:
        return "TARGET_CHANGED"
    if intent["provider"] != "scripted":
        return "LIVE_WRITE_NOT_AUTHORIZED"
    if not intent["connection_enabled"]:
        return "CONNECTION_DISABLED"
    if (intent["live_credential_ref"] or "synthetic:none") != approval["credential_ref"]:
        return "CREDENTIAL_CHANGED"
    if intent["live_connection_version"] != approval["connection_version"]:
        return "CONNECTION_CHANGED"
    if str(approval["approved_by"]) == str(dispatcher_id):
        return "APPROVER_CANNOT_DISPATCH"
    if not principal_holds_org_capability(c, intent["org_id"], approval["approved_by"], "publication.approve"):
        return "APPROVER_NO_LONGER_AUTHORIZED"
    if not principal_holds_org_capability(c, intent["org_id"], dispatcher_id, "publication.request"):
        return "DISPATCHER_NO_LONGER_AUTHORIZED"
    return None


def _set_intent(c, iid, status):
    c.execute(text("UPDATE publication_intent SET status = :s, updated_at = now() WHERE id = :i"), {"s": status, "i": iid})


def _job_audit(c, org_id, action, iid, result, after):
    c.execute(text("""INSERT INTO audit_event(org_id, actor_kind, action, target_type, target_id, result, after_ref)
                      VALUES (:o, 'job', :a, 'publication_intent', :t, :r, CAST(:af AS jsonb))"""),
              {"o": org_id, "a": action, "t": str(iid), "r": result, "af": json.dumps(after, default=str)})


# ------------------------------------------------------------------ worker
def _fenced(c, job_id, fence):
    cur = c.execute(text("SELECT fence, state FROM job WHERE id = :id FOR UPDATE"), {"id": job_id}).mappings().one()
    if cur["fence"] != fence or cur["state"] != "running":
        raise jobs.StaleFence(f"job {job_id} fence {fence} is no longer current")


def begin_send(attempt_id, job_id, fence):
    """Under the fence: revalidate and mark the attempt `sending` (committed BEFORE any external call), or settle it.
    Returns (intent, key) to send, or None when nothing may be sent."""
    with engine.begin() as c:
        _fenced(c, job_id, fence)
        a = c.execute(text("SELECT * FROM dispatch_attempt WHERE id = :id FOR UPDATE"), {"id": attempt_id}).mappings().one()
        intent = _intent(c, a["org_id"], str(a["intent_id"]), lock=True)
        if a["state"] == "sending":
            # An earlier owner may have sent before losing its lease: never resend; require reconciliation.
            c.execute(text("""UPDATE dispatch_attempt SET state = 'unknown', fence = :f, error_code = 'WORKER_LEASE_LOST', finished_at = now(),
                              detail = 'A previous worker lost its lease after starting to send. The result is unknown and needs reconciliation.'
                              WHERE id = :id"""), {"f": fence, "id": attempt_id})
            _set_intent(c, intent["id"], "unknown")
            _job_audit(c, a["org_id"], "publication.dispatch.unknown", intent["id"], "failure", {"attempt": str(attempt_id), "code": "WORKER_LEASE_LOST"})
            return None
        if a["state"] != "queued":
            return None
        live = _live_approval(c, intent["id"])
        # The approval this attempt was requested under must still be the live one (not revoked, not replaced).
        code = "APPROVAL_REVOKED" if live is None or str(live["id"]) != str(a["approval_id"]) else problems(c, intent, live, a["requested_by"])
        if code:  # nothing is sent; the approval (if any) stays as it is
            c.execute(text("UPDATE dispatch_attempt SET state = 'blocked', fence = :f, error_code = :e, finished_at = now() WHERE id = :id"),
                      {"f": fence, "e": code, "id": attempt_id})
            _set_intent(c, intent["id"], "revoked" if code == "APPROVAL_REVOKED" else "approved")
            _job_audit(c, a["org_id"], "publication.dispatch.blocked", intent["id"], "denied", {"attempt": str(attempt_id), "code": code})
            return None
        c.execute(text("UPDATE dispatch_attempt SET state = 'sending', fence = :f, sent_at = now() WHERE id = :id"), {"f": fence, "id": attempt_id})
        _job_audit(c, a["org_id"], "publication.dispatch.send", intent["id"], "success", {"attempt": str(attempt_id), "effect_key": a["stable_effect_key"]})
        return dict(intent), a["stable_effect_key"]


def finish_send(attempt_id, job_id, fence, outcome):
    """Under the fence: record the target's answer. A stale worker raises StaleFence and changes nothing."""
    with engine.begin() as c:
        _fenced(c, job_id, fence)
        a = c.execute(text("SELECT * FROM dispatch_attempt WHERE id = :id FOR UPDATE"), {"id": attempt_id}).mappings().one()
        if a["state"] != "sending" or a["fence"] != fence:
            raise jobs.StaleFence(f"attempt {attempt_id} is no longer owned by fence {fence}")
        iid, org = a["intent_id"], a["org_id"]
        expected = c.execute(text("SELECT canonical_payload_hash FROM publication_intent WHERE id = :i"), {"i": iid}).scalar_one()
        kind = outcome["kind"]
        if kind == "ack":
            back = TARGET.read_back(c, a["stable_effect_key"])  # acknowledgement, then read-back
            verified = back is not None and back["digest"] == expected
            c.execute(text("""INSERT INTO reconciliation_receipt(id, org_id, intent_id, attempt_id, method, outcome, source_id, observed_digest, expected_digest)
                              VALUES (:id, :o, :i, :a, 'read_back', :oc, :sid, :od, :ed)"""),
                      {"id": str(uuid.uuid4()), "o": org, "i": iid, "a": attempt_id, "oc": "verified" if verified else ("mismatch" if back else "absent"),
                       "sid": back["source_id"] if back else outcome["source_id"], "od": back["digest"] if back else None, "ed": expected})
            state, code = ("succeeded", None) if verified else ("unknown", "READ_BACK_DIFFERS")
            c.execute(text("UPDATE dispatch_attempt SET state = :s, error_code = :e, source_ref = :r, finished_at = now() WHERE id = :id"),
                      {"s": state, "e": code, "r": outcome["source_id"], "id": attempt_id})
            _set_intent(c, iid, "succeeded" if verified else "unknown")
        elif kind == "rejected":  # confirmed: the target refused and wrote nothing
            c.execute(text("UPDATE dispatch_attempt SET state = 'failed', error_code = :e, finished_at = now() WHERE id = :id"), {"e": outcome["code"], "id": attempt_id})
            _set_intent(c, iid, "failed")
        else:  # unknown: never retried automatically
            c.execute(text("""UPDATE dispatch_attempt SET state = 'unknown', error_code = 'ACKNOWLEDGEMENT_LOST', finished_at = now(),
                              detail = 'No acknowledgement was received. The target may or may not hold the note; reconcile before any further dispatch.'
                              WHERE id = :id"""), {"id": attempt_id})
            _set_intent(c, iid, "unknown")
        _job_audit(c, org, f"publication.dispatch.{kind}", iid, "success" if kind == "ack" else "failure", {"attempt": str(attempt_id)})


def run_dispatch(attempt_id, job_id, fence):
    started = begin_send(attempt_id, job_id, fence)
    if started is None:
        return {"sent": False}
    intent, key = started
    try:
        res = TARGET.publish(engine.begin, key, intent["payload"])
        outcome = {"kind": "ack", "source_id": res["source_id"]}
    except TargetRejected as e:
        outcome = {"kind": "rejected", "code": e.code}
    except Exception:  # timeout, reset, lost acknowledgement or anything after the request left: the result is UNKNOWN
        outcome = {"kind": "unknown"}
    finish_send(attempt_id, job_id, fence, outcome)
    return {"sent": True, "outcome": outcome["kind"]}


@jobs.handler("publication_dispatch")
def handle_dispatch(conn, job):
    # Never raise after a send: a raised exception would let the job queue retry, which could resend.
    return run_dispatch(job["input_ref"]["attempt_id"], job["id"], job["fence"])


# ------------------------------------------------------------------ API
def _read(ctx):
    if not ctx.can_org("publication.read"):
        raise ApiError(403, "FORBIDDEN", "Publications need organization-wide publication access.", capability="publication.read", scope="organization")


def _view(c, row):
    approvals = c.execute(text("""SELECT a.*, p.display_name AS approved_by_name, r.display_name AS revoked_by_name FROM publication_approval a
        JOIN principal p ON p.id = a.approved_by LEFT JOIN principal r ON r.id = a.revoked_by WHERE a.intent_id = :i ORDER BY a.approved_at"""),
                          {"i": row["id"]}).mappings().all()
    live = next((a for a in approvals if a["revoked_at"] is None), None)
    out = jsonable({k: v for k, v in row.items() if k not in ("live_credential_ref",)})
    out["effect_key"] = effect_key(row)
    out["approval"] = None
    if live:
        out["approval"] = jsonable(live) | {"state": "expired" if live["expires_at"] <= utcnow() else "valid"}
    out["approvals"] = [jsonable(a) for a in approvals]
    return out


@router.get("/publication/intents")
def list_intents(ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as c:
        rows = c.execute(text("""SELECT pi.*, ic.name AS connection_name, i.title AS intervention_title, p.display_name AS requested_by_name,
                   (SELECT a.expires_at FROM publication_approval a WHERE a.intent_id = pi.id AND a.revoked_at IS NULL) AS approval_expires_at,
                   (SELECT d.state FROM dispatch_attempt d WHERE d.intent_id = pi.id ORDER BY d.created_at DESC LIMIT 1) AS last_attempt
            FROM publication_intent pi JOIN integration_connection ic ON ic.id = pi.connection_id JOIN intervention i ON i.id = pi.intervention_id
            JOIN principal p ON p.id = pi.requested_by WHERE pi.org_id = :o ORDER BY pi.created_at DESC"""), {"o": ctx.org_id}).mappings().all()
        options = {"interventions": [], "connections": []}
        if ctx.can_org("publication.request"):
            options["interventions"] = [dict(r) for r in c.execute(text("""SELECT i.id::text AS id, i.title, o.name AS offering FROM intervention i
                JOIN offering o ON o.id = i.offering_id WHERE i.org_id = :o AND i.status <> 'cancelled' ORDER BY i.created_at DESC LIMIT 50"""), {"o": ctx.org_id}).mappings()]
            options["connections"] = [dict(r) for r in c.execute(text("""SELECT id::text AS id, name, table_name FROM integration_connection
                WHERE org_id = :o AND provider = 'scripted' AND enabled ORDER BY name"""), {"o": ctx.org_id}).mappings()]
    return {"enabled": enabled(), "policy_version": POLICY, "action": "add_work_note", "adapter": "synthetic",
            "items": [jsonable(r) for r in rows], "options": options,
            "can_request": ctx.can_org("publication.request"), "can_approve": ctx.can_org("publication.approve")}


@router.post("/publication/intents", status_code=201)
def create_intent(body: dict = Body(...), ctx=CurrentCtx):
    _require_enabled()
    ctx.require_org("publication.request")
    note = (body.get("note") or "").strip()
    if not 10 <= len(note) <= MAX_NOTE:
        raise ApiError(422, "NOTE_INVALID", f"Write the note to publish (10 to {MAX_NOTE} characters).", field="note")
    if note[:1] in ("=", "+", "-", "@"):
        raise ApiError(422, "FORMULA_LIKE_VALUE", "The note cannot start with a formula character.", field="note")
    target = (body.get("target_id") or "").strip()
    with engine.begin() as c:
        try:
            iv = c.execute(text("SELECT id, title FROM intervention WHERE id = :i AND org_id = :o"), {"i": str(uuid.UUID(str(body.get("intervention_id")))), "o": ctx.org_id}).mappings().one_or_none()
            conn = c.execute(text("""SELECT ic.*, sc.namespace FROM integration_connection ic JOIN source_connection sc ON sc.id = ic.source_connection_id
                WHERE ic.id = :i AND ic.org_id = :o"""), {"i": str(uuid.UUID(str(body.get("connection_id")))), "o": ctx.org_id}).mappings().one_or_none()
        except ValueError:
            iv = conn = None
        if iv is None:
            raise ApiError(422, "UNKNOWN_INTERVENTION", "Choose an intervention of this organization.", field="intervention_id")
        if conn is None:
            raise ApiError(422, "UNKNOWN_CONNECTION", "Choose a connection of this organization.", field="connection_id")
        if conn["provider"] != "scripted":
            raise ApiError(422, "LIVE_WRITE_NOT_AUTHORIZED", "Only the synthetic target is enabled. Live source write-back is not authorized.", field="connection_id")
        rtype = {"incident": "incident", "sn_customerservice_case": "case"}[conn["table_name"]]
        if not c.execute(text("SELECT 1 FROM source_record WHERE org_id = :o AND namespace = :ns AND record_type = :rt AND source_id = :s"),
                         {"o": ctx.org_id, "ns": conn["namespace"], "rt": rtype, "s": target}).first():
            raise ApiError(422, "UNKNOWN_TARGET", "The target must be an existing work item read through this connection.", field="target_id")
        payload = {"action": "add_work_note", "target": {"table": conn["table_name"], "number": target}, "text": note,
                   "reference": {"intervention_id": str(iv["id"]), "intervention_title": iv["title"]}}
        iid = str(uuid.uuid4())
        c.execute(text("""INSERT INTO publication_intent(id, org_id, intervention_id, connection_id, target_id, action, payload, canonical_payload_hash,
                             credential_ref, connection_version, requested_by)
                          VALUES (:id, :o, :iv, :c, :t, 'add_work_note', CAST(:p AS jsonb), :h, :cr, :cv, :by)"""),
                  {"id": iid, "o": ctx.org_id, "iv": str(iv["id"]), "c": str(conn["id"]), "t": target, "p": canonical(payload), "h": digest(payload),
                   "cr": conn["credential_ref"] or "synthetic:none", "cv": conn["version"], "by": ctx.principal_id})
        audit(c, ctx, "publication.intent.create", "publication_intent", iid, after={"target": target, "hash": digest(payload), "connection": str(conn["id"])})
    return {"id": iid, "canonical_payload_hash": digest(payload)}


@router.get("/publication/intents/{iid}")
def get_intent(iid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as c:
        row = _intent(c, ctx.org_id, iid)
        out = _view(c, row)
        out["requested_by_name"] = c.execute(text("SELECT display_name FROM principal WHERE id = :p"), {"p": row["requested_by"]}).scalar_one()
    out["enabled"] = enabled()
    out["can_approve"] = ctx.can_org("publication.approve") and str(row["requested_by"]) != ctx.principal_id
    out["can_request"] = ctx.can_org("publication.request")
    out["can_dispatch"] = out["can_request"] and not (out["approval"] and out["approval"]["approved_by"] == ctx.principal_id)
    return out


@router.post("/publication/intents/{iid}/approvals", status_code=201)
def approve(iid: str, body: dict = Body(...), ctx=CurrentCtx):
    _require_enabled()
    ctx.require_org("publication.approve")
    hours = body.get("expires_in_hours", 24)
    if not isinstance(hours, int) or not 1 <= hours <= MAX_APPROVAL_HOURS:
        raise ApiError(422, "INVALID_EXPIRY", f"Approval expiry must be 1 to {MAX_APPROVAL_HOURS} hours.", field="expires_in_hours")
    with engine.begin() as c:
        row = _intent(c, ctx.org_id, iid, lock=True)
        if str(row["requested_by"]) == ctx.principal_id:
            raise ApiError(403, "SELF_APPROVAL", "The person who requested a publication cannot approve it.")
        if row["status"] != "awaiting_approval":
            raise ApiError(409, "INVALID_STATE", f"This publication is {row['status']}; it cannot be approved now.", status=row["status"])
        if body.get("intent_version") != row["version"]:
            raise ApiError(409, "STALE_VERSION", "The publication changed since you reviewed it.", current_version=row["version"])
        if body.get("payload_hash") != row["canonical_payload_hash"] or digest(row["payload"]) != row["canonical_payload_hash"]:
            raise ApiError(422, "CONTENT_MISMATCH", "The approved content does not match the exact payload under review.")
        if body.get("target_id") != row["target_id"]:
            raise ApiError(422, "TARGET_MISMATCH", "The approved target does not match the publication target.")
        if row["provider"] != "scripted":
            raise ApiError(422, "LIVE_WRITE_NOT_AUTHORIZED", "Only the synthetic target is enabled.")
        aid = str(uuid.uuid4())
        c.execute(text("""INSERT INTO publication_approval(id, org_id, intent_id, intent_version, payload_hash, target_id, credential_ref, connection_version,
                             policy_version, approved_by, expires_at)
                          VALUES (:id, :o, :i, :v, :h, :t, :cr, :cv, :pv, :by, now() + make_interval(hours => :hr))"""),
                  {"id": aid, "o": ctx.org_id, "i": iid, "v": row["version"], "h": row["canonical_payload_hash"], "t": row["target_id"],
                   "cr": row["live_credential_ref"] or "synthetic:none", "cv": row["live_connection_version"], "pv": POLICY, "by": ctx.principal_id, "hr": hours})
        _set_intent(c, iid, "approved")
        audit(c, ctx, "publication.approve", "publication_intent", iid, after={"approval": aid, "hash": row["canonical_payload_hash"], "expires_in_hours": hours, "policy": POLICY})
    return {"approval_id": aid}


@router.post("/publication/intents/{iid}/revoke")
def revoke(iid: str, body: dict = Body(default={}), ctx=CurrentCtx):
    # Revocation is always allowed (also while the feature is disabled): it can only stop a send.
    if not (ctx.can_org("publication.approve") or ctx.can_org("publication.request")):
        raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability="publication.approve")
    reason = (body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Give a reason for the revocation.", field="reason")
    with engine.begin() as c:
        row = _intent(c, ctx.org_id, iid, lock=True)
        live = _live_approval(c, iid)
        if row["status"] in ("succeeded", "revoked") or (live is None and row["status"] != "awaiting_approval"):
            raise ApiError(409, "INVALID_STATE", f"This publication is {row['status']}; there is nothing to revoke.", status=row["status"])
        if live:
            c.execute(text("UPDATE publication_approval SET revoked_at = now(), revoked_by = :by, revoke_reason = :r WHERE id = :id"),
                      {"by": ctx.principal_id, "r": reason[:300], "id": live["id"]})
        if row["status"] in ("awaiting_approval", "approved", "dispatching", "failed"):
            _set_intent(c, iid, "revoked")
        audit(c, ctx, "publication.revoke", "publication_intent", iid, after={"approval": str(live["id"]) if live else None, "reason": reason[:300]})
    return {"id": iid, "status": "revoked" if row["status"] != "unknown" else "unknown"}


@router.post("/publication/intents/{iid}/dispatch", status_code=202)
def dispatch(iid: str, body: dict = Body(default={}), idempotency_key: str | None = Header(default=None), ctx=CurrentCtx):
    _require_enabled()
    ctx.require_org("publication.request")
    if not idempotency_key or len(idempotency_key) > 120:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "An Idempotency-Key header is required.")
    with engine.begin() as c:
        prior = c.execute(text("SELECT id, intent_id FROM dispatch_attempt WHERE org_id = :o AND idempotency_key = :k"),
                          {"o": ctx.org_id, "k": idempotency_key}).mappings().one_or_none()
        if prior:
            if str(prior["intent_id"]) != iid:
                raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different request.")
            return {"attempt_id": str(prior["id"]), "replayed": True}
        row = _intent(c, ctx.org_id, iid, lock=True)
        if row["status"] == "succeeded":
            raise ApiError(409, "ALREADY_PUBLISHED", "This publication is verified at the target. It cannot be sent again.")
        if row["status"] in ("unknown", "dispatching"):
            raise ApiError(409, "RECONCILIATION_REQUIRED" if row["status"] == "unknown" else "DISPATCH_IN_PROGRESS",
                           "The previous attempt's result is unknown. Reconcile it before any further dispatch." if row["status"] == "unknown"
                           else "A dispatch for this publication is already in progress.")
        if body.get("intent_version") != row["version"]:
            raise ApiError(409, "STALE_VERSION", "The publication changed since you reviewed it.", current_version=row["version"])
        approval = _live_approval(c, iid)
        code = problems(c, row, approval, ctx.principal_id)
        if code:
            audit(c, ctx, "publication.dispatch.denied", "publication_intent", iid, result="denied", after={"code": code})
            raise ApiError(409 if code not in ("APPROVER_CANNOT_DISPATCH", "DISPATCHER_NO_LONGER_AUTHORIZED") else 403, code,
                           "Dispatch prevented: " + code.replace("_", " ").lower() + ".")
        aid = str(uuid.uuid4())
        c.execute(text("""INSERT INTO dispatch_attempt(id, org_id, intent_id, approval_id, stable_effect_key, requested_by, idempotency_key)
                          VALUES (:id, :o, :i, :a, :k, :by, :ik)"""),
                  {"id": aid, "o": ctx.org_id, "i": iid, "a": str(approval["id"]), "k": effect_key(row), "by": ctx.principal_id, "ik": idempotency_key})
        job = jobs.enqueue(c, ctx.org_id, "publication_dispatch", {"attempt_id": aid}, ctx.principal_id, max_attempts=2)
        c.execute(text("UPDATE dispatch_attempt SET job_id = :j WHERE id = :id"), {"j": job, "id": aid})
        _set_intent(c, iid, "dispatching")
        audit(c, ctx, "publication.dispatch.request", "publication_intent", iid, after={"attempt": aid, "approval": str(approval["id"]), "effect_key": effect_key(row)})
    return {"attempt_id": aid, "replayed": False}


@router.get("/publication/intents/{iid}/attempts")
def attempts(iid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as c:
        _intent(c, ctx.org_id, iid)
        rows = c.execute(text("""SELECT d.id, d.state, d.error_code, d.detail, d.source_ref, d.stable_effect_key, d.fence, d.created_at, d.sent_at, d.finished_at,
                   d.approval_id, p.display_name AS requested_by_name FROM dispatch_attempt d JOIN principal p ON p.id = d.requested_by
            WHERE d.intent_id = :i ORDER BY d.created_at"""), {"i": iid}).mappings().all()
        receipts = c.execute(text("""SELECT r.attempt_id, r.method, r.outcome, r.source_id, r.observed_digest, r.expected_digest, r.note, r.verified_at,
                   p.display_name AS verified_by_name FROM reconciliation_receipt r LEFT JOIN principal p ON p.id = r.verified_by
            WHERE r.intent_id = :i ORDER BY r.verified_at"""), {"i": iid}).mappings().all()
    return {"attempts": [jsonable(r) for r in rows], "receipts": [jsonable(r) for r in receipts]}


@router.post("/publication/intents/{iid}/reconcile")
def reconcile(iid: str, body: dict = Body(...), ctx=CurrentCtx):
    _require_enabled()
    method = body.get("method")
    if method not in ("read_back", "manual"):
        raise ApiError(422, "INVALID_METHOD", "method must be read_back or manual.")
    # A manual finding is recorded by an approver (independent human); read-back by a requester or approver.
    ctx.require_org("publication.approve" if method == "manual" else "publication.request")
    with engine.begin() as c:
        row = _intent(c, ctx.org_id, iid, lock=True)
        a = c.execute(text("SELECT * FROM dispatch_attempt WHERE intent_id = :i AND state = 'unknown' FOR UPDATE"), {"i": iid}).mappings().one_or_none()
        if row["status"] != "unknown" or a is None:
            raise ApiError(409, "NOTHING_TO_RECONCILE", "Only a publication whose result is unknown needs reconciliation.", status=row["status"])
        if method == "read_back":
            back = TARGET.read_back(c, a["stable_effect_key"])
            outcome = "absent" if back is None else ("verified" if back["digest"] == row["canonical_payload_hash"] else "mismatch")
            sid, observed, note = (back or {}).get("source_id"), (back or {}).get("digest"), None
        else:
            if str(row["requested_by"]) == ctx.principal_id:
                raise ApiError(403, "SELF_RECONCILIATION", "A manual reconciliation must be recorded by an approver other than the requester.")
            outcome = body.get("outcome")
            note = (body.get("note") or "").strip()
            if outcome not in ("verified", "absent") or len(note) < 10:
                raise ApiError(422, "MANUAL_EVIDENCE_REQUIRED", "Record what was checked at the target (outcome verified or absent, and a note).")
            sid, observed = (body.get("source_id") or None), None
        c.execute(text("""INSERT INTO reconciliation_receipt(id, org_id, intent_id, attempt_id, method, outcome, source_id, observed_digest, expected_digest, note, verified_by)
                          VALUES (:id, :o, :i, :a, :m, :oc, :sid, :od, :ed, :n, :by)"""),
                  {"id": str(uuid.uuid4()), "o": ctx.org_id, "i": iid, "a": str(a["id"]), "m": method, "oc": outcome, "sid": sid, "od": observed,
                   "ed": row["canonical_payload_hash"], "n": note, "by": ctx.principal_id})
        if outcome == "verified":
            c.execute(text("UPDATE dispatch_attempt SET state = 'succeeded', source_ref = coalesce(:s, source_ref) WHERE id = :id"), {"s": sid, "id": a["id"]})
            status = "succeeded"
        elif outcome == "absent":  # confirmed not written: a new authorized dispatch may follow (same effect key)
            c.execute(text("UPDATE dispatch_attempt SET state = 'failed', error_code = 'CONFIRMED_ABSENT' WHERE id = :id"), {"id": a["id"]})
            status = "approved" if _live_approval(c, iid) else "revoked"
        else:  # the target holds different content under this effect key: stays unknown for manual handling
            status = "unknown"
        _set_intent(c, iid, status)
        audit(c, ctx, "publication.reconcile", "publication_intent", iid, after={"method": method, "outcome": outcome, "attempt": str(a["id"])})
    return {"outcome": outcome, "status": status}
