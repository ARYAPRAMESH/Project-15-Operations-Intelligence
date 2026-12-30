"""P10 Governed Automation: one governed publication flow (BR-025, VA-15).

The single bounded action is `add_work_note`: publish a reviewed note about an intervention to one
source work item through an approved connection. The whole capability is DISABLED unless the
deployment sets P15_PUBLICATION_ENABLED=1, and the only target adapter is SYNTHETIC: a connection
whose provider is not `scripted` is refused (live external write-back is not authorized).

Invariant: a single approved effect is attributable and repeat dispatch remains safe.
- Approval binds intent version, canonical payload hash, target, the exact target observation reviewed,
  credential identity, connection version, policy version and expiry; it is given by a second person.
- Eligibility (intervention not cancelled, target read by this connection and in the intervention's offering,
  source observed recently and unchanged) is checked at creation, approval, dispatch and at the send.
- Dispatch has two phases (P10-FIND-001):
    1. begin_send: under the job fence, revalidate and durably mark the attempt `sending`.
    2. send: in ONE transaction that holds the job row and the intent row, revalidate again, then hand the request
       to the target (the dispatch commitment boundary), then record the outcome. A revocation, disablement,
       expiry or lease change that commits before the boundary stops the send with nothing written; one that
       arrives after it waits for the send to finish and is then reported as unable to recall it.
- The effect key is derived from the intent and payload; the target stores it, so a resend can never create a
  second effect. An acknowledgement is followed by read-back; only matching read-back is `succeeded`.
- Anything that may have reached the target without a matching read-back is UNKNOWN and is never retried:
  dispatch is refused until reconciliation. Abandoned attempts are settled (P10-FIND-002): never-started ones are
  recorded as not sent, possibly-sent ones as unknown.
- Reconciliation (P10-FIND-003): machine read-back decides whenever the target can be read back. A human
  attestation is accepted only when it cannot, only from someone who neither requested nor dispatched, and it is
  stored and shown as an attestation, never as machine-verified evidence.
"""
import hashlib
import json
import os
import uuid
from datetime import timedelta

from fastapi import APIRouter, Body, Header
from sqlalchemy import text

from app import jobs
from app.core import ApiError, CurrentCtx, audit, jsonable, not_found, principal_holds_org_capability, utcnow
from app.db import engine
from app.modules.integrations import _health

router = APIRouter(prefix="/api/v1", tags=["publication"])

POLICY = "publication-v1"          # reviewed publication policy version bound into every approval
MAX_APPROVAL_HOURS = 72
MAX_NOTE = 1000
INELIGIBLE_INTERVENTION = ("cancelled",)   # the same rule the request form applies
TABLE_TYPE = {"incident": "incident", "sn_customerservice_case": "case"}


def enabled():
    return os.getenv("P15_PUBLICATION_ENABLED") == "1"


def _require_enabled():
    if not enabled():
        raise ApiError(409, "PUBLICATION_DISABLED", "Governed publication is disabled in this deployment. Nothing can be sent to a source system.")


# ------------------------------------------------------------------ synthetic target (the only adapter)
class AckLost(Exception):
    """The request may have reached the target, but no acknowledgement came back."""


class ReadBackUnavailable(Exception):
    """The target cannot be read back right now; its content cannot be established by machine."""


class NotOwner(Exception):
    """A job named an attempt that does not name it back: it may not drive that attempt."""


class TargetRejected(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


# test and demo hook: None | "drop_ack" | "lost_before_write" | "reject" | "read_back_unavailable"
FAULT = {"mode": None}


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(payload):
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


class SyntheticTarget:
    """Stand-in for a source system's write API with a client-supplied correlation (effect) key.
    Writing the same effect key twice stores one record: the target is idempotent by effect key.
    It commits on its own connection, as a remote system would."""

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
        if FAULT["mode"] == "read_back_unavailable":
            raise ReadBackUnavailable()
        row = conn.execute(text("SELECT source_id, digest FROM synthetic_publication_sink WHERE effect_key = :k"), {"k": effect_key}).one_or_none()
        return {"source_id": row[0], "digest": row[1]} if row else None


TARGET = SyntheticTarget()


# ------------------------------------------------------------------ shared checks
def _intent(c, org_id, iid, lock=False):
    try:
        uuid.UUID(str(iid))
    except ValueError:
        raise not_found("publication intent")
    row = c.execute(text(f"""SELECT pi.*, ic.provider, ic.enabled AS connection_enabled, ic.version AS live_connection_version,
               ic.credential_ref AS live_credential_ref, ic.name AS connection_name, i.title AS intervention_title,
               i.status AS intervention_status, i.offering_id AS intervention_offering_id
        FROM publication_intent pi JOIN integration_connection ic ON ic.id = pi.connection_id JOIN intervention i ON i.id = pi.intervention_id
        WHERE pi.id = :id AND pi.org_id = :o {"FOR UPDATE OF pi" if lock else ""}"""), {"id": str(iid), "o": org_id}).mappings().one_or_none()
    if row is None:
        raise not_found("publication intent")
    return row


def _live_approval(c, iid):
    return c.execute(text("SELECT * FROM publication_approval WHERE intent_id = :i AND revoked_at IS NULL"), {"i": iid}).mappings().one_or_none()


def effect_key(intent):
    return hashlib.sha256(f"p15-publication:{intent['org_id']}:{intent['id']}:{intent['canonical_payload_hash']}".encode()).hexdigest()


def source_problem(c, org_id, connection_id, connection_enabled):
    """P10-FIND-004 freshness: the connection must have observed the source recently and successfully.
    Reuses the P09 health definition and the organization's freshness_hours policy, applied to how long ago this
    connection last synced successfully (owner decision P10-Q1). Fails closed."""
    h = _health(c, org_id, {"id": connection_id, "enabled": connection_enabled})
    if h["state"] == "disabled":
        return "CONNECTION_DISABLED"
    if h["state"] in ("never_synced", "blocked", "failed"):
        return "SOURCE_UNHEALTHY"
    last = c.execute(text("SELECT max(finished_at) FROM sync_job WHERE connection_id = :c AND state = 'succeeded'"), {"c": connection_id}).scalar_one()
    if last is None or utcnow() - last > timedelta(hours=h["freshness_threshold_hours"]):
        return "SOURCE_STALE"
    return None


def target_problem(c, org_id, connection_id, target_record_id, intervention_offering_id, bound_observation=None, bound_version=None):
    """P10-FIND-004 eligibility: the target record must have been read by THIS connection (its version is covered by
    the connection's committed watermark, in the connection's namespace and table), belong to the intervention's
    offering, and still be the exact observation that was reviewed."""
    rec = c.execute(text("""SELECT r.offering_id, r.current_observation_id, r.provider_version, r.namespace, r.record_type,
               sc.namespace AS connection_namespace, ic.table_name, w.updated_at AS watermark
        FROM source_record r JOIN integration_connection ic ON ic.id = :c AND ic.org_id = r.org_id
        JOIN source_connection sc ON sc.id = ic.source_connection_id LEFT JOIN source_watermark w ON w.connection_id = ic.id
        WHERE r.id = :r AND r.org_id = :o"""), {"c": connection_id, "r": target_record_id, "o": org_id}).mappings().one_or_none()
    if rec is None or rec["namespace"] != rec["connection_namespace"] or rec["record_type"] != TABLE_TYPE.get(rec["table_name"]):
        return "UNKNOWN_TARGET"
    if bound_observation is not None and (str(rec["current_observation_id"]) != str(bound_observation) or rec["provider_version"] != bound_version):
        return "SOURCE_CHANGED"
    if rec["watermark"] is None or rec["provider_version"] > rec["watermark"]:
        return "TARGET_NOT_READ_BY_CONNECTION"
    if str(rec["offering_id"]) != str(intervention_offering_id):
        return "TARGET_OUTSIDE_INTERVENTION_OFFERING"
    return None


def eligibility(c, intent):
    if intent["intervention_status"] in INELIGIBLE_INTERVENTION:
        return "INTERVENTION_INELIGIBLE"
    if intent["provider"] != "scripted":
        return "LIVE_WRITE_NOT_AUTHORIZED"
    return (target_problem(c, intent["org_id"], intent["connection_id"], intent["target_record_id"], intent["intervention_offering_id"],
                           intent["target_observation_id"], intent["target_provider_version"])
            or source_problem(c, intent["org_id"], intent["connection_id"], intent["connection_enabled"]))


def problems(c, intent, approval, dispatcher_id):
    """Why this intent may not be sent now (None if it may). Used at request time, in begin_send and at the boundary."""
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
    if str(approval["target_observation_id"]) != str(intent["target_observation_id"]):
        return "SOURCE_CHANGED"
    if intent["provider"] != "scripted":
        return "LIVE_WRITE_NOT_AUTHORIZED"
    if not intent["connection_enabled"]:
        return "CONNECTION_DISABLED"
    if (intent["live_credential_ref"] or "synthetic:none") != approval["credential_ref"] or approval["credential_ref"] != intent["credential_ref"]:
        return "CREDENTIAL_CHANGED"
    if intent["live_connection_version"] != approval["connection_version"] or approval["connection_version"] != intent["connection_version"]:
        return "CONNECTION_CHANGED"
    if str(approval["approved_by"]) == str(dispatcher_id):
        return "APPROVER_CANNOT_DISPATCH"
    if not principal_holds_org_capability(c, intent["org_id"], approval["approved_by"], "publication.approve"):
        return "APPROVER_NO_LONGER_AUTHORIZED"
    if not principal_holds_org_capability(c, intent["org_id"], dispatcher_id, "publication.request"):
        return "DISPATCHER_NO_LONGER_AUTHORIZED"
    return eligibility(c, intent)


def _set_intent(c, iid, status):
    c.execute(text("UPDATE publication_intent SET status = :s, updated_at = now() WHERE id = :i"), {"s": status, "i": iid})


def _after_unsent(c, iid, approval_id):
    """Status of an intent whose latest attempt is confirmed NOT sent."""
    return "approved" if _live_approval(c, iid) is not None else "revoked"


def _job_audit(c, org_id, action, iid, result, after):
    c.execute(text("""INSERT INTO audit_event(org_id, actor_kind, action, target_type, target_id, result, after_ref)
                      VALUES (:o, 'job', :a, 'publication_intent', :t, :r, CAST(:af AS jsonb))"""),
              {"o": org_id, "a": action, "t": str(iid), "r": result, "af": json.dumps(after, default=str)})


# ------------------------------------------------------------------ abandoned attempts (P10-FIND-002)
# A dispatch job the generic queue will never run again: it failed, or its final lease expired.
_ABANDONED = """(jb.state IN ('failed','succeeded') OR (jb.state = 'running' AND jb.lease_until < now() AND jb.attempt >= jb.max_attempts)
                 OR (jb.state = 'queued' AND jb.attempt >= jb.max_attempts))"""


def _settle(c, a, reason):
    if a["state"] == "queued":  # begin_send never committed: nothing can have been handed to the target
        c.execute(text("""UPDATE dispatch_attempt SET state = 'blocked', error_code = 'WORKER_LOST_BEFORE_SEND', finished_at = now(),
                          detail = 'The worker stopped before the send started. Nothing was sent.' WHERE id = :id"""), {"id": a["id"]})
        _set_intent(c, a["intent_id"], _after_unsent(c, a["intent_id"], a["approval_id"]))
        code = "WORKER_LOST_BEFORE_SEND"
    else:  # sending: the request may have reached the target
        c.execute(text("""UPDATE dispatch_attempt SET state = 'unknown', error_code = 'WORKER_LOST_AFTER_SEND_START', finished_at = now(),
                          detail = 'The worker stopped after the send started. The target may hold the note; reconcile before any further dispatch.'
                          WHERE id = :id"""), {"id": a["id"]})
        _set_intent(c, a["intent_id"], "unknown")
        code = "WORKER_LOST_AFTER_SEND_START"
    # fence the job so a worker that comes back late can no longer act on it
    c.execute(text("""UPDATE job SET state = 'failed', fence = fence + 1, lease_until = NULL, finished_at = coalesce(finished_at, now()),
                      error = coalesce(error, :e) WHERE id = :j AND state IN ('queued','running')"""), {"j": a["job_id"], "e": reason})
    _job_audit(c, a["org_id"], "publication.dispatch.settled", a["intent_id"], "failure", {"attempt": str(a["id"]), "code": code, "reason": reason})


def settle_abandoned(c, org_id, iid=None):
    rows = c.execute(text(f"""SELECT d.* FROM dispatch_attempt d JOIN job jb ON jb.id = d.job_id
        WHERE d.org_id = :o AND d.state IN ('queued','sending') AND {_ABANDONED} {"AND d.intent_id = :i" if iid else ""}
        FOR UPDATE OF jb, d SKIP LOCKED"""), {"o": org_id, "i": str(iid) if iid else None}).mappings().all()
    for a in rows:
        _settle(c, a, "ABANDONED")


def settle_attempt(attempt_id, reason):
    """Called by the worker when its final permitted attempt fails."""
    with engine.begin() as c:
        a = c.execute(text("SELECT * FROM dispatch_attempt WHERE id = :id FOR UPDATE"), {"id": attempt_id}).mappings().one_or_none()
        if a is not None and a["state"] in ("queued", "sending"):
            _settle(c, a, reason)


# ------------------------------------------------------------------ worker
def _fenced(c, job_id, fence):
    cur = c.execute(text("SELECT fence, state FROM job WHERE id = :id FOR UPDATE"), {"id": job_id}).mappings().one()
    if cur["fence"] != fence or cur["state"] != "running":
        raise jobs.StaleFence(f"job {job_id} fence {fence} is no longer current")


def _owned_attempt(c, attempt_id, job_id):
    a = c.execute(text("SELECT * FROM dispatch_attempt WHERE id = :id FOR UPDATE"), {"id": attempt_id}).mappings().one_or_none()
    if a is None or str(a["job_id"]) != str(job_id):
        return None  # a job may only drive the attempt that names it
    return a


def _block(c, a, fence, code, detail):
    c.execute(text("UPDATE dispatch_attempt SET state = 'blocked', fence = :f, error_code = :e, detail = :d, finished_at = now() WHERE id = :id"),
              {"f": fence, "e": code, "d": detail, "id": a["id"]})
    _set_intent(c, a["intent_id"], _after_unsent(c, a["intent_id"], a["approval_id"]))
    _job_audit(c, a["org_id"], "publication.dispatch.blocked", a["intent_id"], "denied", {"attempt": str(a["id"]), "code": code})


def _check(c, a, intent):
    live = _live_approval(c, intent["id"])
    # The approval this attempt was requested under must still be the live one (not revoked, not replaced).
    if live is None or str(live["id"]) != str(a["approval_id"]):
        return "APPROVAL_REVOKED"
    return problems(c, intent, live, a["requested_by"])


def begin_send(attempt_id, job_id, fence):
    """Phase 1, under the fence: revalidate and durably mark the attempt `sending`, or settle it.
    Returns True when phase 2 may run."""
    with engine.begin() as c:
        _fenced(c, job_id, fence)
        a = _owned_attempt(c, attempt_id, job_id)
        if a is None:
            raise NotOwner(attempt_id)
        intent = _intent(c, a["org_id"], a["intent_id"], lock=True)
        if a["state"] == "sending":
            # An earlier owner may have sent before losing its lease: never resend; require reconciliation.
            c.execute(text("""UPDATE dispatch_attempt SET state = 'unknown', fence = :f, error_code = 'WORKER_LEASE_LOST', finished_at = now(),
                              detail = 'A previous worker lost its lease after starting to send. The result is unknown and needs reconciliation.'
                              WHERE id = :id"""), {"f": fence, "id": attempt_id})
            _set_intent(c, intent["id"], "unknown")
            _job_audit(c, a["org_id"], "publication.dispatch.unknown", intent["id"], "failure", {"attempt": str(attempt_id), "code": "WORKER_LEASE_LOST"})
            return False
        if a["state"] != "queued":
            return False
        code = _check(c, a, intent)
        if code:
            _block(c, a, fence, code, "Blocked before sending. Nothing was sent.")
            return False
        c.execute(text("UPDATE dispatch_attempt SET state = 'sending', fence = :f, sent_at = now() WHERE id = :id"), {"f": fence, "id": attempt_id})
        _job_audit(c, a["org_id"], "publication.dispatch.send", intent["id"], "success", {"attempt": str(attempt_id), "effect_key": a["stable_effect_key"]})
        return True


def finish_send(c, a, intent, outcome):
    """Record the target's answer inside the send transaction. Returns the attempt's final state."""
    iid, org, expected = a["intent_id"], a["org_id"], intent["canonical_payload_hash"]
    kind = outcome["kind"]
    if kind == "ack":
        try:
            back = TARGET.read_back(c, a["stable_effect_key"])  # acknowledgement, then read-back: only read-back proves the effect
        except ReadBackUnavailable:
            back = "unavailable"
        if back == "unavailable":
            state, code, oc, sid, od = "unknown", "READ_BACK_UNAVAILABLE", None, outcome["source_id"], None
        else:
            oc = "verified" if back is not None and back["digest"] == expected else ("mismatch" if back else "absent")
            state, code = ("succeeded", None) if oc == "verified" else ("unknown", "READ_BACK_DIFFERS")
            sid, od = (back or {}).get("source_id") or outcome["source_id"], (back or {}).get("digest")
        if oc:
            c.execute(text("""INSERT INTO reconciliation_receipt(id, org_id, intent_id, attempt_id, method, outcome, target_id, effect_key, source_id, observed_digest, expected_digest)
                              VALUES (:id, :o, :i, :a, 'read_back', :oc, :t, :k, :sid, :od, :ed)"""),
                      {"id": str(uuid.uuid4()), "o": org, "i": iid, "a": a["id"], "oc": oc, "t": intent["target_id"], "k": a["stable_effect_key"],
                       "sid": sid, "od": od, "ed": expected})
        detail = None if state == "succeeded" else ("The target acknowledged, but the note could not be read back to confirm it."
                                                    if code == "READ_BACK_UNAVAILABLE" else "The target acknowledged, but read-back did not show the approved content.")
        c.execute(text("UPDATE dispatch_attempt SET state = :s, error_code = :e, detail = :d, source_ref = :r, finished_at = now() WHERE id = :id"),
                  {"s": state, "e": code, "d": detail, "r": outcome["source_id"], "id": a["id"]})
        _set_intent(c, iid, "succeeded" if state == "succeeded" else "unknown")
    elif kind == "rejected":  # confirmed: the target refused and wrote nothing
        state, code = "failed", outcome["code"]
        c.execute(text("UPDATE dispatch_attempt SET state = 'failed', error_code = :e, finished_at = now() WHERE id = :id"), {"e": code, "id": a["id"]})
        _set_intent(c, iid, "failed")
    else:  # unknown: never retried automatically
        state, code = "unknown", "ACKNOWLEDGEMENT_LOST"
        c.execute(text("""UPDATE dispatch_attempt SET state = 'unknown', error_code = 'ACKNOWLEDGEMENT_LOST', finished_at = now(),
                          detail = 'No acknowledgement was received. The target may or may not hold the note; reconcile before any further dispatch.'
                          WHERE id = :id"""), {"id": a["id"]})
        _set_intent(c, iid, "unknown")
    action = {"succeeded": "verified", "unknown": "unknown", "failed": "failed"}[state]   # audit names the final classification
    _job_audit(c, org, f"publication.dispatch.{action}", iid, "success" if state == "succeeded" else "failure",
               {"attempt": str(a["id"]), "acknowledged": kind == "ack", "code": code})
    return state, code


def send(attempt_id, job_id, fence):
    """Phase 2: the dispatch commitment boundary. One transaction holds the job row (no other worker can claim it)
    and the intent row (revocation waits), revalidates, hands the request to the target, and records the outcome.
    If anything fails after the request was handed over, the transaction rolls back and the attempt stays `sending`,
    which the next owner or the settlement turns into `unknown`, never into a resend."""
    with engine.begin() as c:
        _fenced(c, job_id, fence)
        a = _owned_attempt(c, attempt_id, job_id)
        if a is None or a["state"] != "sending" or a["fence"] != fence:
            raise jobs.StaleFence(f"attempt {attempt_id} is no longer owned by fence {fence}")
        intent = _intent(c, a["org_id"], a["intent_id"], lock=True)
        code = _check(c, a, intent)
        if code:  # stopped before the boundary: nothing was handed to the target
            _block(c, a, fence, code, "Stopped at the dispatch boundary before anything was sent.")
            return {"sent": False, "state": "blocked", "code": code}
        # ---- commitment boundary: from here the request is with the target and cannot be recalled
        try:
            res = TARGET.publish(engine.begin, a["stable_effect_key"], intent["payload"])
            outcome = {"kind": "ack", "source_id": res["source_id"]}
        except TargetRejected as e:
            outcome = {"kind": "rejected", "code": e.code}
        except Exception:  # timeout, reset, lost acknowledgement: the result is UNKNOWN
            outcome = {"kind": "unknown"}
        state, code = finish_send(c, a, intent, outcome)
        return {"sent": True, "state": state, "code": code}


@jobs.handler("publication_dispatch")
def handle_dispatch(conn, job):
    aid = job["input_ref"]["attempt_id"]
    try:
        if not begin_send(aid, job["id"], job["fence"]):
            with engine.connect() as c:
                st = c.execute(text("SELECT state, error_code FROM dispatch_attempt WHERE id = :id"), {"id": aid}).mappings().one()
            return {"sent": False, "state": st["state"], "code": st["error_code"]}
        return send(aid, job["id"], job["fence"])
    except NotOwner:
        return jobs.Rejected("JOB_DOES_NOT_OWN_ATTEMPT", {"attempt_id": aid})
    except jobs.StaleFence:
        raise
    except Exception:
        # A raised error lets the queue retry: safe, because a `sending` attempt is never resent (it becomes unknown).
        # On the final permitted attempt, settle now so nothing is left queued or sending (P10-FIND-002).
        if job["attempt"] >= job["max_attempts"]:
            settle_attempt(aid, "WORKER_ERROR")
        raise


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
    with engine.begin() as c:
        settle_abandoned(c, ctx.org_id)
        rows = c.execute(text("""SELECT pi.*, ic.name AS connection_name, i.title AS intervention_title, p.display_name AS requested_by_name,
                   (SELECT a.expires_at FROM publication_approval a WHERE a.intent_id = pi.id AND a.revoked_at IS NULL) AS approval_expires_at,
                   (SELECT d.state FROM dispatch_attempt d WHERE d.intent_id = pi.id ORDER BY d.created_at DESC LIMIT 1) AS last_attempt
            FROM publication_intent pi JOIN integration_connection ic ON ic.id = pi.connection_id JOIN intervention i ON i.id = pi.intervention_id
            JOIN principal p ON p.id = pi.requested_by WHERE pi.org_id = :o ORDER BY pi.created_at DESC"""), {"o": ctx.org_id}).mappings().all()
        options = {"interventions": [], "connections": []}
        if ctx.can_org("publication.request"):
            options["interventions"] = [dict(r) for r in c.execute(text("""SELECT i.id::text AS id, i.title, o.name AS offering FROM intervention i
                JOIN offering o ON o.id = i.offering_id WHERE i.org_id = :o AND NOT (i.status = ANY(:ex)) ORDER BY i.created_at DESC LIMIT 50"""),
                {"o": ctx.org_id, "ex": list(INELIGIBLE_INTERVENTION)}).mappings()]
            options["connections"] = [dict(r) for r in c.execute(text("""SELECT id::text AS id, name, table_name FROM integration_connection
                WHERE org_id = :o AND provider = 'scripted' AND enabled ORDER BY name"""), {"o": ctx.org_id}).mappings()]
    return {"enabled": enabled(), "policy_version": POLICY, "action": "add_work_note", "adapter": "synthetic",
            "items": [jsonable(r) for r in rows], "options": options,
            "can_request": ctx.can_org("publication.request"), "can_approve": ctx.can_org("publication.approve")}


def _refuse(code, status=409):
    raise ApiError(status, code, "Not permitted: " + code.replace("_", " ").lower() + ".")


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
            iv = c.execute(text("SELECT id, title, status, offering_id FROM intervention WHERE id = :i AND org_id = :o"),
                           {"i": str(uuid.UUID(str(body.get("intervention_id")))), "o": ctx.org_id}).mappings().one_or_none()
            conn = c.execute(text("""SELECT ic.*, sc.namespace FROM integration_connection ic JOIN source_connection sc ON sc.id = ic.source_connection_id
                WHERE ic.id = :i AND ic.org_id = :o"""), {"i": str(uuid.UUID(str(body.get("connection_id")))), "o": ctx.org_id}).mappings().one_or_none()
        except ValueError:
            iv = conn = None
        if iv is None:
            raise ApiError(422, "UNKNOWN_INTERVENTION", "Choose an intervention of this organization.", field="intervention_id")
        if iv["status"] in INELIGIBLE_INTERVENTION:
            raise ApiError(422, "INTERVENTION_INELIGIBLE", "A cancelled intervention cannot be published about.", field="intervention_id")
        if conn is None:
            raise ApiError(422, "UNKNOWN_CONNECTION", "Choose a connection of this organization.", field="connection_id")
        if conn["provider"] != "scripted":
            raise ApiError(422, "LIVE_WRITE_NOT_AUTHORIZED", "Only the synthetic target is enabled. Live source write-back is not authorized.", field="connection_id")
        rec = c.execute(text("""SELECT id, current_observation_id, provider_version FROM source_record
            WHERE org_id = :o AND namespace = :ns AND record_type = :rt AND source_id = :s"""),
                        {"o": ctx.org_id, "ns": conn["namespace"], "rt": TABLE_TYPE[conn["table_name"]], "s": target}).mappings().one_or_none()
        if rec is None or rec["current_observation_id"] is None:
            raise ApiError(422, "UNKNOWN_TARGET", "The target must be an existing work item read through this connection.", field="target_id")
        code = target_problem(c, ctx.org_id, conn["id"], rec["id"], iv["offering_id"]) or source_problem(c, ctx.org_id, conn["id"], conn["enabled"])
        if code:
            raise ApiError(422, code, {
                "TARGET_NOT_READ_BY_CONNECTION": "This work item has not been read by the selected connection.",
                "TARGET_OUTSIDE_INTERVENTION_OFFERING": "The work item belongs to a different service offering than the intervention.",
                "SOURCE_STALE": "The connection has not synced recently enough to publish against it.",
                "SOURCE_UNHEALTHY": "The connection's last sync did not succeed.",
                "CONNECTION_DISABLED": "The connection is disabled."}.get(code, "The target is not eligible."), field="target_id")
        payload = {"action": "add_work_note", "target": {"table": conn["table_name"], "number": target}, "text": note,
                   "reference": {"intervention_id": str(iv["id"]), "intervention_title": iv["title"]}}
        iid = str(uuid.uuid4())
        c.execute(text("""INSERT INTO publication_intent(id, org_id, intervention_id, connection_id, target_id, action, payload, canonical_payload_hash,
                             credential_ref, connection_version, target_record_id, target_observation_id, target_provider_version, requested_by)
                          VALUES (:id, :o, :iv, :c, :t, 'add_work_note', CAST(:p AS jsonb), :h, :cr, :cv, :tr, :tob, :tpv, :by)"""),
                  {"id": iid, "o": ctx.org_id, "iv": str(iv["id"]), "c": str(conn["id"]), "t": target, "p": canonical(payload), "h": digest(payload),
                   "cr": conn["credential_ref"] or "synthetic:none", "cv": conn["version"], "tr": str(rec["id"]), "tob": str(rec["current_observation_id"]),
                   "tpv": rec["provider_version"], "by": ctx.principal_id})
        audit(c, ctx, "publication.intent.create", "publication_intent", iid,
              after={"target": target, "hash": digest(payload), "connection": str(conn["id"]), "connection_version": conn["version"],
                     "target_observation": str(rec["current_observation_id"])})
    return {"id": iid, "canonical_payload_hash": digest(payload)}


def _attempt_actors(c, iid):
    a = c.execute(text("SELECT requested_by FROM dispatch_attempt WHERE intent_id = :i AND state = 'unknown'"), {"i": iid}).mappings().one_or_none()
    return str(a["requested_by"]) if a else None


@router.get("/publication/intents/{iid}")
def get_intent(iid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.begin() as c:
        settle_abandoned(c, ctx.org_id, iid if _valid(iid) else None)
        row = _intent(c, ctx.org_id, iid)
        out = _view(c, row)
        out["requested_by_name"] = c.execute(text("SELECT display_name FROM principal WHERE id = :p"), {"p": row["requested_by"]}).scalar_one()
        dispatcher = _attempt_actors(c, iid)
        out["eligibility"] = eligibility(c, row)
    out["enabled"] = enabled()
    out["can_approve"] = ctx.can_org("publication.approve") and str(row["requested_by"]) != ctx.principal_id
    out["can_request"] = ctx.can_org("publication.request")
    out["can_dispatch"] = out["can_request"] and not (out["approval"] and out["approval"]["approved_by"] == ctx.principal_id)
    out["can_attest"] = (ctx.can_org("publication.approve") and ctx.principal_id not in (str(row["requested_by"]), dispatcher))
    return out


def _valid(iid):
    try:
        uuid.UUID(str(iid))
        return True
    except ValueError:
        return False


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
            raise ApiError(409, "INVALID_STATE", f"This publication is {row['status']}; it cannot be approved now.", current_status=row["status"])
        if body.get("intent_version") != row["version"]:
            raise ApiError(409, "STALE_VERSION", "The publication changed since you reviewed it.", current_version=row["version"])
        if body.get("payload_hash") != row["canonical_payload_hash"] or digest(row["payload"]) != row["canonical_payload_hash"]:
            raise ApiError(422, "CONTENT_MISMATCH", "The approved content does not match the exact payload under review.")
        if body.get("target_id") != row["target_id"]:
            raise ApiError(422, "TARGET_MISMATCH", "The approved target does not match the publication target.")
        # The approver approves the configuration the requester bound; a changed connection is never adopted silently.
        if row["live_connection_version"] != row["connection_version"]:
            raise ApiError(409, "CONNECTION_CHANGED", "The connection configuration changed after this publication was requested. Request it again.")
        if (row["live_credential_ref"] or "synthetic:none") != row["credential_ref"]:
            raise ApiError(409, "CREDENTIAL_CHANGED", "The connection credential changed after this publication was requested. Request it again.")
        code = eligibility(c, row)
        if code:
            _refuse(code)
        aid = str(uuid.uuid4())
        c.execute(text("""INSERT INTO publication_approval(id, org_id, intent_id, intent_version, payload_hash, target_id, credential_ref, connection_version,
                             target_observation_id, policy_version, approved_by, expires_at)
                          VALUES (:id, :o, :i, :v, :h, :t, :cr, :cv, :tob, :pv, :by, now() + make_interval(hours => :hr))"""),
                  {"id": aid, "o": ctx.org_id, "i": iid, "v": row["version"], "h": row["canonical_payload_hash"], "t": row["target_id"],
                   "cr": row["credential_ref"], "cv": row["connection_version"], "tob": str(row["target_observation_id"]), "pv": POLICY,
                   "by": ctx.principal_id, "hr": hours})
        _set_intent(c, iid, "approved")
        audit(c, ctx, "publication.approve", "publication_intent", iid, after={"approval": aid, "hash": row["canonical_payload_hash"], "expires_in_hours": hours, "policy": POLICY})
    return {"approval_id": aid}


@router.post("/publication/intents/{iid}/revoke")
def revoke(iid: str, body: dict = Body(default={}), ctx=CurrentCtx):
    # Revocation is always allowed (also while the feature is disabled): it can only stop a send that has not crossed
    # the dispatch boundary. It waits for an in-progress send to finish (the send holds the intent row).
    if not (ctx.can_org("publication.approve") or ctx.can_org("publication.request")):
        raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability="publication.approve")
    reason = (body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Give a reason for the revocation.", field="reason")
    with engine.begin() as c:
        row = _intent(c, ctx.org_id, iid, lock=True)
        settle_abandoned(c, ctx.org_id, iid)
        row = _intent(c, ctx.org_id, iid, lock=True)
        if row["status"] in ("succeeded", "attested"):
            raise ApiError(409, "ALREADY_PUBLISHED", "The note is already at the target. Revocation cannot recall a completed publication.",
                           current_status=row["status"])
        live = _live_approval(c, iid)
        if row["status"] == "revoked" or (live is None and row["status"] != "awaiting_approval"):
            raise ApiError(409, "INVALID_STATE", f"This publication is {row['status']}; there is nothing to revoke.", current_status=row["status"])
        if live:
            c.execute(text("UPDATE publication_approval SET revoked_at = now(), revoked_by = :by, revoke_reason = :r WHERE id = :id"),
                      {"by": ctx.principal_id, "r": reason[:300], "id": live["id"]})
        initiated = row["status"] == "unknown"
        if not initiated:
            _set_intent(c, iid, "revoked")
        audit(c, ctx, "publication.revoke", "publication_intent", iid,
              after={"approval": str(live["id"]) if live else None, "reason": reason[:300], "send_initiated": initiated})
    if initiated:
        return {"id": iid, "status": "unknown", "send_initiated": True,
                "message": "Approval revoked: no further dispatch is possible. A send was already initiated and its result is unknown; "
                           "revocation cannot recall a request the target may already have accepted. Reconcile to establish the result."}
    return {"id": iid, "status": "revoked", "send_initiated": False,
            "message": "Approval revoked. Any queued attempt stops at the dispatch boundary without sending."}


@router.post("/publication/intents/{iid}/dispatch", status_code=202)
def dispatch(iid: str, body: dict = Body(default={}), idempotency_key: str | None = Header(default=None), ctx=CurrentCtx):
    _require_enabled()
    ctx.require_org("publication.request")
    if not idempotency_key or len(idempotency_key) > 120:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "An Idempotency-Key header is required.")
    with engine.begin() as c:
        # P10-FIND-005: serialize requests that share an idempotency key, so the replay check below is exact
        c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 15))"), {"k": f"publication-dispatch:{ctx.org_id}:{idempotency_key}"})
        prior = c.execute(text("SELECT id, intent_id FROM dispatch_attempt WHERE org_id = :o AND idempotency_key = :k"),
                          {"o": ctx.org_id, "k": idempotency_key}).mappings().one_or_none()
        if prior:
            if str(prior["intent_id"]) != iid:
                raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different request.")
            return {"attempt_id": str(prior["id"]), "replayed": True}
        row = _intent(c, ctx.org_id, iid, lock=True)
        settle_abandoned(c, ctx.org_id, iid)
        row = _intent(c, ctx.org_id, iid, lock=True)
        if row["status"] in ("succeeded", "attested"):
            raise ApiError(409, "ALREADY_PUBLISHED", "This publication is already at the target. It cannot be sent again.")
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
        job = jobs.enqueue(c, ctx.org_id, "publication_dispatch", {"attempt_id": aid}, ctx.principal_id, max_attempts=2)
        c.execute(text("""INSERT INTO dispatch_attempt(id, org_id, intent_id, approval_id, job_id, stable_effect_key, requested_by, idempotency_key)
                          VALUES (:id, :o, :i, :a, :j, :k, :by, :ik)"""),
                  {"id": aid, "o": ctx.org_id, "i": iid, "a": str(approval["id"]), "j": job, "k": effect_key(row), "by": ctx.principal_id, "ik": idempotency_key})
        _set_intent(c, iid, "dispatching")
        audit(c, ctx, "publication.dispatch.request", "publication_intent", iid, after={"attempt": aid, "approval": str(approval["id"]), "effect_key": effect_key(row)})
    return {"attempt_id": aid, "replayed": False}


@router.get("/publication/intents/{iid}/attempts")
def attempts(iid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.begin() as c:
        _intent(c, ctx.org_id, iid)
        settle_abandoned(c, ctx.org_id, iid)
        rows = c.execute(text("""SELECT d.id, d.state, d.error_code, d.detail, d.source_ref, d.stable_effect_key, d.fence, d.created_at, d.sent_at, d.finished_at,
                   d.approval_id, p.display_name AS requested_by_name FROM dispatch_attempt d JOIN principal p ON p.id = d.requested_by
            WHERE d.intent_id = :i ORDER BY d.created_at"""), {"i": iid}).mappings().all()
        receipts = c.execute(text("""SELECT r.attempt_id, r.method, r.outcome, r.target_id, r.effect_key, r.source_id, r.observed_digest, r.expected_digest,
                   r.evidence_inspected, r.note, r.verified_at, p.display_name AS verified_by_name
            FROM reconciliation_receipt r LEFT JOIN principal p ON p.id = r.verified_by
            WHERE r.intent_id = :i ORDER BY r.verified_at"""), {"i": iid}).mappings().all()
    return {"attempts": [jsonable(r) for r in rows], "receipts": [jsonable(r) for r in receipts]}


@router.post("/publication/intents/{iid}/reconcile")
def reconcile(iid: str, body: dict = Body(...), ctx=CurrentCtx):
    _require_enabled()
    method = body.get("method")
    if method not in ("read_back", "manual"):
        raise ApiError(422, "INVALID_METHOD", "method must be read_back or manual.")
    # Read-back by a requester; a manual attestation only by an approver who neither requested nor dispatched.
    ctx.require_org("publication.approve" if method == "manual" else "publication.request")
    with engine.begin() as c:
        row = _intent(c, ctx.org_id, iid, lock=True)
        settle_abandoned(c, ctx.org_id, iid)
        row = _intent(c, ctx.org_id, iid, lock=True)
        a = c.execute(text("SELECT * FROM dispatch_attempt WHERE intent_id = :i AND state = 'unknown' FOR UPDATE"), {"i": iid}).mappings().one_or_none()
        if row["status"] != "unknown" or a is None:
            raise ApiError(409, "NOTHING_TO_RECONCILE", "Only a publication whose result is unknown needs reconciliation.", current_status=row["status"])
        live_worker = c.execute(text("SELECT 1 FROM job WHERE id = :j AND state = 'running' AND lease_until > now()"), {"j": a["job_id"]}).first()
        if live_worker:  # defensive: an unknown attempt has no owner that may still send, but never conclude while one might
            raise ApiError(409, "SEND_MAY_BE_IN_PROGRESS", "A worker still holds this dispatch. Try again when it has finished.")
        key, expected = a["stable_effect_key"], row["canonical_payload_hash"]
        try:
            back = TARGET.read_back(c, key)
            readable = True
        except ReadBackUnavailable:
            back, readable = None, False
        evidence, sid, observed, by = None, None, None, ctx.principal_id
        if method == "read_back":
            if not readable:
                raise ApiError(409, "READ_BACK_UNAVAILABLE", "The target cannot be read back right now. An independent approver may record a manual check.")
            outcome = "absent" if back is None else ("verified" if back["digest"] == expected else "mismatch")
            sid, observed, note = (back or {}).get("source_id"), (back or {}).get("digest"), None
        else:
            if ctx.principal_id in (str(row["requested_by"]), str(a["requested_by"])):
                raise ApiError(403, "RECONCILER_NOT_INDEPENDENT", "A manual check must be recorded by an approver who neither requested nor dispatched this publication.")
            if readable:
                audit(c, ctx, "publication.reconcile.manual_refused", "publication_intent", iid, result="denied",
                      after={"reason": "READ_BACK_AVAILABLE", "read_back": "absent" if back is None else ("matches" if back["digest"] == expected else "differs")})
                raise ApiError(409, "READ_BACK_AVAILABLE", "The target can be read back, so its content is established by read-back, not by a manual declaration.")
            declared = body.get("outcome")
            evidence, note, sid = (body.get("evidence_inspected") or "").strip(), (body.get("note") or "").strip(), (body.get("source_id") or "").strip() or None
            if declared not in ("present", "absent") or len(evidence) < 5 or len(note) < 10 or (declared == "present" and not sid):
                raise ApiError(422, "MANUAL_EVIDENCE_REQUIRED", "Record the outcome (present or absent), what was inspected, an explanation, and for a present note its target reference.")
            outcome = "attested_present" if declared == "present" else "attested_absent"
        c.execute(text("""INSERT INTO reconciliation_receipt(id, org_id, intent_id, attempt_id, method, outcome, target_id, effect_key, source_id, observed_digest,
                             expected_digest, evidence_inspected, note, verified_by)
                          VALUES (:id, :o, :i, :a, :m, :oc, :t, :k, :sid, :od, :ed, :ev, :n, :by)"""),
                  {"id": str(uuid.uuid4()), "o": ctx.org_id, "i": iid, "a": str(a["id"]), "m": method, "oc": outcome, "t": row["target_id"], "k": key,
                   "sid": sid, "od": observed, "ed": expected, "ev": evidence[:500] if evidence else None, "n": note[:500] if note else None, "by": by})
        if outcome == "verified":
            c.execute(text("UPDATE dispatch_attempt SET state = 'succeeded', error_code = NULL, source_ref = coalesce(:s, source_ref) WHERE id = :id"), {"s": sid, "id": a["id"]})
            status = "succeeded"
        elif outcome == "attested_present":  # a human attestation: recorded as such, never as machine-verified
            c.execute(text("UPDATE dispatch_attempt SET state = 'attested', error_code = 'ATTESTED_PRESENT', source_ref = :s WHERE id = :id"), {"s": sid, "id": a["id"]})
            status = "attested"
        elif outcome in ("absent", "attested_absent"):
            # Not at the target. A new authorized dispatch may follow; it reuses the same effect key, so even a wrong
            # absence conclusion cannot create a second note (source capability S1).
            c.execute(text("UPDATE dispatch_attempt SET state = 'failed', error_code = :e WHERE id = :id"),
                      {"e": "CONFIRMED_ABSENT" if outcome == "absent" else "ATTESTED_ABSENT", "id": a["id"]})
            status = _after_unsent(c, iid, a["approval_id"])
        else:  # mismatch: the target holds different content under this effect key; conflicting evidence never permits redispatch
            c.execute(text("UPDATE dispatch_attempt SET error_code = 'CONFLICTING_EVIDENCE', detail = :d WHERE id = :id"),
                      {"d": "Read-back found different content under this publication's effect key. Resolve at the target; no further dispatch is allowed.", "id": a["id"]})
            status = "unknown"
        _set_intent(c, iid, status)
        audit(c, ctx, "publication.reconcile", "publication_intent", iid, after={"method": method, "outcome": outcome, "attempt": str(a["id"])})
    return {"outcome": outcome, "status": status}
