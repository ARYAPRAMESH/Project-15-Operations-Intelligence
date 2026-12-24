"""P05 · Management Decision Centre.

Managers dispose of ACCEPTED findings: approve (creating exactly one scoped
intervention), revise, reject, delegate or defer. A decision binds to the exact
finding revision; the decision, its resulting work and the audit entry commit in
one transaction. Interventions move through an explicit state machine with a reason
and expected version on every change; completed/cancelled are terminal (no reopen
policy is approved). Nothing here writes to source systems (P10 is not authorized).
"""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Body, Header
from sqlalchemy import text

from app.core import ApiError, CurrentCtx, audit, iso, jsonable, not_found, parse_time, principal_ctx, utcnow
from app.db import engine

router = APIRouter(prefix="/api/v1")

TRANSITIONS = {
    "planned": {"in_progress", "blocked", "escalated", "cancelled"},
    "in_progress": {"blocked", "escalated", "completed", "cancelled"},
    "blocked": {"in_progress", "escalated", "cancelled"},
    "escalated": {"in_progress", "blocked", "cancelled"},
    "completed": set(), "cancelled": set(),
}
TERMINAL = {"completed", "cancelled"}
LEAD_ALLOWED = {"in_progress", "blocked", "completed"}  # offering leads progress work; escalation/cancellation are managerial


def _finding(conn, ctx, finding_id):
    try:
        uuid.UUID(finding_id)
    except ValueError:
        raise not_found("finding")
    f = conn.execute(text("""SELECT f.*, o.key AS offering_key, o.name AS offering FROM finding f JOIN offering o ON o.id = f.offering_id
        WHERE f.id = :id AND f.org_id = :o FOR UPDATE OF f"""), {"id": finding_id, "o": ctx.org_id}).mappings().one_or_none()
    if f is None or not ctx.can("decisions.make", f["offering_id"]):  # decision authority FOR this finding's offering
        raise not_found("finding")
    return f


def _recipient(conn, ctx, subject, offering_id, capability):
    """An active member of THIS organization whose current grants confer the capability FOR the offering."""
    pid = conn.execute(text("""SELECT p.id FROM principal p JOIN membership m ON m.principal_id = p.id
        WHERE p.subject = :s AND m.org_id = :o AND m.status = 'active'"""), {"s": subject, "o": ctx.org_id}).scalar_one_or_none()
    target = principal_ctx(conn, ctx.org_id, pid) if pid else None
    if target is None or not target.can(capability, offering_id):
        raise ApiError(422, "INVALID_RECIPIENT", "The recipient must be an active member with authority for this offering.", field="recipient")
    return target


def _team(conn, ctx, key):
    tid = conn.execute(text("SELECT id FROM team WHERE org_id = :o AND key = :k"), {"o": ctx.org_id, "k": key}).scalar_one_or_none()
    if tid is None:
        raise ApiError(422, "UNKNOWN_TEAM", "Choose an owner team from this organization.", field="owner_team")
    return tid


def decide(conn, ctx, finding_id, body, idempotency_key):
    """Shared by the API and the demo seed. Returns the decision summary."""
    prior = conn.execute(text("""SELECT d.id, d.kind, d.finding_id, i.id AS intervention_id FROM decision d
        LEFT JOIN intervention i ON i.decision_id = d.id WHERE d.org_id = :o AND d.idempotency_key = :k"""),
                         {"o": ctx.org_id, "k": idempotency_key}).mappings().one_or_none()
    if prior:
        if str(prior["finding_id"]) != finding_id:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different request.")
        return {"decision_id": str(prior["id"]), "kind": prior["kind"], "replayed": True,
                "intervention_id": str(prior["intervention_id"]) if prior["intervention_id"] else None}
    kind, reason = body.get("kind"), (body.get("reason") or "").strip()
    if kind not in ("approve", "revise", "reject", "delegate", "defer"):
        raise ApiError(422, "INVALID_KIND", "kind must be approve, revise, reject, delegate or defer.")
    if len(reason) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Give a reason for the decision.", field="reason")
    f = _finding(conn, ctx, finding_id)
    if f["status"] != "accepted" or f["decision_state"] not in ("awaiting", "delegated", "deferred"):
        raise ApiError(409, "NOT_AWAITING_DECISION", "This finding is not awaiting a management decision.",
                       finding_status=f["status"], decision_state=f["decision_state"])
    if body.get("expected_revision") != f["current_revision"]:
        raise ApiError(409, "STALE_REVISION", "The finding was revised after you loaded it. Reload and compare before deciding.",
                       current_revision=f["current_revision"])
    if f["decision_state"] == "delegated" and str(f["delegated_to"]) != ctx.principal_id:
        raise ApiError(409, "DELEGATED_ELSEWHERE", "This decision was delegated to another manager.")
    did = str(uuid.uuid4())
    values = {"id": did, "o": ctx.org_id, "f": f["id"], "rev": f["current_revision"], "k": kind, "a": ctx.principal_id,
              "r": reason[:600], "dt": None, "du": None, "key": idempotency_key}
    new_state, extra, intervention_id = None, {}, None
    if kind == "delegate":
        target = _recipient(conn, ctx, body.get("delegate_to") or "", f["offering_id"], "decisions.make")
        if target.principal_id == ctx.principal_id:
            raise ApiError(422, "INVALID_RECIPIENT", "You cannot delegate to yourself.", field="recipient")
        values["dt"], new_state, extra = target.principal_id, "delegated", {"delegated_to": target.principal_id}
    elif kind == "defer":
        until = parse_time(body.get("defer_until"), "defer_until")
        if until is None or until <= utcnow() or until > utcnow() + timedelta(days=180):
            raise ApiError(422, "INVALID_DEFER", "Defer to a date within the next 180 days.", field="defer_until")
        values["du"], new_state, extra = until, "deferred", {"deferred_until": until}
    elif kind == "reject":
        new_state = "rejected"
    elif kind == "revise":
        new_state = "revise_requested"
    else:
        new_state = "approved"
        iv = body.get("intervention") or {}
        title = (iv.get("title") or "").strip()
        due, review = parse_time(iv.get("due_at"), "due_at"), parse_time(iv.get("review_at"), "review_at")
        if len(title) < 5 or due is None or review is None:
            raise ApiError(422, "INTERVENTION_REQUIRED", "Approval needs an intervention title, due date and outcome review date.")
        if due <= utcnow() or review < due:
            raise ApiError(422, "INVALID_DATES", "The due date must be in the future and the outcome review on or after it.")
        team_id = _team(conn, ctx, iv.get("owner_team"))
        owner = _recipient(conn, ctx, iv["owner"], f["offering_id"], "interventions.read").principal_id if iv.get("owner") else None
    conn.execute(text("""INSERT INTO decision(id, org_id, finding_id, finding_revision, kind, actor_id, reason, delegate_to, defer_until, idempotency_key)
                         VALUES (:id, :o, :f, :rev, :k, :a, :r, :dt, :du, :key)"""), values)
    if kind == "approve":
        intervention_id = str(uuid.uuid4())
        conn.execute(text("""INSERT INTO intervention(id, org_id, decision_id, finding_id, offering_id, title, description, owner_team_id,
                                owner_principal_id, due_at, review_at)
                             VALUES (:id, :o, :d, :f, :off, :t, :desc, :team, :owner, :due, :rev)"""),
                     {"id": intervention_id, "o": ctx.org_id, "d": did, "f": f["id"], "off": f["offering_id"], "t": title[:160],
                      "desc": (iv.get("description") or "")[:1000] or None, "team": team_id, "owner": owner, "due": due, "rev": review})
        conn.execute(text("""INSERT INTO intervention_transition(org_id, intervention_id, version, from_status, to_status, kind, reason, actor_id)
                             VALUES (:o, :i, 1, NULL, 'planned', 'created', :r, :a)"""),
                     {"o": ctx.org_id, "i": intervention_id, "r": reason[:600], "a": ctx.principal_id})
    if kind == "revise":  # send the finding back to investigation review; a stale approval can no longer advance it
        conn.execute(text("UPDATE finding SET status = 'needs_evidence', updated_at = now() WHERE id = :id"), {"id": f["id"]})
    conn.execute(text("""UPDATE finding SET decision_state = :s, decision_version = decision_version + 1, updated_at = now(),
                         delegated_to = :dt, deferred_until = :du WHERE id = :id"""),
                 {"s": new_state, "dt": extra.get("delegated_to"), "du": extra.get("deferred_until"), "id": f["id"]})
    audit(conn, ctx, f"decision.{kind}", "finding", f["id"], before={"decision_state": f["decision_state"], "revision": f["current_revision"]},
          after={"decision_state": new_state, "decision_id": did, "intervention_id": intervention_id})
    return {"decision_id": did, "kind": kind, "replayed": False, "intervention_id": intervention_id, "decision_state": new_state}


@router.post("/findings/{finding_id}/decisions", status_code=201)
def post_decision(finding_id: str, body: dict = Body(...), idempotency_key: str | None = Header(default=None), ctx=CurrentCtx):
    ctx.require("decisions.make")
    if not idempotency_key or len(idempotency_key) > 120:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "An Idempotency-Key header is required.")
    with engine.begin() as conn:
        return decide(conn, ctx, finding_id, body, idempotency_key)


@router.get("/decisions/inbox")
def inbox(ctx=CurrentCtx):
    ctx.require("decisions.make")
    clause, params = ctx.scope_sql("f.offering_id", cap="decisions.make")
    with engine.connect() as conn:
        rows = conn.execute(text(f"""
            SELECT f.id, f.title, f.status, f.current_revision, f.decision_state, f.deferred_until, f.updated_at, o.key AS offering_key,
                   o.name AS offering, dp.display_name AS delegated_to_name, f.delegated_to = CAST(:me AS uuid) AS delegated_to_me,
                   (SELECT count(*) FROM finding_revision v WHERE v.finding_id = f.id) AS revisions,
                   (SELECT jsonb_array_length(v.content->'hypotheses') FROM finding_revision v WHERE v.finding_id = f.id AND v.revision = f.current_revision) AS hypotheses
            FROM finding f JOIN offering o ON o.id = f.offering_id LEFT JOIN principal dp ON dp.id = f.delegated_to
            WHERE f.org_id = :o AND {clause} AND f.status = 'accepted' AND f.decision_state IN ('awaiting','delegated','deferred')
            ORDER BY (f.decision_state = 'deferred' AND f.deferred_until > now()), f.updated_at"""),
                            {"o": ctx.org_id, "me": ctx.principal_id, **params}).mappings().all()
        recent = conn.execute(text(f"""SELECT d.id, d.kind, d.reason, d.created_at, d.finding_revision, f.id AS finding_id, f.title,
                   o.name AS offering, p.display_name AS actor, i.id AS intervention_id
            FROM decision d JOIN finding f ON f.id = d.finding_id JOIN offering o ON o.id = f.offering_id JOIN principal p ON p.id = d.actor_id
            LEFT JOIN intervention i ON i.decision_id = d.id WHERE d.org_id = :o AND {clause} ORDER BY d.created_at DESC LIMIT 15"""),
                              {"o": ctx.org_id, **params}).mappings().all()
    items = [jsonable(r) for r in rows]
    for i in items:
        i["actionable"] = i["decision_state"] == "awaiting" or i["delegated_to_me"] or (
            i["decision_state"] == "deferred" and parse_time(i["deferred_until"]) <= utcnow())
    return {"items": items, "recent": [jsonable(r) for r in recent]}


@router.get("/findings/{finding_id}/decision-context")
def decision_context(finding_id: str, ctx=CurrentCtx):
    ctx.require("decisions.make")
    with engine.connect() as conn:
        f = conn.execute(text("""SELECT f.*, o.key AS offering_key, o.name AS offering, dp.display_name AS delegated_to_name
            FROM finding f JOIN offering o ON o.id = f.offering_id LEFT JOIN principal dp ON dp.id = f.delegated_to
            WHERE f.id = :id AND f.org_id = :o"""), {"id": finding_id if _is_uuid(finding_id) else None, "o": ctx.org_id}).mappings().one_or_none()
        if f is None or not ctx.can("decisions.make", f["offering_id"]):
            raise not_found("finding")
        content = conn.execute(text("SELECT content FROM finding_revision WHERE finding_id = :f AND revision = :v"),
                               {"f": f["id"], "v": f["current_revision"]}).scalar_one()
        decisions = conn.execute(text("""SELECT d.id, d.kind, d.reason, d.finding_revision, d.created_at, p.display_name AS actor,
                   dp.display_name AS delegate_to, d.defer_until, i.id AS intervention_id FROM decision d JOIN principal p ON p.id = d.actor_id
            LEFT JOIN principal dp ON dp.id = d.delegate_to LEFT JOIN intervention i ON i.decision_id = d.id
            WHERE d.finding_id = :f ORDER BY d.created_at DESC"""), {"f": f["id"]}).mappings().all()
        teams = conn.execute(text("SELECT key, name FROM team WHERE org_id = :o ORDER BY name"), {"o": ctx.org_id}).mappings().all()
        people = conn.execute(text("""SELECT p.subject, p.display_name FROM principal p JOIN membership m ON m.principal_id = p.id
            WHERE m.org_id = :o AND m.status = 'active' ORDER BY p.display_name"""), {"o": ctx.org_id}).mappings().all()
    eligible_delegates, eligible_owners = [], []
    with engine.connect() as conn:
        for p in people:
            pid = conn.execute(text("SELECT id FROM principal WHERE subject = :s"), {"s": p["subject"]}).scalar_one()
            c = principal_ctx(conn, ctx.org_id, pid)
            if c:  # same rule as _recipient: the capability must be held FOR this offering
                if c.can("decisions.make", f["offering_id"]) and c.principal_id != ctx.principal_id:
                    eligible_delegates.append(dict(p))
                if c.can("interventions.read", f["offering_id"]):
                    eligible_owners.append(dict(p))
    out = jsonable(f)
    out.pop("delegated_to", None)
    actionable = f["status"] == "accepted" and (f["decision_state"] == "awaiting" or (f["decision_state"] == "delegated" and str(f["delegated_to"]) == ctx.principal_id)
                                                or f["decision_state"] == "deferred")
    return {"finding": out, "content": content, "decisions": [jsonable(d) for d in decisions], "teams": [dict(t) for t in teams],
            "delegates": eligible_delegates, "owners": eligible_owners, "actionable": actionable}


def _is_uuid(v):
    try:
        uuid.UUID(v)
        return True
    except ValueError:
        return False


# ------------------------------------------------------------------ interventions
def _intervention(conn, ctx, iid, lock=False):
    if not _is_uuid(iid):
        raise not_found("intervention")
    row = conn.execute(text(f"""SELECT i.*, o.key AS offering_key, o.name AS offering, t.key AS owner_team, t.name AS owner_team_name,
               p.display_name AS owner_name, p.subject AS owner_subject, f.title AS finding_title, d.finding_revision, d.reason AS decision_reason,
               dp.display_name AS decided_by, d.created_at AS decided_at
        FROM intervention i JOIN offering o ON o.id = i.offering_id JOIN team t ON t.id = i.owner_team_id
        LEFT JOIN principal p ON p.id = i.owner_principal_id JOIN finding f ON f.id = i.finding_id JOIN decision d ON d.id = i.decision_id
        JOIN principal dp ON dp.id = d.actor_id WHERE i.id = :id AND i.org_id = :o {"FOR UPDATE OF i" if lock else ""}"""),
                       {"id": iid, "o": ctx.org_id}).mappings().one_or_none()
    if row is None or not any(ctx.can(c, row["offering_id"]) for c in READ_CAPS):
        raise not_found("intervention")
    return row


READ_CAPS = ("interventions.read", "interventions.manage")


def _read(ctx):
    if not any(ctx.can(c) for c in READ_CAPS):
        raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability="interventions.read")


def _read_sql(ctx, column):
    """Interventions are listed where the caller holds interventions.read or interventions.manage FOR the offering."""
    scopes = [ctx.scope_for(c) for c in READ_CAPS]
    if any(sc is None for sc in scopes):
        return "TRUE", {}
    return f"{column} = ANY(CAST(:scope_ids AS uuid[]))", {"scope_ids": sorted(set().union(*scopes))}


@router.get("/interventions")
def interventions(status: str | None = None, offering: str | None = None, ctx=CurrentCtx):
    _read(ctx)
    clause, params = _read_sql(ctx, "i.offering_id")
    with engine.connect() as conn:
        rows = conn.execute(text(f"""SELECT i.id, i.title, i.status, i.due_at, i.review_at, i.version, i.updated_at, i.blocker,
                   o.key AS offering_key, o.name AS offering, t.name AS owner_team, p.display_name AS owner_name,
                   i.status NOT IN ('completed','cancelled') AND i.due_at < now() AS overdue
            FROM intervention i JOIN offering o ON o.id = i.offering_id JOIN team t ON t.id = i.owner_team_id
            LEFT JOIN principal p ON p.id = i.owner_principal_id
            WHERE i.org_id = :o AND {clause} AND (CAST(:st AS text) IS NULL OR i.status = :st) AND (CAST(:off AS text) IS NULL OR o.key = :off)
            ORDER BY i.status IN ('completed','cancelled'), i.due_at"""), {"o": ctx.org_id, "st": status, "off": offering, **params}).mappings().all()
    items = [jsonable(r) for r in rows]
    by = {}
    for i in items:
        by[i["status"]] = by.get(i["status"], 0) + 1
    return {"items": items, "by_status": by, "can_manage": ctx.can("interventions.manage")}


@router.get("/interventions/escalations")
def escalations(ctx=CurrentCtx):
    data = interventions(None, None, ctx)
    flagged = [i for i in data["items"] if i["status"] in ("escalated", "blocked") or i["overdue"]]
    return {"items": flagged, "as_of": iso(utcnow())}


@router.get("/interventions/{iid}")
def intervention_detail(iid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as conn:
        i = _intervention(conn, ctx, iid)
        trail = conn.execute(text("""SELECT t.version, t.from_status, t.to_status, t.kind, t.reason, t.detail, t.at, p.display_name AS actor
            FROM intervention_transition t JOIN principal p ON p.id = t.actor_id WHERE t.intervention_id = :i ORDER BY t.version DESC"""),
                             {"i": i["id"]}).mappings().all()
        teams = conn.execute(text("SELECT key, name FROM team WHERE org_id = :o ORDER BY name"), {"o": ctx.org_id}).mappings().all()
    order = ["in_progress", "completed", "blocked", "escalated", "cancelled"]
    manage, update = ctx.can("interventions.manage", i["offering_id"]), ctx.can("interventions.update", i["offering_id"])
    allowed = sorted(TRANSITIONS[i["status"]] if manage else (TRANSITIONS[i["status"]] & LEAD_ALLOWED if update else set()), key=order.index)
    out = jsonable(i)
    return {"intervention": out, "transitions": [jsonable(t) for t in trail], "allowed": allowed, "terminal": i["status"] in TERMINAL,
            "can_assign": manage and i["status"] not in TERMINAL, "teams": [dict(t) for t in teams]}


@router.post("/interventions/{iid}/transitions")
def transition(iid: str, body: dict = Body(...), ctx=CurrentCtx):
    if not (ctx.can("interventions.manage") or ctx.can("interventions.update")):
        raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability="interventions.update")
    to, reason = body.get("to"), (body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Every status change needs a reason.", field="reason")
    with engine.begin() as conn:
        i = _intervention(conn, ctx, iid, lock=True)
        manage = ctx.can("interventions.manage", i["offering_id"])
        if not (manage or ctx.can("interventions.update", i["offering_id"])):  # change authority FOR this offering
            raise not_found("intervention")
        if i["status"] in TERMINAL:
            raise ApiError(409, "TERMINAL_STATE", f"This intervention is {i['status']}; terminal states cannot change.", current_status=i["status"])
        if body.get("expected_version") != i["version"]:
            raise ApiError(409, "STALE_VERSION", "This intervention changed since you loaded it. Reload to see the current state.",
                           current_version=i["version"], current_status=i["status"])
        if to not in TRANSITIONS[i["status"]]:
            raise ApiError(409, "INVALID_TRANSITION", f"Cannot move from {i['status']} to {to}.", allowed=sorted(TRANSITIONS[i["status"]]))
        if not manage and to not in LEAD_ALLOWED:
            raise ApiError(403, "FORBIDDEN", "Only managers can escalate or cancel interventions.", capability="interventions.manage")
        blocker = reason[:300] if to == "blocked" else (None if to == "in_progress" else i["blocker"])
        conn.execute(text("UPDATE intervention SET status = :s, version = version + 1, blocker = :b, updated_at = now() WHERE id = :id"),
                     {"s": to, "b": blocker, "id": i["id"]})
        conn.execute(text("""INSERT INTO intervention_transition(org_id, intervention_id, version, from_status, to_status, reason, actor_id)
                             VALUES (:o, :i, :v, :f, :t, :r, :a)"""),
                     {"o": ctx.org_id, "i": i["id"], "v": i["version"] + 1, "f": i["status"], "t": to, "r": reason[:600], "a": ctx.principal_id})
        audit(conn, ctx, f"intervention.{to}", "intervention", i["id"], before={"status": i["status"], "version": i["version"]},
              after={"status": to, "version": i["version"] + 1})
    return {"id": iid, "status": to, "version": i["version"] + 1}


@router.post("/interventions/{iid}/assignment")
def assign(iid: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require("interventions.manage")
    reason = (body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Give a reason for the reassignment.", field="reason")
    with engine.begin() as conn:
        i = _intervention(conn, ctx, iid, lock=True)
        if not ctx.can("interventions.manage", i["offering_id"]):  # assignment authority FOR this offering
            raise not_found("intervention")
        if i["status"] in TERMINAL:
            raise ApiError(409, "TERMINAL_STATE", f"This intervention is {i['status']}; terminal states cannot change.")
        if body.get("expected_version") != i["version"]:
            raise ApiError(409, "STALE_VERSION", "This intervention changed since you loaded it. Reload to see the current state.",
                           current_version=i["version"], current_status=i["status"])
        team_id = _team(conn, ctx, body.get("owner_team"))
        owner = _recipient(conn, ctx, body["owner"], i["offering_id"], "interventions.read").principal_id if body.get("owner") else None
        due, review = parse_time(body.get("due_at") or iso(i["due_at"]), "due_at"), parse_time(body.get("review_at") or iso(i["review_at"]), "review_at")
        if review < due:
            raise ApiError(422, "INVALID_DATES", "The outcome review must be on or after the due date.")
        conn.execute(text("""UPDATE intervention SET owner_team_id = :t, owner_principal_id = :p, due_at = :d, review_at = :r,
                             version = version + 1, updated_at = now() WHERE id = :id"""),
                     {"t": team_id, "p": owner, "d": due, "r": review, "id": i["id"]})
        conn.execute(text("""INSERT INTO intervention_transition(org_id, intervention_id, version, from_status, to_status, kind, reason, detail, actor_id)
                             VALUES (:o, :i, :v, :s, :s, 'assignment', :r, CAST(:d AS jsonb), :a)"""),
                     {"o": ctx.org_id, "i": i["id"], "v": i["version"] + 1, "s": i["status"], "r": reason[:600], "a": ctx.principal_id,
                      "d": __import__("json").dumps({"owner_team": body.get("owner_team"), "owner": body.get("owner"), "due_at": iso(due), "review_at": iso(review)})})
        audit(conn, ctx, "intervention.assign", "intervention", i["id"], before={"owner_team": i["owner_team"]}, after={"owner_team": body.get("owner_team")})
    return {"id": iid, "version": i["version"] + 1}
