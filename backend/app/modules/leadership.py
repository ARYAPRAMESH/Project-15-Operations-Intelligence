"""P08 · Leadership and Planning Centre.

* Scenarios explore bounded demand and staffing changes against the P07 coverage evidence using
  a deterministic calculation. Each version pins its inputs, assumption source, frozen baseline and
  result. Scenarios NEVER write staffing, roster or source data; they are hypothetical, not plans.
* Operating reviews (daily / weekly / monthly) freeze scope, cut-off and a scorecard of eligible
  P03 measures (no invented targets). Leadership approves; approved reviews are immutable.
* Exports are CSV (PDF is a recorded optional enhancement), limited to an allow-listed column set
  (rules `export-rules-v1`), stored with a checksum, expire, and are re-authorized at download.
* Authorization keeps each capability's scope (P01-FIND-001/002). Scenarios span the whole portfolio's staffing
  evidence, so authoring and reading them needs an ORGANIZATION-level grant, and their shift-level staffing counts
  and names follow the P07 workforce disclosure rules. A review is read, prepared, approved and exported only by
  holders of the capability FOR every offering in its scope ("all" = organization level), rechecked at download.
* The scorecard's intervention counts use each intervention's status AS OF the cut-off; scenario demand
  attributes records to the offering in their as-of observation (P03-FIND-001).
"""
import csv
import hashlib
import io
import json
import uuid
from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Body
from fastapi.responses import Response
from sqlalchemy import text

from app.core import ApiError, CurrentCtx, audit, iso, jsonable, not_found, parse_time, utcnow
from app.db import engine
from app.modules.portfolio import default_cutoff, load_policy, summarize
from app.modules.workforce import _access as workforce_access, compute_coverage

router = APIRouter(prefix="/api/v1")
CADENCE_DAYS = {"daily": 1, "weekly": 7, "monthly": 28}
RULES_VERSION = "export-rules-v1"
EXPORT_COLUMNS = ["offering", "opened", "closed", "backlog", "aged_backlog", "sla_compliance", "sla_met", "sla_measured",
                  "reassignment_rate", "signals_raised"]
EXPORT_TTL = timedelta(hours=24)
SCENARIO_LIMITS = "Hypothetical exploration on synthetic roster evidence. It does not change official staffing, rosters or tickets, and it is not a committed plan."


def _uuid(v, kind):
    try:
        uuid.UUID(str(v))
    except ValueError:
        raise not_found(kind)


# ------------------------------------------------------------------ scenario calculation (pure)
def _overlaps(a0, a1, b0, b1):
    return a0 < b1 and b0 < a1


def simulate(shifts, demand, inputs):
    """shifts: compute_coverage rows (named). demand: {offering_key: opened in roster window}.
    inputs: offering?, remove [{staff_ref,start,end}], backup [{offering,start,end,count}], demand_multiplier."""
    remove, backup = inputs.get("remove", []), inputs.get("backup", [])
    mult = float(inputs.get("demand_multiplier", 1.0))
    by = defaultdict(lambda: {"shifts": 0, "covered": 0, "gap": 0, "unknown": 0, "covered_hours": 0.0, "required_hours": 0.0})
    uncovered = []
    for s in shifts:
        if inputs.get("offering") and s["offering_key"] != inputs["offering"]:
            continue
        hours = (parse_time(s["end"]) - parse_time(s["start"])).total_seconds() / 3600
        o = by[s["offering_key"]]
        o["offering"] = s["offering"]
        o["shifts"] += 1
        if s["status"] == "unknown":
            o["unknown"] += 1
            continue
        available = sum(1 for p in s["staff"] if p["counts"] and not any(
            r["staff_ref"] == p["ref"] and _overlaps(parse_time(r["start"]), parse_time(r["end"]), parse_time(s["start"]), parse_time(s["end"])) for r in remove))
        available += sum(int(b["count"]) for b in backup if b["offering"] == s["offering_key"]
                         and parse_time(b["start"]) <= parse_time(s["start"]) and parse_time(b["end"]) >= parse_time(s["end"]))
        o["required_hours"] += hours * s["required"]
        if available >= s["required"]:
            o["covered"] += 1
            o["covered_hours"] += hours
        else:
            o["gap"] += 1
            uncovered.append({"offering": s["offering"], "skill": s["skill"], "start": s["start"], "end": s["end"],
                              "required": s["required"], "available": available})
    offerings = []
    for key, o in sorted(by.items()):
        d = demand.get(key, 0) * mult
        per = lambda m: round(d * m / o["covered_hours"], 3) if o["covered_hours"] else None  # noqa: E731
        offerings.append({"offering_key": key, **o, "covered_hours": round(o["covered_hours"], 1), "required_hours": round(o["required_hours"], 1),
                          "demand_items": round(d, 1), "items_per_covered_hour": per(1.0),
                          "sensitivity": {"demand_minus_10": per(0.9), "demand_plus_10": per(1.1)}})
    tot = {k: sum(o[k] for o in offerings) for k in ("shifts", "covered", "gap", "unknown")}
    limitations = [SCENARIO_LIMITS]
    if tot["unknown"]:
        limitations.append(f"{tot['unknown']} shifts have no roster evidence and are excluded from coverage (unknown, not assumed covered).")
    return {"totals": tot, "offerings": offerings, "uncovered_windows": uncovered, "limitations": limitations}


def _demand(conn, org_id, shifts):
    if not shifts:
        return {}
    a = min(parse_time(s["start"]) for s in shifts)
    b = max(parse_time(s["end"]) for s in shifts)
    return dict(conn.execute(text("""
        SELECT f.key, count(*) FROM (SELECT DISTINCT ON (record_id) record_id, payload FROM record_observation WHERE org_id = :o
               AND disposition = 'accepted' AND provider_version < :b ORDER BY record_id, provider_version DESC) x
        JOIN source_record r ON r.id = x.record_id
        JOIN offering f ON f.org_id = r.org_id AND f.key = COALESCE(x.payload->>'offering_key', (SELECT key FROM offering WHERE id = r.offering_id))
        WHERE CAST(x.payload->>'opened_at' AS timestamptz) >= :a AND CAST(x.payload->>'opened_at' AS timestamptz) < :b GROUP BY f.key"""),
                             {"o": org_id, "a": a, "b": b}).all())


def _evidence(conn, org_id):
    rows = conn.execute(text("SELECT kind, filename, provenance, sha256, loaded_at FROM workforce_source WHERE org_id = :o ORDER BY kind, filename"),
                        {"o": org_id}).mappings().all()
    return {"sources": [jsonable(r) for r in rows], "computed_at": iso(utcnow()), "method": "deterministic-coverage-v1"}


def _validate_inputs(inputs):
    if not isinstance(inputs, dict):
        raise ApiError(422, "INVALID_INPUTS", "inputs must be an object.")
    m = inputs.get("demand_multiplier", 1.0)
    if not isinstance(m, (int, float)) or not 0.5 <= m <= 2.0:
        raise ApiError(422, "INVALID_INPUTS", "demand_multiplier must be between 0.5 and 2.0 (bounded exploration).", field="demand_multiplier")
    for r in inputs.get("remove", []):
        if not (r.get("staff_ref") and parse_time(r.get("start")) and parse_time(r.get("end"))):
            raise ApiError(422, "INVALID_INPUTS", "Each removal needs staff_ref, start and end.", field="remove")
    for b in inputs.get("backup", []):
        if not (b.get("offering") and parse_time(b.get("start")) and parse_time(b.get("end")) and isinstance(b.get("count"), int) and 0 < b["count"] <= 5):
            raise ApiError(422, "INVALID_INPUTS", "Each backup needs offering, start, end and a count of 1–5.", field="backup")
    return {k: inputs[k] for k in ("offering", "remove", "backup", "demand_multiplier") if k in inputs}


def add_version(conn, ctx, scenario_id, inputs, assumption_source):
    inputs = _validate_inputs(inputs)
    ctx.require_org("scenarios.manage")
    if not ctx.can_org("workforce.read"):
        raise ApiError(403, "FORBIDDEN", "Scenarios use the whole portfolio's staffing evidence; organization-wide workforce access is required.",
                       capability="workforce.read", scope="organization")
    if inputs.get("remove") and not ctx.can_org("workforce.named"):
        raise ApiError(403, "FORBIDDEN", "Removing a named specialist requires organization-wide named workforce access.", capability="workforce.named")
    if len((assumption_source or "").strip()) < 5:
        raise ApiError(422, "ASSUMPTION_SOURCE_REQUIRED", "Say where the assumptions come from.", field="assumption_source")
    shifts = compute_coverage(conn, ctx, workforce_access(ctx))
    demand = _demand(conn, ctx.org_id, shifts)
    base_inputs = {k: v for k, v in inputs.items() if k == "offering"}
    baseline, result = simulate(shifts, demand, base_inputs), simulate(shifts, demand, inputs)
    v = conn.execute(text("SELECT coalesce(max(version), 0) + 1 FROM scenario_version WHERE scenario_id = :s"), {"s": scenario_id}).scalar_one()
    vid = str(uuid.uuid4())
    conn.execute(text("""INSERT INTO scenario_version(id, org_id, scenario_id, version, inputs, assumption_source, baseline, result, evidence, author_id)
        VALUES (:id, :o, :s, :v, CAST(:i AS jsonb), :src, CAST(:b AS jsonb), CAST(:r AS jsonb), CAST(:e AS jsonb), :a)"""),
                 {"id": vid, "o": ctx.org_id, "s": scenario_id, "v": v, "i": json.dumps(inputs), "src": assumption_source.strip()[:400],
                  "b": json.dumps(baseline), "r": json.dumps(result), "e": json.dumps(_evidence(conn, ctx.org_id)), "a": ctx.principal_id})
    audit(conn, ctx, "leadership.scenario.version", "scenario", scenario_id, after={"version": v})
    return {"id": vid, "version": v}


def _public_inputs(inputs, ctx):
    """Assumptions as the viewer may see them. Without organization-wide workforce detail, removals are shown as the
    affected windows only: one entry per removed person would disclose how many people were removed, which with the
    gap delta reveals shift staffing counts (P15-GAP-0008 residual path, P08 closure)."""
    out = dict(inputs)
    if not ctx.can_org("workforce.read"):
        windows = sorted({(r["start"], r["end"]) for r in inputs.get("remove", [])})
        out["remove"] = []
        out["availability_reduced"] = [{"start": a, "end": b} for a, b in windows]
    elif not ctx.can_org("workforce.named"):
        out["remove"] = [{"staff_ref": "a specialist", "start": r["start"], "end": r["end"]} for r in inputs.get("remove", [])]
    return out


def _scenario_read(ctx):
    """Scenarios cover the whole portfolio: an organization-level scenarios grant is required."""
    if not (ctx.can_org("scenarios.read") or ctx.can_org("scenarios.manage")):
        raise ApiError(403, "FORBIDDEN", "Scenarios need organization-wide scenario access.", capability="scenarios.read", scope="organization")


def _disclosed(result, ctx):
    """Shift-level staffing counts only for organization-wide workforce detail (P07 aggregate disclosure)."""
    if ctx.can_org("workforce.read"):
        return result
    out = dict(result)
    out["uncovered_windows"] = [{k: v for k, v in w.items() if k not in ("available", "required")} for w in result.get("uncovered_windows", [])]
    out["offerings"] = [{k: v for k, v in o.items() if k != "required_hours"} for o in result.get("offerings", [])]  # required staffing per shift
    return out


@router.get("/leadership/scenarios")
def scenarios(ctx=CurrentCtx):
    _scenario_read(ctx)
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT s.id, s.title, s.status, s.created_at, p.display_name AS created_by,
                   (SELECT max(version) FROM scenario_version v WHERE v.scenario_id = s.id) AS versions,
                   (SELECT v.result->'totals' FROM scenario_version v WHERE v.scenario_id = s.id ORDER BY version DESC LIMIT 1) AS latest,
                   (SELECT v.baseline->'totals' FROM scenario_version v WHERE v.scenario_id = s.id ORDER BY version DESC LIMIT 1) AS baseline
            FROM scenario s JOIN principal p ON p.id = s.created_by WHERE s.org_id = :o ORDER BY s.created_at DESC"""), {"o": ctx.org_id}).mappings().all()
        staff = []
        if ctx.can_org("scenarios.manage") and ctx.can_org("workforce.named"):
            staff = [dict(r) for r in conn.execute(text("""SELECT DISTINCT m.ref, m.display_name, o.key AS offering_key FROM member_skill ms
                JOIN staff_member m ON m.id = ms.staff_id JOIN offering o ON o.id = ms.offering_id WHERE ms.org_id = :o ORDER BY m.display_name"""),
                                                         {"o": ctx.org_id}).mappings()]
        offerings = [dict(r) for r in conn.execute(text("SELECT key, name FROM offering WHERE org_id = :o ORDER BY name"), {"o": ctx.org_id}).mappings()]
        window = conn.execute(text("SELECT min(lower(shift)), max(upper(shift)) FROM coverage_shift WHERE org_id = :o"), {"o": ctx.org_id}).one()
    return {"items": [jsonable(r) for r in rows], "can_manage": ctx.can_org("scenarios.manage") and ctx.can_org("workforce.read"), "staff": staff, "offerings": offerings,
            "roster_window": {"start": iso(window[0]), "end": iso(window[1])} if window[0] else None, "limitations": SCENARIO_LIMITS}


@router.post("/leadership/scenarios", status_code=201)
def create_scenario(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("scenarios.manage")
    title = (body.get("title") or "").strip()
    if len(title) < 5:
        raise ApiError(422, "TITLE_REQUIRED", "Give the scenario a title.", field="title")
    with engine.begin() as conn:
        sid = str(uuid.uuid4())
        conn.execute(text("INSERT INTO scenario(id, org_id, title, created_by) VALUES (:id, :o, :t, :by)"),
                     {"id": sid, "o": ctx.org_id, "t": title[:160], "by": ctx.principal_id})
        v = add_version(conn, ctx, sid, body.get("inputs") or {}, body.get("assumption_source") or "")
        audit(conn, ctx, "leadership.scenario.create", "scenario", sid, after={"title": title})
    return {"id": sid, "version": v["version"]}


@router.post("/leadership/scenarios/{sid}/versions", status_code=201)
def new_version(sid: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require_org("scenarios.manage")
    _uuid(sid, "scenario")
    with engine.begin() as conn:
        if not conn.execute(text("SELECT 1 FROM scenario WHERE id = :s AND org_id = :o FOR UPDATE"), {"s": sid, "o": ctx.org_id}).first():
            raise not_found("scenario")
        return add_version(conn, ctx, sid, body.get("inputs") or {}, body.get("assumption_source") or "")


@router.get("/leadership/scenarios/{sid}/comparison")
def comparison(sid: str, a: int | None = None, b: int | None = None, ctx=CurrentCtx):
    _scenario_read(ctx)
    _uuid(sid, "scenario")
    with engine.connect() as conn:
        s = conn.execute(text("SELECT s.*, p.display_name AS created_by_name FROM scenario s JOIN principal p ON p.id = s.created_by WHERE s.id = :s AND s.org_id = :o"),
                         {"s": sid, "o": ctx.org_id}).mappings().one_or_none()
        if s is None:
            raise not_found("scenario")
        versions = conn.execute(text("""SELECT v.*, p.display_name AS author FROM scenario_version v JOIN principal p ON p.id = v.author_id
            WHERE v.scenario_id = :s ORDER BY v.version"""), {"s": sid}).mappings().all()
    vs = {v["version"]: v for v in versions}
    b = b or max(vs)
    right = vs.get(b)
    if right is None:
        raise not_found("scenario version")
    left = vs.get(a) if a else None
    lres = _disclosed(left["result"] if left else right["baseline"], ctx)
    rres = _disclosed(right["result"], ctx)
    delta = {k: rres["totals"][k] - lres["totals"][k] for k in ("covered", "gap", "unknown")}
    pub = lambda v: {"version": v["version"], "inputs": _public_inputs(v["inputs"], ctx), "assumption_source": v["assumption_source"],  # noqa: E731
                     "author": v["author"], "created_at": iso(v["created_at"]), "evidence": v["evidence"]}
    return {"scenario": {"id": sid, "title": s["title"], "status": s["status"], "created_by": s["created_by_name"], "created_at": iso(s["created_at"])},
            "versions": [pub(v) for v in versions], "left": {"label": f"Version {a}" if left else f"Baseline (as frozen in version {b})", **lres},
            "right": {"label": f"Version {b}", **rres, **pub(right)}, "delta": delta,
            "can_manage": ctx.can_org("scenarios.manage") and ctx.can_org("workforce.read")}


# ------------------------------------------------------------------ operating reviews
def scorecard(conn, ctx, cutoff, window_days, scope):
    policy = load_policy(conn, ctx.org_id)
    s = summarize(conn, ctx, cutoff, window_days, policy, persist=True, caps=("portfolio.read", "reviews.manage"))
    rows, ids = [], []
    for r in s["offerings"]:
        if scope != ["all"] and r["offering"]["key"] not in scope:
            continue
        ids.append(r["offering"]["id"])
        c = r["current"]
        rows.append({"offering_key": r["offering"]["key"], "offering": r["offering"]["name"], "snapshot_id": r["snapshot_id"],
                     "opened": c["opened"]["incident"] + c["opened"]["case"] if isinstance(c["opened"], dict) else c["opened"],
                     "closed": c["closed"], "backlog": c["backlog"], "aged_backlog": c["aged_backlog"],
                     "sla_compliance": c["sla_compliance"], "reassignment_rate": c["reassignment_rate"],
                     "signals_raised": sum(1 for x in r["signals"] if x["status"] == "raised")})
    with engine.connect() as c2:
        # Status AS OF the cut-off from the append-only transition history (P05), for the review's offerings only.
        ivs = dict(c2.execute(text("""
            SELECT st.status, count(*) FROM intervention i
            JOIN LATERAL (SELECT t.to_status AS status FROM intervention_transition t
                          WHERE t.intervention_id = i.id AND t.kind IN ('created', 'status') AND t.at <= :cut
                          ORDER BY t.version DESC LIMIT 1) st ON TRUE
            WHERE i.org_id = :o AND i.created_at <= :cut AND i.offering_id = ANY(CAST(:ids AS uuid[])) GROUP BY st.status"""),
                              {"o": ctx.org_id, "cut": cutoff, "ids": ids}).all())
    return {"cutoff": iso(cutoff), "window_days": window_days, "policy": s["policy"], "definition_version": s["definition_version"],
            "freshness": s["freshness"], "rows": rows, "interventions": ivs,
            "eligibility": "Measures are shown only with their numerators and denominators; below the policy minimum they are unavailable, never zero. No targets are invented."}


def _review_read(ctx):
    if not (ctx.can("reviews.read") or ctx.can("reviews.manage")):
        raise ApiError(403, "FORBIDDEN", "Your role does not permit this action.", capability="reviews.read")


def _covers(conn, ctx, cap, scope):
    """The capability is held FOR every offering in a review scope; "all" needs an organization-level grant."""
    scope = list(scope or ["all"])
    if scope == ["all"]:
        return ctx.can_org(cap)
    ids = conn.execute(text("SELECT id FROM offering WHERE org_id = :o AND key = ANY(:k)"), {"o": ctx.org_id, "k": scope}).scalars().all()
    return len(ids) == len(set(scope)) and all(ctx.can(cap, i) for i in ids)


def _readable(conn, ctx, scope):
    return _covers(conn, ctx, "reviews.read", scope) or _covers(conn, ctx, "reviews.manage", scope)


def _review(conn, ctx, rid, lock=False):
    _uuid(rid, "review")
    r = conn.execute(text(f"""SELECT r.*, p.display_name AS created_by_name, a.display_name AS approved_by_name FROM operating_review r
        JOIN principal p ON p.id = r.created_by LEFT JOIN principal a ON a.id = r.approved_by WHERE r.id = :id AND r.org_id = :o
        {"FOR UPDATE OF r" if lock else ""}"""), {"id": rid, "o": ctx.org_id}).mappings().one_or_none()
    if r is None or not _readable(conn, ctx, r["scope"]):
        raise not_found("review")
    return r


@router.get("/leadership/reviews")
def reviews(ctx=CurrentCtx):
    _review_read(ctx)
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT r.id, r.title, r.cadence, r.window_days, r.cutoff, r.scope, r.state, r.created_at, r.approved_at,
                   p.display_name AS created_by, a.display_name AS approved_by,
                   (SELECT count(*) FROM export_artifact e WHERE e.review_id = r.id) AS exports
            FROM operating_review r JOIN principal p ON p.id = r.created_by LEFT JOIN principal a ON a.id = r.approved_by
            WHERE r.org_id = :o ORDER BY r.cutoff DESC, r.created_at DESC"""), {"o": ctx.org_id}).mappings().all()
        rows = [r for r in rows if _readable(conn, ctx, r["scope"])]
        scen = [] if not (ctx.can_org("scenarios.read") or ctx.can_org("scenarios.manage")) else conn.execute(text("""SELECT v.id, s.title, v.version FROM scenario_version v JOIN scenario s ON s.id = v.scenario_id
            WHERE v.org_id = :o ORDER BY s.title, v.version"""), {"o": ctx.org_id}).mappings().all()
        cut = default_cutoff(conn, ctx.org_id)
        offerings = [dict(r) for r in conn.execute(text("SELECT key, name FROM offering WHERE org_id = :o ORDER BY name"), {"o": ctx.org_id}).mappings()]
    return {"items": [jsonable(r) for r in rows], "scenario_versions": [jsonable(s) for s in scen], "default_cutoff": iso(cut), "offerings": offerings,
            "can_prepare": ctx.can("reviews.manage"), "can_approve": ctx.can("reviews.approve"),
            "can_prepare_all": ctx.can_org("reviews.manage") and ctx.can_org("portfolio.read")}


@router.post("/leadership/reviews", status_code=201)
def prepare_review(body: dict = Body(...), ctx=CurrentCtx):
    ctx.require("reviews.manage")
    cadence = body.get("cadence")
    if cadence not in CADENCE_DAYS:
        raise ApiError(422, "INVALID_CADENCE", "cadence must be daily, weekly or monthly.", field="cadence")
    scope = body.get("scope") or ["all"]
    with engine.begin() as conn:
        known = set(conn.execute(text("SELECT key FROM offering WHERE org_id = :o"), {"o": ctx.org_id}).scalars())
        if scope != ["all"] and not set(scope) <= known:
            raise ApiError(422, "INVALID_SCOPE", "Unknown offering in scope.", field="scope")
        if not (_covers(conn, ctx, "reviews.manage", scope) and _covers(conn, ctx, "portfolio.read", scope)):
            raise ApiError(403, "FORBIDDEN", "You can prepare reviews only for offerings where you hold review and portfolio access.",
                           capability="reviews.manage")
        cut = parse_time(body.get("cutoff"), "cutoff") or default_cutoff(conn, ctx.org_id)
        if cut > utcnow():
            raise ApiError(422, "FUTURE_CUTOFF", "The cut-off cannot be in the future.", field="cutoff")
        svids = body.get("scenario_version_ids") or []
        if svids and not (ctx.can_org("scenarios.read") or ctx.can_org("scenarios.manage")):
            raise ApiError(403, "FORBIDDEN", "Linking scenarios needs organization-wide scenario access.", capability="scenarios.read")
        for v in svids:
            _uuid(v, "scenario version")
            if not conn.execute(text("SELECT 1 FROM scenario_version WHERE id = :v AND org_id = :o"), {"v": v, "o": ctx.org_id}).first():
                raise not_found("scenario version")
        card = scorecard(conn, ctx, cut, CADENCE_DAYS[cadence], scope)
        rid = str(uuid.uuid4())
        title = (body.get("title") or f"{cadence.title()} operating review · {cut.date().isoformat()}").strip()[:160]
        conn.execute(text("""INSERT INTO operating_review(id, org_id, title, cadence, window_days, cutoff, scope, scorecard, scenario_version_ids, created_by)
            VALUES (:id, :o, :t, :c, :w, :cut, :sc, CAST(:card AS jsonb), CAST(:sv AS uuid[]), :by)"""),
                     {"id": rid, "o": ctx.org_id, "t": title, "c": cadence, "w": CADENCE_DAYS[cadence], "cut": cut, "sc": scope,
                      "card": json.dumps(card), "sv": svids, "by": ctx.principal_id})
        audit(conn, ctx, "leadership.review.prepare", "operating_review", rid, after={"cadence": cadence, "cutoff": iso(cut), "scope": scope})
    return {"id": rid}


@router.get("/leadership/reviews/{rid}")
def review_detail(rid: str, ctx=CurrentCtx):
    _review_read(ctx)
    with engine.connect() as conn:
        r = _review(conn, ctx, rid)
        scen = [] if not (ctx.can_org("scenarios.read") or ctx.can_org("scenarios.manage")) else conn.execute(text("""
            SELECT v.id, v.version, s.id AS scenario_id, s.title, v.result->'totals' AS totals, v.baseline->'totals' AS baseline
            FROM scenario_version v JOIN scenario s ON s.id = v.scenario_id WHERE v.id = ANY(:ids)"""), {"ids": list(r["scenario_version_ids"])}).mappings().all()
        can_approve = _covers(conn, ctx, "reviews.approve", r["scope"])
        can_export = _covers(conn, ctx, "reviews.export", r["scope"])
        exports = conn.execute(text("""SELECT e.id, e.columns, e.removed_columns, e.rules_version, e.sha256, e.created_at, e.expires_at, p.display_name AS requested_by
            FROM export_artifact e JOIN principal p ON p.id = e.requested_by WHERE e.review_id = :r ORDER BY e.created_at DESC"""), {"r": r["id"]}).mappings().all()
    out = jsonable(r)
    return {"review": out, "scenarios": [jsonable(s) for s in scen], "exports": [jsonable(e) for e in exports], "export_columns": EXPORT_COLUMNS,
            "rules_version": RULES_VERSION, "can_approve": can_approve and r["state"] == "draft",
            "can_export": can_export and r["state"] == "approved", "linked_scenarios_visible": bool(scen) or not r["scenario_version_ids"]}


@router.post("/leadership/reviews/{rid}/approve")
def approve_review(rid: str, body: dict = Body(...), ctx=CurrentCtx):
    ctx.require("reviews.approve")
    note = (body.get("note") or "").strip()
    if len(note) < 5:
        raise ApiError(422, "REASON_REQUIRED", "Add an approval note.", field="note")
    with engine.begin() as conn:
        r = _review(conn, ctx, rid, lock=True)
        if not _covers(conn, ctx, "reviews.approve", r["scope"]):
            raise ApiError(403, "FORBIDDEN", "Approving this review needs review approval authority for every offering in its scope.", capability="reviews.approve")
        if r["state"] == "approved":
            raise ApiError(409, "ALREADY_APPROVED", "This review is already approved.")
        if body.get("expected_version") != r["version"]:
            raise ApiError(409, "STALE_VERSION", "The review changed since you loaded it.", current_version=r["version"])
        conn.execute(text("""UPDATE operating_review SET state = 'approved', version = version + 1, approved_by = :a, approved_at = now(), approval_note = :n
                             WHERE id = :id"""), {"a": ctx.principal_id, "n": note[:600], "id": r["id"]})
        audit(conn, ctx, "leadership.review.approve", "operating_review", r["id"], after={"cutoff": iso(r["cutoff"])})
    return {"id": rid, "state": "approved"}


def _csv(card, columns):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(columns)
    for r in card["rows"]:
        sla, rr = r["sla_compliance"], r["reassignment_rate"]
        vals = {"offering": r["offering"], "opened": r["opened"], "closed": r["closed"], "backlog": r["backlog"], "aged_backlog": r["aged_backlog"],
                "sla_compliance": "" if sla.get("value") is None else f"{sla['value']:.4f}", "sla_met": sla.get("numerator", ""),
                "sla_measured": sla.get("denominator", ""), "reassignment_rate": "" if rr.get("value") is None else f"{rr['value']:.4f}",
                "signals_raised": r["signals_raised"]}
        w.writerow([vals[c] for c in columns])
    return out.getvalue()


@router.post("/leadership/reviews/{rid}/exports", status_code=201)
def create_export(rid: str, body: dict = Body(default={}), ctx=CurrentCtx):
    ctx.require("reviews.export")
    asked = body.get("columns") or EXPORT_COLUMNS
    if not isinstance(asked, list):
        raise ApiError(422, "INVALID_COLUMNS", "columns must be a list.", field="columns")
    columns = [c for c in EXPORT_COLUMNS if c in asked]
    removed = sorted({str(c) for c in asked} - set(EXPORT_COLUMNS))
    if not columns:
        raise ApiError(422, "NO_ALLOWED_COLUMNS", "None of the requested columns may be exported.", removed_columns=removed)
    with engine.begin() as conn:
        r = _review(conn, ctx, rid)
        if not _covers(conn, ctx, "reviews.export", r["scope"]):
            raise ApiError(403, "FORBIDDEN", "Exporting this review needs export authority for every offering in its scope.", capability="reviews.export")
        if r["state"] != "approved":
            raise ApiError(409, "NOT_APPROVED", "Only an approved review can be exported.")
        content = _csv(r["scorecard"], columns)
        eid = str(uuid.uuid4())
        sha = hashlib.sha256(content.encode()).hexdigest()
        conn.execute(text("""INSERT INTO export_artifact(id, org_id, review_id, requested_by, format, rules_version, columns, removed_columns, content, sha256, expires_at)
            VALUES (:id, :o, :r, :by, 'csv', :rv, :c, :rm, :content, :sha, :exp)"""),
                     {"id": eid, "o": ctx.org_id, "r": r["id"], "by": ctx.principal_id, "rv": RULES_VERSION, "c": columns, "rm": removed,
                      "content": content, "sha": sha, "exp": utcnow() + EXPORT_TTL})
        audit(conn, ctx, "leadership.export.create", "operating_review", r["id"], after={"export_id": eid, "columns": columns, "removed": removed})
    return {"id": eid, "columns": columns, "removed_columns": removed, "sha256": sha}


@router.get("/leadership/exports/{eid}")
def download(eid: str, ctx=CurrentCtx):
    ctx.require("reviews.export")  # re-checked against CURRENT grants at download time
    _uuid(eid, "export")
    with engine.begin() as conn:
        e = conn.execute(text("""SELECT e.*, r.scope FROM export_artifact e JOIN operating_review r ON r.id = e.review_id
                                  WHERE e.id = :id AND e.org_id = :o"""), {"id": eid, "o": ctx.org_id}).mappings().one_or_none()
        if e is None:
            raise not_found("export")
        if not _covers(conn, ctx, "reviews.export", e["scope"]):  # CURRENT grants, for every offering in the review's scope
            raise ApiError(403, "FORBIDDEN", "Your current access does not cover this review's scope.", capability="reviews.export")
        if e["expires_at"] <= utcnow():
            raise ApiError(410, "EXPORT_EXPIRED", "This export has expired. Create a new one from the approved review.")
        audit(conn, ctx, "leadership.export.download", "export_artifact", eid, after={"sha256": e["sha256"]})
    return Response(e["content"], media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="operating-review-{eid[:8]}.csv"',
                                                                  "X-Content-SHA256": e["sha256"], "X-Export-Rules": e["rules_version"]})
