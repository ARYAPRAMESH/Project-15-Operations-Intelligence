"""P03 · Portfolio Intelligence Centre (deterministic; no AI).

Every measure is computed from the as-of-cutoff projection: for each record, the
latest *accepted* observation whose provider version is <= cutoff. Clocks are
elapsed 24x7 hours minus pause intervals reconstructed from status events, and a
pause-adjusted clock is only computed when event coverage spans the record's
lifetime; otherwise the record is excluded with a reason (never counted as zero).
Measures below the policy's minimum denominator are reported as unavailable.
"""
import json
import statistics
import uuid
from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Body
from sqlalchemy import text

from app.core import (ApiError, CurrentCtx, audit, clamp_limit, decode_cursor, encode_cursor, iso, jsonable,
                      not_found, parse_time, utcnow)
from app.db import engine

router = APIRouter(prefix="/api/v1")
DEFINITION_VERSION = "metrics-v1"
RULE_VERSION = "signals-v1"
AGE_BUCKETS = [("< 1 day", 24), ("1–3 days", 72), ("3–7 days", 168), ("7–30 days", 720), ("> 30 days", None)]
PRIORITIES = ["P1", "P2", "P3", "P4"]


# ------------------------------------------------------------------ policy
def load_policy(conn, org_id, policy_id=None):
    row = conn.execute(text(f"""SELECT p.*, pr.display_name AS created_by_name FROM measurement_policy p
        LEFT JOIN principal pr ON pr.id = p.created_by WHERE p.org_id = :o AND
        {"p.id = :pid" if policy_id else "p.status = 'current'"}"""), {"o": org_id, "pid": policy_id}).mappings().one_or_none()
    if row is None:
        raise ApiError(409, "NO_MEASUREMENT_POLICY", "No measurement policy is configured for this organization.")
    return dict(row)


def policy_public(p):
    return {"id": str(p["id"]), "version": p["version"], "label": p["label"], "provenance": p["provenance"],
            "timezone": p["timezone"], "clock": p["clock"], "targets": p["targets"],
            "pause_statuses": list(p["pause_statuses"]), "rules": p["rules"], "status": p["status"],
            "created_at": iso(p["created_at"]), "created_by": p.get("created_by_name"), "note": p.get("note")}


# ------------------------------------------------------------------ facts as of cutoff
def default_cutoff(conn, org_id):
    """The data cut-off: end of the latest complete event coverage, else the latest provider version (never future)."""
    row = conn.execute(text("""SELECT (SELECT max(upper(covered)) FROM event_coverage WHERE org_id = :o) AS cov,
                                      (SELECT max(provider_version) FROM source_record WHERE org_id = :o) AS pv"""),
                       {"o": org_id}).mappings().one()
    candidates = [c for c in (row["cov"], row["pv"]) if c is not None]
    return min(max(candidates), utcnow()) if candidates else utcnow()


def load_facts(conn, org_id, cutoff, offering_ids=None):
    """Each record as of `cutoff`: its latest accepted observation with provider version <= cutoff, attributed to the
    offering recorded IN THAT observation (not the record's current offering), so historical cut-offs keep historical
    ownership and offering scope (P02-FIND-003 carried into portfolio aggregates). The scope filter is applied after
    the as-of observation is chosen, so an earlier in-scope observation never stands in for a later out-of-scope one."""
    rows = conn.execute(text("""
        SELECT * FROM (
            SELECT DISTINCT ON (o.record_id) r.id, r.source_id, r.record_type, f.id AS offering_id, r.namespace,
                   o.payload, o.provider_version
            FROM record_observation o JOIN source_record r ON r.id = o.record_id
            LEFT JOIN offering f ON f.org_id = o.org_id AND f.key = o.payload->>'offering_key'
            WHERE o.org_id = :o AND o.disposition = 'accepted' AND o.provider_version <= :cut
            ORDER BY o.record_id, o.provider_version DESC
        ) asof
        WHERE asof.offering_id IS NOT NULL
          AND (CAST(:ids AS uuid[]) IS NULL OR asof.offering_id = ANY(CAST(:ids AS uuid[])))
    """), {"o": org_id, "cut": cutoff, "ids": offering_ids}).mappings().all()
    records = []
    for r in rows:
        p = r["payload"]
        records.append({"id": str(r["id"]), "source_id": r["source_id"], "record_type": r["record_type"],
                        "offering_id": str(r["offering_id"]), "key": (r["namespace"], r["record_type"], r["source_id"]),
                        "priority": p.get("priority"), "state_class": p["state_class"], "status": p["status"],
                        "opened_at": parse_time(p["opened_at"]), "closed_at": parse_time(p.get("closed_at")),
                        "provider_version": r["provider_version"]})
    events = defaultdict(list)
    for e in conn.execute(text("""SELECT namespace, record_type, source_id, event_at, event_type, from_value, to_value
            FROM record_event WHERE org_id = :o AND event_at <= :cut ORDER BY event_at, event_key"""),
                          {"o": org_id, "cut": cutoff}).mappings():
        events[(e["namespace"], e["record_type"], e["source_id"])].append(dict(e))
    coverage = [(c["lo"], c["hi"]) for c in conn.execute(text(
        "SELECT lower(covered) AS lo, upper(covered) AS hi FROM event_coverage WHERE org_id = :o"), {"o": org_id}).mappings()]
    # Freshness: the latest source update among the in-scope records as of the cut-off (same attribution as above).
    latest = max((r["provider_version"] for r in records), default=None)
    return records, events, coverage, latest


def covered(coverage, start, end):
    return any(lo is not None and lo <= start and (hi is None or end <= hi) for lo, hi in coverage)


def clock(rec, end, evs, coverage, pause_statuses):
    """(clock_hours, paused_hours) or (None, reason)."""
    elapsed = (end - rec["opened_at"]).total_seconds() / 3600
    if not pause_statuses:
        return elapsed, 0.0
    if not covered(coverage, rec["opened_at"], end):
        return None, "no_event_coverage"
    paused, since = 0.0, None
    for e in evs:
        if e["event_type"] != "status" or e["event_at"] > end:
            continue
        if e["to_value"] in pause_statuses and since is None:
            since = e["event_at"]
        elif since is not None and e["to_value"] not in pause_statuses:
            paused += (e["event_at"] - since).total_seconds() / 3600
            since = None
    if since is not None:
        paused += (end - since).total_seconds() / 3600
    return max(elapsed - paused, 0.0), paused


# ------------------------------------------------------------------ measures
def compute(records, events, coverage, policy, cutoff, window_days, keep=False):
    """Return (metrics, contributors). contributors maps measure -> list of evidence rows when keep=True."""
    rules, targets, pauses = policy["rules"], policy["targets"], list(policy["pause_statuses"])
    min_n = int(rules.get("min_denominator", 10))
    start = cutoff - timedelta(days=window_days)
    contrib = defaultdict(list)

    def add(measure, rec, **extra):
        if keep:
            contrib[measure].append({"id": rec["id"], "source_id": rec["source_id"], "record_type": rec["record_type"],
                                     "priority": rec["priority"], "opened_at": iso(rec["opened_at"]),
                                     "closed_at": iso(rec["closed_at"]), **extra})

    opened = {"incident": 0, "case": 0}
    closed_n, durations = 0, []
    sla = {"met": 0, "breached": 0, "excluded": defaultdict(int)}
    by_priority = {p: {"met": 0, "breached": 0} for p in PRIORITIES}
    backlog, aged, ages = 0, 0, [0] * len(AGE_BUCKETS)
    open_breached, open_unavailable = 0, 0
    reassigned, reassign_base, reassign_uncovered = 0, 0, 0
    aged_hours = 24 * int(rules.get("aged_backlog_days", 7))
    for rec in records:
        evs = events.get(rec["key"], [])
        target = targets.get(rec["record_type"], {}).get(rec["priority"] or "")
        if start < rec["opened_at"] <= cutoff:
            opened[rec["record_type"]] += 1
            add("opened", rec)
        is_closed = rec["state_class"] == "closed" and rec["closed_at"] is not None and rec["closed_at"] <= cutoff
        if is_closed and start < rec["closed_at"] <= cutoff:
            closed_n += 1
            hours = (rec["closed_at"] - rec["opened_at"]).total_seconds() / 3600
            durations.append(hours)
            add("closed", rec, elapsed_hours=round(hours, 2))
            if target is None:
                reason = "missing_priority" if not rec["priority"] else "no_target"
                sla["excluded"][reason] += 1
                add("sla_excluded", rec, reason=reason)
            else:
                c, paused = clock(rec, rec["closed_at"], evs, coverage, pauses)
                if c is None:
                    sla["excluded"][paused] += 1
                    add("sla_excluded", rec, reason=paused)
                else:
                    outcome = "met" if c <= target else "breached"
                    sla[outcome] += 1
                    by_priority[rec["priority"]][outcome] += 1
                    add(f"sla_{outcome}", rec, clock_hours=round(c, 2), paused_hours=round(paused, 2), target_hours=target)
            if covered(coverage, rec["opened_at"], rec["closed_at"]):
                reassign_base += 1
                if any(e["event_type"] == "assignment" for e in evs):
                    reassigned += 1
                    add("reassigned", rec, transfers=sum(e["event_type"] == "assignment" for e in evs))
            else:
                reassign_uncovered += 1
        elif not is_closed and rec["opened_at"] <= cutoff:
            backlog += 1
            age = (cutoff - rec["opened_at"]).total_seconds() / 3600
            for i, (_, upper) in enumerate(AGE_BUCKETS):
                if upper is None or age < upper:
                    ages[i] += 1
                    break
            add("backlog", rec, age_hours=round(age, 1), status=rec["status"])
            if age >= aged_hours:
                aged += 1
                add("aged_backlog", rec, age_hours=round(age, 1))
            if target is not None:
                c, paused = clock(rec, cutoff, evs, coverage, pauses)
                if c is None:
                    open_unavailable += 1
                elif c > target:
                    open_breached += 1
                    add("open_breached", rec, clock_hours=round(c, 2), target_hours=target)

    measured = sla["met"] + sla["breached"]

    def ratio(num, den, reason="insufficient_sample"):
        if den < min_n:
            return {"value": None, "numerator": num, "denominator": den, "status": "unavailable", "reason": reason}
        return {"value": round(num / den, 4), "numerator": num, "denominator": den, "status": "ok"}

    metrics = {
        "window": {"start": iso(start), "end": iso(cutoff), "days": window_days},
        "opened": sum(opened.values()), "opened_by_type": opened, "closed": closed_n,
        "backlog": backlog, "aged_backlog": aged, "aging": [{"bucket": b[0], "count": n} for b, n in zip(AGE_BUCKETS, ages)],
        "sla_compliance": ratio(sla["met"], measured) | {"excluded": dict(sla["excluded"]), "breached": sla["breached"]},
        "sla_by_priority": {p: ratio(v["met"], v["met"] + v["breached"]) for p, v in by_priority.items()},
        "open_breached": open_breached, "open_clock_unavailable": open_unavailable,
        "median_resolution_hours": ({"value": round(statistics.median(durations), 2), "n": len(durations), "status": "ok"}
                                    if len(durations) >= min_n else
                                    {"value": None, "n": len(durations), "status": "unavailable", "reason": "insufficient_sample"}),
        "reassignment_rate": (ratio(reassigned, reassign_base, "no_event_coverage" if reassign_base == 0 else "insufficient_sample")
                              | {"uncovered": reassign_uncovered}),
        "aged_backlog_share": ratio(aged, backlog) if backlog else {"value": 0.0 if backlog == 0 else None, "numerator": 0,
                                                                    "denominator": 0, "status": "ok"},
    }
    return metrics, contrib


def detect_signals(cur, base, rules):
    """Rule-based signals comparing a window with the preceding window under the SAME policy."""
    min_n = int(rules.get("min_denominator", 10))
    out = []

    def push(kind, status, severity, detail):
        out.append({"kind": kind, "status": status, "severity": severity, "detail": detail})

    ratio_rule = float(rules.get("demand_ratio", 1.3))
    if base["opened"] < min_n or cur["opened"] < min_n:
        push("demand_increase", "suppressed_low_sample", "low", {"current": cur["opened"], "baseline": base["opened"], "min_denominator": min_n})
    elif cur["opened"] / base["opened"] >= ratio_rule:
        r = cur["opened"] / base["opened"]
        push("demand_increase", "raised", "high" if r >= ratio_rule * 1.5 else "medium",
             {"current": cur["opened"], "baseline": base["opened"], "ratio": round(r, 2), "threshold": ratio_rule})
    c, b = cur["sla_compliance"], base["sla_compliance"]
    drop_rule = float(rules.get("sla_drop_pts", 0.10))
    if c["value"] is None or b["value"] is None:
        push("sla_deterioration", "suppressed_low_sample" if "insufficient" in (c.get("reason") or b.get("reason") or "") else "unavailable",
             "low", {"current": c, "baseline": b, "min_denominator": min_n})
    elif b["value"] - c["value"] >= drop_rule:
        d = b["value"] - c["value"]
        push("sla_deterioration", "raised", "high" if d >= 2 * drop_rule else "medium",
             {"current": c["value"], "baseline": b["value"], "drop": round(d, 4), "threshold": drop_rule})
    share_rule = float(rules.get("aged_backlog_share", 0.25))
    s = cur["aged_backlog_share"]
    if cur["backlog"] and cur["backlog"] < min_n:
        push("aged_backlog", "suppressed_low_sample", "low", {"backlog": cur["backlog"], "min_denominator": min_n})
    elif s["value"] is not None and s["value"] >= share_rule:
        push("aged_backlog", "raised", "high" if s["value"] >= 2 * share_rule else "medium",
             {"aged": cur["aged_backlog"], "backlog": cur["backlog"], "share": s["value"], "threshold": share_rule})
    rr, rr_rule = cur["reassignment_rate"], float(rules.get("reassignment_rate", 0.25))
    if rr["value"] is None:
        push("reassignment_high", "suppressed_low_sample" if rr.get("reason") == "insufficient_sample" else "unavailable",
             "low", {"current": rr})
    elif rr["value"] >= rr_rule:
        push("reassignment_high", "raised", "high" if rr["value"] >= 1.5 * rr_rule else "medium",
             {"rate": rr["value"], "numerator": rr["numerator"], "denominator": rr["denominator"], "threshold": rr_rule})
    return out


SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}
SIGNAL_LABELS = {"demand_increase": "Demand increase", "sla_deterioration": "SLA compliance deterioration",
                 "aged_backlog": "Aged backlog", "reassignment_high": "High reassignment rate"}


# ------------------------------------------------------------------ snapshot orchestration
def visible_offerings(conn, ctx, key=None, cap="portfolio.read"):
    """Offerings in the scope of `cap` (P01-FIND-001: each capability keeps the scope of the grant conferring it)."""
    clause, params = ctx.scope_sql("f.id", cap=cap)
    rows = conn.execute(text(f"""
        SELECT f.id, f.key, f.name, v.criticality FROM offering f
        LEFT JOIN offering_version v ON v.offering_id = f.id AND v.valid @> now()
        WHERE f.org_id = :o AND {clause} AND (CAST(:k AS text) IS NULL OR f.key = :k) ORDER BY f.name
    """), {"o": ctx.org_id, "k": key, **params}).mappings().all()
    return [dict(r) for r in rows]


def build(conn, ctx, cutoff, window_days, offerings, policy, persist=True):
    ids = [str(o["id"]) for o in offerings]
    records, events, coverage, latest = load_facts(conn, ctx.org_id, cutoff, ids)
    by_off = defaultdict(list)
    for r in records:
        by_off[r["offering_id"]].append(r)
    results = []
    for o in offerings:
        recs = by_off.get(str(o["id"]), [])
        cur, _ = compute(recs, events, coverage, policy, cutoff, window_days)
        base, _ = compute(recs, events, coverage, policy, cutoff - timedelta(days=window_days), window_days)
        signals = detect_signals(cur, base, policy["rules"])
        cov = {"event_coverage": [[iso(lo), iso(hi)] for lo, hi in coverage],
               "records_as_of_cutoff": len(recs),
               "latest_source_update": iso(max((r["provider_version"] for r in recs), default=None))}
        snap_id = None
        if persist:
            snap_id = conn.execute(text("""
                INSERT INTO metric_snapshot(id, org_id, offering_id, cutoff, window_days, policy_id, definition_version, metrics, coverage)
                VALUES (gen_random_uuid(), :o, :f, :cut, :w, :p, :dv, CAST(:m AS jsonb), CAST(:c AS jsonb))
                ON CONFLICT (org_id, offering_id, cutoff, window_days, policy_id, definition_version) DO NOTHING RETURNING id
            """), {"o": ctx.org_id, "f": o["id"], "cut": cutoff, "w": window_days, "p": policy["id"], "dv": DEFINITION_VERSION,
                   "m": json.dumps({"current": cur, "baseline": base}), "c": json.dumps(cov)}).scalar_one_or_none()
            if snap_id is None:
                snap_id = conn.execute(text("""SELECT id FROM metric_snapshot WHERE org_id = :o AND offering_id = :f AND cutoff = :cut
                    AND window_days = :w AND policy_id = :p AND definition_version = :dv"""),
                                       {"o": ctx.org_id, "f": o["id"], "cut": cutoff, "w": window_days, "p": policy["id"],
                                        "dv": DEFINITION_VERSION}).scalar_one()
            for s in signals:
                conn.execute(text("""INSERT INTO signal(id, org_id, snapshot_id, offering_id, kind, status, severity, ordinal, rule_version, detail)
                    VALUES (gen_random_uuid(), :o, :s, :f, :k, :st, :sev, 0, :rv, CAST(:d AS jsonb)) ON CONFLICT DO NOTHING"""),
                             {"o": ctx.org_id, "s": snap_id, "f": o["id"], "k": s["kind"], "st": s["status"], "sev": s["severity"],
                              "rv": RULE_VERSION, "d": json.dumps(s["detail"])})
        results.append({"offering": {"id": str(o["id"]), "key": o["key"], "name": o["name"], "criticality": o["criticality"]},
                        "snapshot_id": str(snap_id) if snap_id else None, "current": cur, "baseline": base,
                        "signals": signals, "coverage": cov})
    return results, latest, coverage


def freshness(cutoff, latest, policy):
    hours = policy["rules"].get("freshness_hours", 48)
    if latest is None:
        return {"status": "no_data", "latest_source_update": None, "age_hours": None, "threshold_hours": hours}
    age = (cutoff - latest).total_seconds() / 3600
    return {"status": "stale" if age > hours else "fresh", "latest_source_update": iso(latest), "age_hours": round(age, 1),
            "threshold_hours": hours}


def pooled(results, path):
    num = sum(r["current"][path]["numerator"] for r in results)
    den = sum(r["current"][path]["denominator"] for r in results)
    return {"value": round(num / den, 4) if den else None, "numerator": num, "denominator": den,
            "status": "ok" if den else "unavailable"}


def resolve_cutoff(conn, ctx, cutoff):
    cut = parse_time(cutoff, "cutoff") if cutoff else default_cutoff(conn, ctx.org_id)
    if cut > utcnow():
        raise ApiError(422, "INVALID_CUTOFF", "The cut-off cannot be in the future.", field="cutoff")
    return cut


def window_arg(window):
    try:
        w = int(window or 28)
    except ValueError:
        raise ApiError(422, "INVALID_WINDOW", "window must be a number of days.")
    if w not in (7, 14, 28, 56, 91):
        raise ApiError(422, "INVALID_WINDOW", "window must be one of 7, 14, 28, 56 or 91 days.")
    return w


def summarize(conn, ctx, cut, w, policy, persist=True, caps=("portfolio.read",)):
    """Portfolio over the offerings where the caller holds EVERY capability in `caps` (a brief adds briefs.manage)."""
    offerings = visible_offerings(conn, ctx)
    for cap in caps[1:]:
        offerings = [o for o in offerings if ctx.can(cap, o["id"])]
    org_wide = all(ctx.can_org(cap) for cap in caps)
    results, latest, coverage = build(conn, ctx, cut, w, offerings, policy, persist)
    ranked = sorted(((r["offering"], s) for r in results for s in r["signals"] if s["status"] == "raised"),
                    key=lambda x: (SEVERITY_RANK[x[1]["severity"]], x[0]["name"], x[1]["kind"]))
    totals = {
        "opened": sum(r["current"]["opened"] for r in results), "closed": sum(r["current"]["closed"] for r in results),
        "backlog": sum(r["current"]["backlog"] for r in results), "aged_backlog": sum(r["current"]["aged_backlog"] for r in results),
        "open_breached": sum(r["current"]["open_breached"] for r in results),
        "sla_compliance": pooled(results, "sla_compliance"), "reassignment_rate": pooled(results, "reassignment_rate"),
        "baseline_opened": sum(r["baseline"]["opened"] for r in results),
        "baseline_sla_compliance": {"value": (lambda n, d: round(n / d, 4) if d else None)(
            sum(r["baseline"]["sla_compliance"]["numerator"] for r in results),
            sum(r["baseline"]["sla_compliance"]["denominator"] for r in results))},
        "sla_excluded": sum(sum(r["current"]["sla_compliance"]["excluded"].values()) for r in results),
    }
    return {"cutoff": iso(cut), "window_days": w, "definition_version": DEFINITION_VERSION, "rule_version": RULE_VERSION,
            "policy": policy_public(policy), "freshness": freshness(cut, latest, policy),
            "scope": "organization" if org_wide else "restricted", "totals": totals,
            "offerings": results, "signals": [{"offering": o, **s, "label": SIGNAL_LABELS[s["kind"]], "ordinal": i + 1}
                                              for i, (o, s) in enumerate(ranked)]}


# ------------------------------------------------------------------ endpoints
@router.get("/portfolio/summary")
def summary(cutoff: str | None = None, window: str | None = None, ctx=CurrentCtx):
    ctx.require("portfolio.read")
    with engine.begin() as conn:
        cut, w = resolve_cutoff(conn, ctx, cutoff), window_arg(window)
        return summarize(conn, ctx, cut, w, load_policy(conn, ctx.org_id))


@router.get("/portfolio/signals")
def signals(cutoff: str | None = None, window: str | None = None, ctx=CurrentCtx):
    s = summary(cutoff, window, ctx)
    suppressed = [{"offering": r["offering"], **x, "label": SIGNAL_LABELS[x["kind"]]} for r in s["offerings"]
                  for x in r["signals"] if x["status"] != "raised"]
    return {"cutoff": s["cutoff"], "window_days": s["window_days"], "rule_version": RULE_VERSION, "policy": s["policy"],
            "raised": s["signals"], "not_evaluated": suppressed}


def trend(conn, ctx, cut, policy, offerings, weeks=12):
    """Weekly points, each computed from the true as-of state at that week's end."""
    ids = [str(o["id"]) for o in offerings]
    points = []
    for k in range(weeks - 1, -1, -1):
        end = cut - timedelta(days=7 * k)
        records, events, coverage, _ = load_facts(conn, ctx.org_id, end, ids)
        m, _ = compute(records, events, coverage, policy, end, 7)
        points.append({"week_ending": iso(end), "opened": m["opened"], "closed": m["closed"], "backlog": m["backlog"],
                       "sla_compliance": m["sla_compliance"]["value"], "sla_denominator": m["sla_compliance"]["denominator"]})
    return points


@router.get("/portfolio/trends")
def trends(cutoff: str | None = None, offering: str | None = None, weeks: str | None = None, ctx=CurrentCtx):
    ctx.require("portfolio.read")
    n = clamp_limit(weeks, 12, 26)
    with engine.connect() as conn:
        cut = resolve_cutoff(conn, ctx, cutoff)
        offerings = visible_offerings(conn, ctx, offering)
        if offering and not offerings:
            raise not_found("offering")
        policy = load_policy(conn, ctx.org_id)
        return {"cutoff": iso(cut), "offering": offering, "policy_version": policy["version"],
                "points": trend(conn, ctx, cut, policy, offerings, n)}


@router.get("/portfolio/offerings/{key}/metrics")
def offering_metrics(key: str, cutoff: str | None = None, window: str | None = None, ctx=CurrentCtx):
    ctx.require("portfolio.read")
    with engine.begin() as conn:
        offerings = visible_offerings(conn, ctx, key)
        if not offerings:
            raise not_found("offering")
        cut, w = resolve_cutoff(conn, ctx, cutoff), window_arg(window)
        policy = load_policy(conn, ctx.org_id)
        results, latest, _ = build(conn, ctx, cut, w, offerings, policy)
        return {"cutoff": iso(cut), "window_days": w, "policy": policy_public(policy), "definition_version": DEFINITION_VERSION,
                "freshness": freshness(cut, latest, policy), **results[0],
                "trend": trend(conn, ctx, cut, policy, offerings, 12)}


EVIDENCE_MEASURES = {"opened", "closed", "backlog", "aged_backlog", "sla_met", "sla_breached", "sla_excluded",
                     "open_breached", "reassigned"}


@router.get("/portfolio/metrics/{snapshot_id}/evidence")
def evidence(snapshot_id: str, measure: str, cursor: str | None = None, limit: str | None = None, ctx=CurrentCtx):
    ctx.require("portfolio.read")
    if measure not in EVIDENCE_MEASURES:
        raise ApiError(422, "UNKNOWN_MEASURE", "Unknown measure.", allowed=sorted(EVIDENCE_MEASURES))
    try:
        uuid.UUID(snapshot_id)
    except ValueError:
        raise not_found("metric snapshot")
    with engine.connect() as conn:
        snap = conn.execute(text("""SELECT s.*, f.key, f.name FROM metric_snapshot s JOIN offering f ON f.id = s.offering_id
                                    WHERE s.id = :id AND s.org_id = :o"""), {"id": snapshot_id, "o": ctx.org_id}).mappings().one_or_none()
        if snap is None or not ctx.can("portfolio.read", snap["offering_id"]):
            raise not_found("metric snapshot")
        policy = load_policy(conn, ctx.org_id, snap["policy_id"])
        records, events, coverage, _ = load_facts(conn, ctx.org_id, snap["cutoff"], [str(snap["offering_id"])])
        _, contrib = compute(records, events, coverage, policy, snap["cutoff"], snap["window_days"], keep=True)
    rows = sorted(contrib.get(measure, []), key=lambda r: (r["opened_at"], r["source_id"]))
    lim = clamp_limit(limit, 50, 200)
    offset = decode_cursor(cursor) or 0
    page = rows[offset:offset + lim]
    return {"snapshot_id": snapshot_id, "offering": {"key": snap["key"], "name": snap["name"]}, "measure": measure,
            "cutoff": iso(snap["cutoff"]), "window_days": snap["window_days"], "policy_version": policy["version"],
            "total": len(rows), "items": page,
            "next_cursor": encode_cursor(offset + lim) if offset + lim < len(rows) else None}


# ------------------------------------------------------------------ policies
@router.get("/portfolio/policies")
def policies(ctx=CurrentCtx):
    ctx.require("portfolio.read")
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT p.*, pr.display_name AS created_by_name FROM measurement_policy p
            LEFT JOIN principal pr ON pr.id = p.created_by WHERE p.org_id = :o ORDER BY p.version DESC"""),
                            {"o": ctx.org_id}).mappings().all()
    return {"items": [policy_public(dict(r)) for r in rows], "can_manage": ctx.can_org("policy.manage")}


@router.post("/portfolio/policies", status_code=201)
def new_policy(body: dict = Body(...), ctx=CurrentCtx):
    # The measurement policy applies to the whole organization, so a new version needs organization-level authority.
    ctx.require_org("policy.manage")
    with engine.begin() as conn:
        cur = conn.execute(text("SELECT * FROM measurement_policy WHERE org_id = :o AND status = 'current' FOR UPDATE"),
                           {"o": ctx.org_id}).mappings().one()
        if body.get("expected_version") != cur["version"]:
            raise ApiError(409, "STALE_VERSION", "The policy changed since you loaded it.", current_version=cur["version"])
        targets = body.get("targets", cur["targets"])
        for rtype, prios in targets.items():
            if rtype not in ("incident", "case") or not all(p in PRIORITIES and isinstance(h, (int, float)) and 0 < h <= 10000
                                                            for p, h in prios.items()):
                raise ApiError(422, "INVALID_TARGETS", "Targets must map incident/case → P1–P4 → positive hours.")
        rules = {**cur["rules"], **(body.get("rules") or {})}
        pauses = body.get("pause_statuses", list(cur["pause_statuses"]))
        if not set(pauses) <= {"on_hold"}:
            raise ApiError(422, "INVALID_PAUSE_STATUSES", "Only the canonical status on_hold can pause the clock.")
        conn.execute(text("UPDATE measurement_policy SET status = 'superseded' WHERE id = :id"), {"id": cur["id"]})
        pid = str(uuid.uuid4())
        conn.execute(text("""INSERT INTO measurement_policy(id, org_id, version, label, provenance, timezone, clock, targets,
                                pause_statuses, rules, status, created_by, note)
                             VALUES (:id, :o, :v, :l, 'synthetic', :tz, :c, CAST(:t AS jsonb), :ps, CAST(:r AS jsonb), 'current', :by, :n)"""),
                     {"id": pid, "o": ctx.org_id, "v": cur["version"] + 1, "l": body.get("label") or cur["label"], "tz": cur["timezone"],
                      "c": cur["clock"], "t": json.dumps(targets), "ps": pauses, "r": json.dumps(rules), "by": ctx.principal_id,
                      "n": (body.get("note") or "")[:300] or None})
        audit(conn, ctx, "portfolio.policy.version", "measurement_policy", pid,
              before={"version": cur["version"]}, after={"version": cur["version"] + 1, "targets": targets})
    return {"id": pid, "version": cur["version"] + 1}


# ------------------------------------------------------------------ review briefs
@router.post("/review-briefs", status_code=201)
def create_brief(body: dict = Body(default={}), ctx=CurrentCtx):
    ctx.require("briefs.manage")
    with engine.begin() as conn:
        cut, w = resolve_cutoff(conn, ctx, body.get("cutoff")), window_arg(body.get("window"))
        policy = load_policy(conn, ctx.org_id)
        content = summarize(conn, ctx, cut, w, policy, caps=("portfolio.read", "briefs.manage"))
        bid = str(uuid.uuid4())
        title = (body.get("title") or f"Portfolio review · {cut:%d %b %Y}")[:160]
        scope = {"offering_ids": [r["offering"]["id"] for r in content["offerings"]], "scope": content["scope"]}
        conn.execute(text("""INSERT INTO review_brief(id, org_id, title, cutoff, window_days, policy_id, metric_set_version, scope, content, created_by)
                             VALUES (:id, :o, :t, :cut, :w, :p, :mv, CAST(:s AS jsonb), CAST(:c AS jsonb), :by)"""),
                     {"id": bid, "o": ctx.org_id, "t": title, "cut": cut, "w": w, "p": policy["id"],
                      "mv": f"{DEFINITION_VERSION}/{RULE_VERSION}", "s": json.dumps(scope), "c": json.dumps(content, default=str),
                      "by": ctx.principal_id})
        audit(conn, ctx, "review_brief.create", "review_brief", bid, after={"cutoff": iso(cut), "policy_version": policy["version"]})
    return {"id": bid}


def _brief_visible(ctx, scope):
    """A brief is visible only when every offering it covers is within the reader's portfolio.read scope."""
    return ctx.can_org("portfolio.read") or all(ctx.can("portfolio.read", i) for i in scope.get("offering_ids", []))


@router.get("/review-briefs")
def briefs(ctx=CurrentCtx):
    ctx.require("portfolio.read")
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT b.id, b.title, b.cutoff, b.window_days, b.metric_set_version, b.scope, b.created_at,
                   p.version AS policy_version, pr.display_name AS created_by,
                   b.content->'totals' AS totals, jsonb_array_length(b.content->'signals') AS signal_count
            FROM review_brief b JOIN measurement_policy p ON p.id = b.policy_id LEFT JOIN principal pr ON pr.id = b.created_by
            WHERE b.org_id = :o ORDER BY b.created_at DESC LIMIT 50"""), {"o": ctx.org_id}).mappings().all()
    return {"items": [jsonable(r) for r in rows if _brief_visible(ctx, r["scope"])], "can_create": ctx.can("briefs.manage")}


@router.get("/review-briefs/{brief_id}")
def brief(brief_id: str, ctx=CurrentCtx):
    ctx.require("portfolio.read")
    try:
        uuid.UUID(brief_id)
    except ValueError:
        raise not_found("review brief")
    with engine.connect() as conn:
        row = conn.execute(text("""SELECT b.*, p.version AS policy_version, pr.display_name AS created_by_name
            FROM review_brief b JOIN measurement_policy p ON p.id = b.policy_id LEFT JOIN principal pr ON pr.id = b.created_by
            WHERE b.id = :id AND b.org_id = :o"""), {"id": brief_id, "o": ctx.org_id}).mappings().one_or_none()
    if row is None or not _brief_visible(ctx, row["scope"]):
        raise not_found("review brief")
    return {"id": str(row["id"]), "title": row["title"], "cutoff": iso(row["cutoff"]), "window_days": row["window_days"],
            "policy_version": row["policy_version"], "metric_set_version": row["metric_set_version"],
            "created_at": iso(row["created_at"]), "created_by": row["created_by_name"], "content": row["content"]}
