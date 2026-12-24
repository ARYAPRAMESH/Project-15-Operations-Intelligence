"""P06 · Continuous Improvement Centre.

* Recurring issues: records whose normalized title signature repeats within an offering
  (signature version `title-v1`), with member evidence and a configurable minimum.
* Improvements link a (P05) intervention to an optional recurrence and FREEZE a baseline
  plan: metric, measurement-policy version, outcome criteria, before/after windows and the
  comparison cut-off. Later policy changes never alter a frozen comparison.
* Outcome assessments are computed from the frozen plan, stored as revisions (one
  effective result per plan) and published only after authorized approval. Completion of
  the intervention (execution) and the measured effect are separate states. Comparisons are
  observational: they never assert causation, and invalid comparisons are inconclusive.
"""
import json
import re
import uuid
from collections import Counter, defaultdict
from datetime import timedelta

from fastapi import APIRouter, Body, Header
from sqlalchemy import text

from app.core import ApiError, CurrentCtx, audit, iso, jsonable, not_found, parse_time, utcnow
from app.db import engine
from app.modules.portfolio import clock, covered, default_cutoff, load_facts, load_policy

router = APIRouter(prefix="/api/v1")

SIGNATURE_VERSION = "title-v1"
PRIORITIES = ["P1", "P2", "P3", "P4"]
OUTCOME_DEFAULTS = {"outcome_before_days": 28, "outcome_after_days": 28, "outcome_min_sample": 10,
                    "outcome_eligible_priorities": PRIORITIES, "outcome_require_event_coverage": True,
                    "outcome_min_coverage_share": 0.8, "outcome_max_mix_shift": 0.2, "outcome_min_effect": 0.05}
METRICS = {"reassignment_rate": "Reassignment rate", "sla_breach_rate": "SLA breach rate"}
CAUSALITY = "Observational before/after comparison: it shows what changed, not why. It does not establish that the intervention caused the change."


def _is_uuid(v):
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False


def signature(title):
    t = re.sub(r"\d+", "#", (title or "").lower())
    t = re.sub(r"[^a-z# ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ------------------------------------------------------------------ comparison (pure)
def criteria_from(policy):
    rules = policy["rules"]
    c = {k: rules.get(k, v) for k, v in OUTCOME_DEFAULTS.items()}
    c["targets"], c["pause_statuses"] = policy["targets"], list(policy["pause_statuses"])
    return c


def _window(records, events, coverage, criteria, metric, start, end):
    eligible_prios = set(criteria["outcome_eligible_priorities"])
    n = num = 0
    excluded, mix = Counter(), Counter()
    for rec in records:
        if not (rec["state_class"] == "closed" and rec["closed_at"] and start < rec["closed_at"] <= end):
            continue
        if rec["priority"] not in eligible_prios:
            excluded["priority_not_eligible"] += 1
            continue
        evs = events.get(rec["key"], [])
        if criteria["outcome_require_event_coverage"] and not covered(coverage, rec["opened_at"], rec["closed_at"]):
            excluded["no_event_coverage"] += 1
            continue
        if metric == "reassignment_rate":
            hit = any(e["event_type"] == "assignment" for e in evs)
        else:
            target = criteria["targets"].get(rec["record_type"], {}).get(rec["priority"])
            if target is None:
                excluded["no_target"] += 1
                continue
            hours, _ = clock(rec, rec["closed_at"], evs, coverage, criteria["pause_statuses"])
            if hours is None:
                excluded["no_event_coverage"] += 1
                continue
            hit = hours > target
        n += 1
        num += hit
        mix[rec["priority"]] += 1
    considered = n + excluded["no_event_coverage"]
    return {"start": iso(start), "end": iso(end), "eligible": n, "numerator": num, "rate": round(num / n, 4) if n else None,
            "excluded": dict(excluded), "coverage_share": round(n / considered, 4) if considered else None,
            "priority_mix": {p: round(mix[p] / n, 4) if n else 0 for p in PRIORITIES}}


def _day(t):
    """Human-readable UTC date for limitation messages (the stored windows keep full ISO timestamps)."""
    return t.strftime("%d %b %Y, %H:%M UTC")


def compare(records, events, coverage, criteria, metric, change_at, data_cutoff):
    b0 = change_at - timedelta(days=int(criteria["outcome_before_days"]))
    a1 = change_at + timedelta(days=int(criteria["outcome_after_days"]))
    before = _window(records, events, coverage, criteria, metric, b0, change_at)
    after = _window(records, events, coverage, criteria, metric, change_at, a1)
    reasons = []
    if a1 > data_cutoff:
        reasons.append({"code": "follow_up_incomplete", "message": f"The follow-up window ends {_day(a1)}, after the latest data ({_day(data_cutoff)})."})
    min_n = int(criteria["outcome_min_sample"])
    for name, w in (("before", before), ("after", after)):
        if w["eligible"] < min_n:
            reasons.append({"code": "insufficient_sample", "message": f"Only {w['eligible']} eligible records {name} the change (minimum {min_n})."})
        if w["coverage_share"] is not None and w["coverage_share"] < float(criteria["outcome_min_coverage_share"]):
            reasons.append({"code": "incomplete_event_coverage", "message": f"Event coverage {name} the change is {round(100 * w['coverage_share'])}% "
                            f"(minimum {round(100 * float(criteria['outcome_min_coverage_share']))}%); records without history were excluded."})
    shift = round(sum(abs(before["priority_mix"][p] - after["priority_mix"][p]) for p in PRIORITIES) / 2, 4) if before["eligible"] and after["eligible"] else None
    if shift is not None and shift > float(criteria["outcome_max_mix_shift"]):
        reasons.append({"code": "case_mix_shift", "message": f"The priority mix shifted by {round(100 * shift)} points (maximum "
                        f"{round(100 * float(criteria['outcome_max_mix_shift']))}); before and after are not comparable."})
    delta = round(after["rate"] - before["rate"], 4) if before["rate"] is not None and after["rate"] is not None else None
    if reasons or delta is None:
        result = "inconclusive"
    elif delta <= -float(criteria["outcome_min_effect"]):
        result = "improved"
    elif delta >= float(criteria["outcome_min_effect"]):
        result = "worsened"
    else:
        result = "no_change"
    return {"metric": metric, "metric_label": METRICS[metric], "lower_is_better": True, "before": before, "after": after,
            "delta": delta, "mix_shift": shift, "result": result, "reasons": reasons, "causality": CAUSALITY,
            "change_at": iso(change_at), "data_cutoff": iso(data_cutoff)}


def run_plan(conn, org_id, plan):
    after_end = plan["after_end"]
    records, events, coverage, _ = load_facts(conn, org_id, after_end, [str(plan["offering_id"])])
    return compare(records, events, coverage, plan["criteria"], plan["metric"], plan["change_at"], default_cutoff(conn, org_id))


# ------------------------------------------------------------------ recurrences
def refresh_recurrences(conn, org_id, cutoff=None):
    policy = load_policy(conn, org_id)
    cutoff = cutoff or default_cutoff(conn, org_id)
    days, min_members = int(policy["rules"].get("recurrence_window_days", 90)), int(policy["rules"].get("recurrence_min_members", 5))
    start = cutoff - timedelta(days=days)
    rows = conn.execute(text("""
        SELECT DISTINCT ON (o.record_id) r.id, COALESCE(f.id, r.offering_id) AS offering_id, r.record_type, o.payload->>'title' AS title,
               CAST(o.payload->>'opened_at' AS timestamptz) AS opened_at
        FROM record_observation o JOIN source_record r ON r.id = o.record_id
        LEFT JOIN offering f ON f.org_id = o.org_id AND f.key = o.payload->>'offering_key'  -- offering as of the cut-off (P03-FIND-001)
        WHERE o.org_id = :o AND o.disposition = 'accepted' AND o.provider_version <= :cut
        ORDER BY o.record_id, o.provider_version DESC"""), {"o": org_id, "cut": cutoff}).mappings().all()
    groups = defaultdict(list)
    for r in rows:
        sig = signature(r["title"])
        if sig and start < r["opened_at"] <= cutoff:
            groups[(str(r["offering_id"]), r["record_type"], sig)].append(r)
    kept = []
    for (off, rtype, sig), members in groups.items():
        if len(members) < min_members:
            continue
        gid = conn.execute(text("""
            INSERT INTO recurrence_group(id, org_id, offering_id, signature, signature_version, label, record_type, member_count,
                                         first_seen, last_seen, window_start, cutoff)
            VALUES (gen_random_uuid(), :o, :off, :sig, :sv, :label, :rt, :n, :first, :last, :ws, :cut)
            ON CONFLICT (org_id, offering_id, record_type, signature, signature_version) DO UPDATE
               SET member_count = EXCLUDED.member_count, first_seen = EXCLUDED.first_seen, last_seen = EXCLUDED.last_seen,
                   window_start = EXCLUDED.window_start, cutoff = EXCLUDED.cutoff, label = EXCLUDED.label, refreshed_at = now()
            RETURNING id"""), {"o": org_id, "off": off, "sig": sig, "sv": SIGNATURE_VERSION, "label": members[0]["title"], "rt": rtype,
                               "n": len(members), "first": min(m["opened_at"] for m in members), "last": max(m["opened_at"] for m in members),
                               "ws": start, "cut": cutoff}).scalar_one()
        conn.execute(text("DELETE FROM recurrence_member WHERE group_id = :g"), {"g": gid})
        conn.execute(text("INSERT INTO recurrence_member(group_id, record_id, reason) SELECT :g, unnest(CAST(:ids AS uuid[])), :why"),
                     {"g": gid, "ids": [str(m["id"]) for m in members], "why": f"Normalized title matches “{sig}” ({SIGNATURE_VERSION})"})
        kept.append(str(gid))
    conn.execute(text("""DELETE FROM recurrence_group g WHERE g.org_id = :o AND NOT (g.id = ANY(CAST(:keep AS uuid[])))
                         AND NOT EXISTS (SELECT 1 FROM improvement i WHERE i.recurrence_id = g.id)"""), {"o": org_id, "keep": kept})
    return {"groups": len(kept), "cutoff": iso(cutoff), "signature_version": SIGNATURE_VERSION, "min_members": min_members, "window_days": days}


def _read(ctx):
    if not ctx.can("improvement.read"):
        raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability="improvement.read")


def _manage(ctx, offering_id, cap="improvement.manage"):
    """Changes need the capability FOR the offering (P01-FIND-001); out of scope is reported as not found."""
    if not ctx.can(cap, offering_id):
        raise not_found("improvement")


@router.get("/improvement/recurrences")
def recurrences(offering: str | None = None, ctx=CurrentCtx):
    _read(ctx)
    clause, params = ctx.scope_sql("g.offering_id", cap="improvement.read")
    with engine.connect() as conn:
        rows = conn.execute(text(f"""
            SELECT g.id, g.label, g.signature, g.signature_version, g.record_type, g.member_count, g.first_seen, g.last_seen, g.cutoff,
                   o.key AS offering_key, o.name AS offering,
                   (SELECT count(*) FROM improvement i WHERE i.recurrence_id = g.id) AS improvements,
                   (SELECT count(*) FROM knowledge_gap k WHERE k.recurrence_id = g.id AND k.status = 'open') AS open_gaps
            FROM recurrence_group g JOIN offering o ON o.id = g.offering_id
            WHERE g.org_id = :o AND {clause} AND (CAST(:off AS text) IS NULL OR o.key = :off)
            ORDER BY g.member_count DESC, g.label"""), {"o": ctx.org_id, "off": offering, **params}).mappings().all()
        policy = load_policy(conn, ctx.org_id)
    return {"items": [jsonable(r) for r in rows], "signature_version": SIGNATURE_VERSION,
            "min_members": int(policy["rules"].get("recurrence_min_members", 5)), "window_days": int(policy["rules"].get("recurrence_window_days", 90)),
            "can_manage": ctx.can_org("improvement.manage")}


@router.post("/improvement/recurrences/refresh")
def refresh(ctx=CurrentCtx):
    # Recomputes recurrence groups for EVERY offering of the organization: organization-level authority (like policy.manage).
    ctx.require_org("improvement.manage")
    with engine.begin() as conn:
        out = refresh_recurrences(conn, ctx.org_id)
        audit(conn, ctx, "improvement.recurrences.refresh", "organization", ctx.org_id, after=out)
    return out


def _group(conn, ctx, gid):
    if not _is_uuid(gid):
        raise not_found("recurrence")
    g = conn.execute(text("""SELECT g.*, o.key AS offering_key, o.name AS offering FROM recurrence_group g JOIN offering o ON o.id = g.offering_id
                             WHERE g.id = :id AND g.org_id = :o"""), {"id": gid, "o": ctx.org_id}).mappings().one_or_none()
    if g is None or not ctx.can("improvement.read", g["offering_id"]):
        raise not_found("recurrence")
    return g


@router.get("/improvement/recurrences/{gid}/evidence")
def recurrence_evidence(gid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as conn:
        g = _group(conn, ctx, gid)
        members = conn.execute(text("""SELECT r.id, r.source_id, r.record_type, m.reason, m.weight,
                   (SELECT o.payload FROM record_observation o WHERE o.record_id = r.id AND o.disposition = 'accepted' AND o.provider_version <= :cut
                    ORDER BY o.provider_version DESC LIMIT 1) AS payload
            FROM recurrence_member m JOIN source_record r ON r.id = m.record_id WHERE m.group_id = :g"""),
                               {"g": g["id"], "cut": g["cutoff"]}).mappings().all()
        gaps = conn.execute(text("""SELECT k.id, k.observed_failure, k.status, k.created_at, t.name AS owner_team, p.display_name AS created_by, k.improvement_id
            FROM knowledge_gap k JOIN team t ON t.id = k.owner_team_id JOIN principal p ON p.id = k.created_by
            WHERE k.recurrence_id = :g ORDER BY k.created_at DESC"""), {"g": g["id"]}).mappings().all()
        imps = conn.execute(text("SELECT id, title FROM improvement WHERE recurrence_id = :g"), {"g": g["id"]}).mappings().all()
    items = []
    for m in members:
        p = m["payload"] or {}
        items.append({"id": str(m["id"]), "source_id": m["source_id"], "record_type": m["record_type"], "reason": m["reason"],
                      "weight": float(m["weight"]), "title": p.get("title"), "priority": p.get("priority"), "status": p.get("status"),
                      "opened_at": p.get("opened_at"), "closed_at": p.get("closed_at")})
    items.sort(key=lambda x: x["opened_at"] or "", reverse=True)
    weeks = Counter((parse_time(i["opened_at"]) - parse_time(iso(g["window_start"]))).days // 7 for i in items if i["opened_at"])
    span = max(1, (g["cutoff"] - g["window_start"]).days // 7 + 1)
    return {"group": jsonable(g), "members": items, "weekly": [weeks.get(w, 0) for w in range(span)],
            "knowledge_gaps": [jsonable(k) for k in gaps], "improvements": [jsonable(i) for i in imps]}


# ------------------------------------------------------------------ improvements
def _improvement(conn, ctx, iid, lock=False):
    if not _is_uuid(iid):
        raise not_found("improvement")
    row = conn.execute(text(f"""
        SELECT i.*, o.key AS offering_key, o.name AS offering, v.title AS intervention_title, v.status AS intervention_status,
               v.version AS intervention_version, v.due_at, v.review_at, t.name AS owner_team, p.display_name AS created_by_name,
               g.label AS recurrence_label, g.member_count AS recurrence_members
        FROM improvement i JOIN offering o ON o.id = i.offering_id JOIN intervention v ON v.id = i.intervention_id
        JOIN team t ON t.id = v.owner_team_id JOIN principal p ON p.id = i.created_by LEFT JOIN recurrence_group g ON g.id = i.recurrence_id
        WHERE i.id = :id AND i.org_id = :o {"FOR UPDATE OF i" if lock else ""}"""), {"id": iid, "o": ctx.org_id}).mappings().one_or_none()
    if row is None or not ctx.can("improvement.read", row["offering_id"]):
        raise not_found("improvement")
    return row


def _plan(conn, improvement_id):
    return conn.execute(text("""SELECT b.*, i.offering_id FROM baseline_plan b JOIN improvement i ON i.id = b.improvement_id
                                WHERE b.improvement_id = :i"""), {"i": improvement_id}).mappings().one()


def _outcomes(conn, plan_id):
    return conn.execute(text("""SELECT a.revision, a.result, a.state, a.note, a.supersedes, a.limitations, a.comparison, a.submitted_at, a.approved_at,
               s.display_name AS submitted_by, ap.display_name AS approved_by
        FROM outcome_assessment a JOIN principal s ON s.id = a.submitted_by LEFT JOIN principal ap ON ap.id = a.approved_by
        WHERE a.plan_id = :p ORDER BY a.revision DESC"""), {"p": plan_id}).mappings().all()


@router.get("/improvements")
def improvements(ctx=CurrentCtx):
    _read(ctx)
    clause, params = ctx.scope_sql("i.offering_id", cap="improvement.read")
    with engine.connect() as conn:
        rows = conn.execute(text(f"""
            SELECT i.id, i.title, i.created_at, o.name AS offering, o.key AS offering_key, v.status AS intervention_status, v.id AS intervention_id,
                   b.metric, b.change_at, b.after_end, b.policy_version, g.label AS recurrence_label,
                   a.result AS outcome_result, a.state AS outcome_state, a.revision AS outcome_revision,
                   (SELECT count(*) FROM knowledge_gap k WHERE k.improvement_id = i.id AND k.status = 'open') AS open_gaps
            FROM improvement i JOIN offering o ON o.id = i.offering_id JOIN intervention v ON v.id = i.intervention_id
            JOIN baseline_plan b ON b.improvement_id = i.id LEFT JOIN recurrence_group g ON g.id = i.recurrence_id
            LEFT JOIN outcome_assessment a ON a.plan_id = b.id AND a.state <> 'superseded'
            WHERE i.org_id = :o AND {clause} ORDER BY i.created_at DESC"""), {"o": ctx.org_id, **params}).mappings().all()
        candidates = []
        if ctx.can("improvement.manage"):
            vclause, vparams = ctx.scope_sql("v.offering_id", cap="improvement.manage")
            candidates = conn.execute(text(f"""SELECT v.id, v.title, v.status, o.name AS offering FROM intervention v JOIN offering o ON o.id = v.offering_id
                WHERE v.org_id = :o AND {vclause} AND v.status <> 'cancelled' AND NOT EXISTS (SELECT 1 FROM improvement i WHERE i.intervention_id = v.id)
                ORDER BY v.created_at DESC"""), {"o": ctx.org_id, **vparams}).mappings().all()
    return {"items": [jsonable(r) for r in rows], "candidates": [jsonable(c) for c in candidates], "metrics": METRICS,
            "can_manage": ctx.can("improvement.manage")}


def create_improvement(conn, ctx, body):
    vid = body.get("intervention_id")
    if not _is_uuid(vid or ""):
        raise ApiError(422, "INTERVENTION_REQUIRED", "Link the improvement to an intervention.", field="intervention_id")
    v = conn.execute(text("SELECT * FROM intervention WHERE id = :id AND org_id = :o"), {"id": vid, "o": ctx.org_id}).mappings().one_or_none()
    if v is None or not ctx.can("improvement.manage", v["offering_id"]):
        raise not_found("intervention")
    if v["status"] == "cancelled":
        raise ApiError(409, "INTERVENTION_CANCELLED", "A cancelled intervention cannot be measured.")
    if conn.execute(text("SELECT 1 FROM improvement WHERE intervention_id = :v"), {"v": vid}).first():
        raise ApiError(409, "ALREADY_TRACKED", "This intervention already has an improvement record.")
    metric = body.get("metric") or "reassignment_rate"
    if metric not in METRICS:
        raise ApiError(422, "INVALID_METRIC", "metric must be reassignment_rate or sla_breach_rate.", field="metric")
    title = (body.get("title") or v["title"]).strip()[:160]
    rid = body.get("recurrence_id") or None
    if rid:
        g = _group(conn, ctx, rid)
        if g["offering_id"] != v["offering_id"]:
            raise ApiError(422, "RECURRENCE_MISMATCH", "The recurring issue belongs to a different offering.", field="recurrence_id")
    policy = load_policy(conn, ctx.org_id)
    criteria = criteria_from(policy)
    change_at = parse_time(body.get("change_at"), "change_at") or v["created_at"]
    iid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    conn.execute(text("""INSERT INTO improvement(id, org_id, offering_id, intervention_id, recurrence_id, title, hypothesis, created_by)
                         VALUES (:id, :o, :off, :v, :r, :t, :h, :by)"""),
                 {"id": iid, "o": ctx.org_id, "off": v["offering_id"], "v": vid, "r": rid, "t": title, "h": (body.get("hypothesis") or "")[:600] or None,
                  "by": ctx.principal_id})
    conn.execute(text("""INSERT INTO baseline_plan(id, org_id, improvement_id, metric, policy_id, policy_version, criteria, change_at, before_start, after_end)
                         VALUES (:id, :o, :i, :m, :pol, :pv, CAST(:c AS jsonb), :ch, :b0, :a1)"""),
                 {"id": pid, "o": ctx.org_id, "i": iid, "m": metric, "pol": policy["id"], "pv": policy["version"], "c": json.dumps(criteria),
                  "ch": change_at, "b0": change_at - timedelta(days=int(criteria["outcome_before_days"])),
                  "a1": change_at + timedelta(days=int(criteria["outcome_after_days"]))})
    audit(conn, ctx, "improvement.create", "improvement", iid, after={"intervention_id": vid, "metric": metric, "policy_version": policy["version"]})
    return {"id": iid, "plan_id": pid}


@router.post("/improvements", status_code=201)
def post_improvement(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require("improvement.manage")
    with engine.begin() as conn:
        return create_improvement(conn, ctx, body)


@router.get("/improvements/{iid}")
def improvement_detail(iid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as conn:
        imp = _improvement(conn, ctx, iid)
        plan = _plan(conn, imp["id"])
        outcomes = _outcomes(conn, plan["id"])
        gaps = conn.execute(text("""SELECT k.id, k.observed_failure, k.status, k.created_at, t.name AS owner_team, p.display_name AS created_by
            FROM knowledge_gap k JOIN team t ON t.id = k.owner_team_id JOIN principal p ON p.id = k.created_by WHERE k.improvement_id = :i ORDER BY k.created_at DESC"""),
                            {"i": imp["id"]}).mappings().all()
        current = load_policy(conn, ctx.org_id)
        comparison = run_plan(conn, ctx.org_id, plan)
        teams = conn.execute(text("SELECT key, name FROM team WHERE org_id = :o ORDER BY name"), {"o": ctx.org_id}).mappings().all()
    frozen = {k: plan["criteria"].get(k) for k in OUTCOME_DEFAULTS}
    effective = next((o for o in outcomes if o["state"] != "superseded"), None)
    return {"improvement": jsonable(imp), "plan": jsonable({k: v for k, v in plan.items() if k != "offering_id"}),
            "policy": {"frozen_version": plan["policy_version"], "current_version": current["version"],
                       "compatible": frozen == {k: criteria_from(current).get(k) for k in OUTCOME_DEFAULTS}},
            "comparison": comparison, "outcomes": [jsonable(o) for o in outcomes], "effective": jsonable(effective) if effective else None,
            "knowledge_gaps": [jsonable(k) for k in gaps], "teams": [dict(t) for t in teams],
            "can_manage": ctx.can("improvement.manage", imp["offering_id"]), "can_approve": ctx.can("outcomes.approve", imp["offering_id"])}


@router.get("/improvements/{iid}/comparison")
def comparison(iid: str, ctx=CurrentCtx):
    _read(ctx)
    with engine.connect() as conn:
        imp = _improvement(conn, ctx, iid)
        plan = _plan(conn, imp["id"])
        return {"plan_id": str(plan["id"]), "policy_version": plan["policy_version"], "frozen_at": iso(plan["frozen_at"]),
                "comparison": run_plan(conn, ctx.org_id, plan)}


@router.post("/improvements/{iid}/knowledge-gaps", status_code=201)
def add_gap(iid: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require("improvement.manage")
    failure = (body.get("observed_failure") or "").strip()
    if len(failure) < 10:
        raise ApiError(422, "FAILURE_REQUIRED", "Describe the observed knowledge failure.", field="observed_failure")
    with engine.begin() as conn:
        imp = _improvement(conn, ctx, iid)
        _manage(ctx, imp["offering_id"])
        team = conn.execute(text("SELECT id FROM team WHERE org_id = :o AND key = :k"), {"o": ctx.org_id, "k": body.get("owner_team")}).scalar_one_or_none()
        if team is None:
            raise ApiError(422, "UNKNOWN_TEAM", "Choose an owner team from this organization.", field="owner_team")
        gid = str(uuid.uuid4())
        conn.execute(text("""INSERT INTO knowledge_gap(id, org_id, improvement_id, recurrence_id, observed_failure, owner_team_id, created_by)
                             VALUES (:id, :o, :i, :r, :f, :t, :by)"""),
                     {"id": gid, "o": ctx.org_id, "i": imp["id"], "r": imp["recurrence_id"], "f": failure[:600], "t": team, "by": ctx.principal_id})
        audit(conn, ctx, "improvement.knowledge_gap", "improvement", imp["id"], after={"gap_id": gid})
    return {"id": gid}


def submit_outcome(conn, ctx, intervention_id, body, key):
    prior = conn.execute(text("""SELECT a.revision, a.result, b.improvement_id, i.intervention_id, i.offering_id FROM outcome_assessment a
                                 JOIN baseline_plan b ON b.id = a.plan_id JOIN improvement i ON i.id = b.improvement_id
                                 WHERE a.org_id = :o AND a.idempotency_key = :k"""), {"o": ctx.org_id, "k": key}).mappings().one_or_none()
    if prior:
        if str(prior["intervention_id"]) != str(intervention_id):
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different request.")
        _manage(ctx, prior["offering_id"])
        return {"improvement_id": str(prior["improvement_id"]), "revision": prior["revision"], "result": prior["result"], "replayed": True}
    if not _is_uuid(intervention_id):
        raise not_found("intervention")
    iid = conn.execute(text("SELECT id FROM improvement WHERE intervention_id = :v AND org_id = :o"), {"v": intervention_id, "o": ctx.org_id}).scalar_one_or_none()
    if iid is None:
        raise ApiError(404, "NOT_FOUND", "No improvement tracks this intervention.")
    imp = _improvement(conn, ctx, str(iid), lock=True)
    _manage(ctx, imp["offering_id"])
    if imp["intervention_status"] != "completed":
        raise ApiError(409, "NOT_COMPLETED", "Record an outcome only after the intervention is completed; completion and effect are separate.",
                       intervention_status=imp["intervention_status"])
    plan = _plan(conn, imp["id"])
    current = conn.execute(text("SELECT revision, state FROM outcome_assessment WHERE plan_id = :p AND state <> 'superseded'"),
                           {"p": plan["id"]}).mappings().one_or_none()
    corrects = body.get("corrects_revision")
    if current and corrects != current["revision"]:
        raise ApiError(409, "OUTCOME_EXISTS" if corrects is None else "STALE_REVISION",
                       "An outcome already exists; submit a correction of the current revision.", current_revision=current["revision"])
    if not current and corrects is not None:
        raise ApiError(409, "STALE_REVISION", "There is no outcome to correct.")
    note = (body.get("note") or "").strip()
    if corrects is not None and len(note) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Explain the correction.", field="note")
    comp = run_plan(conn, ctx.org_id, plan)
    limitations = comp["reasons"] + [{"code": "observational", "message": CAUSALITY}] + (
        [{"code": "reviewer_note", "message": note}] if note else [])
    rev = (current["revision"] + 1) if current else 1
    if current:
        conn.execute(text("UPDATE outcome_assessment SET state = 'superseded' WHERE plan_id = :p AND revision = :r"), {"p": plan["id"], "r": current["revision"]})
    conn.execute(text("""INSERT INTO outcome_assessment(id, org_id, plan_id, revision, result, comparison, limitations, note, supersedes, idempotency_key, submitted_by)
                         VALUES (gen_random_uuid(), :o, :p, :r, :res, CAST(:c AS jsonb), CAST(:l AS jsonb), :n, :sup, :k, :by)"""),
                 {"o": ctx.org_id, "p": plan["id"], "r": rev, "res": comp["result"], "c": json.dumps(comp), "l": json.dumps(limitations),
                  "n": note or None, "sup": current["revision"] if current else None, "k": key, "by": ctx.principal_id})
    audit(conn, ctx, "improvement.outcome.submit", "improvement", imp["id"], after={"revision": rev, "result": comp["result"], "supersedes": corrects})
    return {"improvement_id": str(imp["id"]), "revision": rev, "result": comp["result"], "replayed": False}


@router.post("/interventions/{vid}/outcomes", status_code=201)
def post_outcome(vid: str, body: dict = Body(default={}), idempotency_key: str | None = Header(default=None), ctx=CurrentCtx):
    ctx.require("improvement.manage")
    if not idempotency_key or len(idempotency_key) > 120:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "An Idempotency-Key header is required.")
    with engine.begin() as conn:
        return submit_outcome(conn, ctx, vid, body, idempotency_key)


def approve_outcome(conn, ctx, iid, rev, body):
    imp = _improvement(conn, ctx, iid, lock=True)
    _manage(ctx, imp["offering_id"], "outcomes.approve")  # approval authority FOR this offering (P06-S01)
    plan = _plan(conn, imp["id"])
    row = conn.execute(text("SELECT state FROM outcome_assessment WHERE plan_id = :p AND revision = :r"), {"p": plan["id"], "r": rev}).scalar_one_or_none()
    if row is None:
        raise not_found("outcome")
    if row != "submitted":
        raise ApiError(409, "NOT_PENDING", f"Revision {rev} is {row}; only the current submitted revision can be approved.")
    conn.execute(text("UPDATE outcome_assessment SET state = 'approved', approved_by = :a, approved_at = now() WHERE plan_id = :p AND revision = :r"),
                 {"a": ctx.principal_id, "p": plan["id"], "r": rev})
    audit(conn, ctx, "improvement.outcome.approve", "improvement", imp["id"], after={"revision": rev})
    return {"revision": rev, "state": "approved"}


@router.post("/improvements/{iid}/outcomes/{rev}/approve")
def post_approve(iid: str, rev: int, body: dict = Body(default={}), ctx=CurrentCtx):
    ctx.require("outcomes.approve")
    with engine.begin() as conn:
        return approve_outcome(conn, ctx, iid, rev, body)
