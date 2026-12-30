"""Synthetic demonstration data for local development (idempotent; deterministic IDs).

All people, teams, offerings and tickets are fictional. Two organizations exist so
cross-organization isolation can be exercised. Later phases extend this module.
"""
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import text

from app.core import seed_id
from app.db import engine

ISSUER = "synthetic-local"
T0 = datetime(2025, 7, 1, tzinfo=timezone.utc)

ORGS = {"demo": "Northwind Demo Services", "other": "Contoso Sandbox Org"}
PERSONAS = [
    # org, subject, display name, title, role, scope offering
    ("demo", "admin@demo", "Dana Okafor", "IT Service Administrator", "org_admin", None),
    ("demo", "steward@demo", "Sam Rivera", "Service Data Steward", "data_steward", None),
    ("demo", "manager@demo", "Morgan Lee", "Head of Service Operations", "operations_manager", None),
    ("demo", "lead.identity@demo", "Priya Shah", "Identity Offering Lead", "offering_lead", "identity"),
    ("demo", "lead.developer@demo", "Noah Fischer", "Developer Platforms Lead", "offering_lead", "developer"),
    ("demo", "manager2@demo", "Taylor Brooks", "Service Operations Manager", "operations_manager", None),
    ("demo", "leader@demo", "Jordan Blake", "VP Technology Services", "leadership", None),
    ("demo", "auditor@demo", "Avery Chen", "Internal Auditor", "auditor", None),
    ("other", "admin@other", "Casey Novak", "Sandbox Administrator", "org_admin", None),
    ("other", "manager@other", "Riley Adams", "Sandbox Operations Manager", "operations_manager", None),
    ("other", "steward@other", "Jules Moreau", "Sandbox Data Steward", "data_steward", None),
]
TEAMS = {
    "demo": [("service-desk", "Global Service Desk", "support"), ("identity", "Identity Engineering", "resolver"),
             ("developer", "Developer Platform Engineering", "resolver"),
             ("shared", "Shared Platform Services", "resolver"), ("local", "Local Site Support", "resolver"),
             ("network", "Network Operations", "resolver"), ("workplace", "Digital Workplace", "resolver"),
             ("erp", "Finance Applications", "resolver"), ("field", "Field Services", "resolver")],
    "other": [("other-resolver", "Sandbox Resolver Group", "resolver"), ("other-desk", "Sandbox Desk", "support")],
}
# org, key, name, owner team, criticality, resolver teams
OFFERINGS = [
    ("demo", "identity", "Identity Access", "identity", "critical", ["identity", "shared"]),
    ("demo", "developer", "Developer Platforms", "developer", "high", ["developer", "shared"]),
    ("demo", "collaboration", "Collaboration Suite", "workplace", "medium", ["workplace", "local"]),
    ("demo", "network", "Network Connectivity", "network", "critical", ["network"]),
    ("demo", "erp", "Finance ERP", "erp", "high", ["erp", "shared"]),
    ("demo", "endpoint", "End-user Devices", "workplace", "medium", ["field", "local"]),
    ("other", "identity", "Identity Access", "other-resolver", "high", ["other-resolver"]),
]
TEAM_MEMBERS = [("demo", "identity", "lead.identity@demo"), ("demo", "service-desk", "manager@demo"),
                ("demo", "developer", "lead.developer@demo")]


def org_id(org):
    return seed_id("org", org)


def team_id(org, key):
    return seed_id(org, "team", key)


def offering_id(org, key):
    return seed_id(org, "offering", key)


def principal_id(subject):
    return seed_id("principal", subject)


def seed_identity(conn):
    for key, name in ORGS.items():
        conn.execute(text("INSERT INTO organization(id, key, name) VALUES (:id,:k,:n) ON CONFLICT DO NOTHING"),
                     {"id": org_id(key), "k": key, "n": name})
    for org, teams in TEAMS.items():
        for key, name, kind in teams:
            conn.execute(text("INSERT INTO team(id, org_id, key, name, kind) VALUES (:id,:o,:k,:n,:kind) "
                              "ON CONFLICT DO NOTHING"),
                         {"id": team_id(org, key), "o": org_id(org), "k": key, "n": name, "kind": kind})
    for org, key, name, owner, crit, resolvers in OFFERINGS:
        oid = offering_id(org, key)
        conn.execute(text("INSERT INTO offering(id, org_id, key, name) VALUES (:id,:o,:k,:n) ON CONFLICT DO NOTHING"),
                     {"id": oid, "o": org_id(org), "k": key, "n": name})
        exists = conn.execute(text("SELECT count(*) FROM offering_version WHERE offering_id=:f"),
                              {"f": oid}).scalar_one()
        if not exists:
            if org == "demo" and key == "identity":
                # Ownership history: the service desk owned Identity Access until 1 Jan 2026.
                periods = [("service-desk", T0, datetime(2026, 1, 1, tzinfo=timezone.utc)),
                           (owner, datetime(2026, 1, 1, tzinfo=timezone.utc), None)]
                conn.execute(text("UPDATE offering SET ownership_version = 2 WHERE id=:f"), {"f": oid})
            else:
                periods = [(owner, T0, None)]
            for i, (team, start, end) in enumerate(periods):
                conn.execute(text("""
                    INSERT INTO offering_version(id, org_id, offering_id, owner_team_id, criticality, valid)
                    VALUES (:id, :o, :f, :t, :c, tstzrange(:s, :e, '[)'))
                """), {"id": seed_id(org, "ofv", key, str(i)), "o": org_id(org), "f": oid,
                       "t": team_id(org, team), "c": crit, "s": start, "e": end})
            for team in resolvers:
                conn.execute(text("""
                    INSERT INTO resolver_relation(id, org_id, offering_id, resolver_team_id, valid)
                    VALUES (:id, :o, :f, :t, tstzrange(:s, NULL, '[)'))
                """), {"id": seed_id(org, "rr", key, team), "o": org_id(org), "f": oid,
                       "t": team_id(org, team), "s": T0})
    for org, subject, name, title, role, scope in PERSONAS:
        pid = principal_id(subject)
        conn.execute(text("INSERT INTO principal(id, issuer, subject, display_name) VALUES (:id,:i,:s,:n) "
                          "ON CONFLICT DO NOTHING"), {"id": pid, "i": ISSUER, "s": subject, "n": name})
        conn.execute(text("INSERT INTO membership(org_id, principal_id, title) VALUES (:o,:p,:t) "
                          "ON CONFLICT DO NOTHING"), {"o": org_id(org), "p": pid, "t": title})
        conn.execute(text("""
            INSERT INTO role_grant(id, org_id, principal_id, role, scope_type, scope_id, valid_from)
            VALUES (:id, :o, :p, :r, :st, :sid, :vf) ON CONFLICT DO NOTHING
        """), {"id": seed_id(org, "grant", subject, role), "o": org_id(org), "p": pid, "r": role,
               "st": "offering" if scope else "org", "sid": offering_id(org, scope) if scope else None,
               "vf": T0})
    for org, team, subject in TEAM_MEMBERS:
        conn.execute(text("INSERT INTO team_member(org_id, team_id, principal_id) VALUES (:o,:t,:p) "
                          "ON CONFLICT DO NOTHING"),
                     {"o": org_id(org), "t": team_id(org, team), "p": principal_id(subject)})


RECORD_MAPPING = {f: f for f in ("organization", "instance", "record_type", "source_id", "offering", "opened_at",
                                   "source_updated_at", "status", "resolver", "priority", "closed_at", "title", "category")}
EVENT_MAPPING = {f: f for f in ("organization", "instance", "record_type", "source_id", "event_id", "event_at",
                                  "event_type", "from_value", "to_value")}
FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _ingest(conn, org, profile_name, rows, filename, cutoff, coverage_from=None):
    from app.modules.intake import _profile, apply_batch, stage_rows
    ctx = SimpleNamespace(org_id=str(org_id(org)), org_key=org, principal_id=str(principal_id("steward@" + org)))
    pid = conn.execute(text("SELECT id FROM import_profile WHERE org_id=:o AND name=:n"),
                       {"o": ctx.org_id, "n": profile_name}).scalar_one()
    profile = _profile(conn, ctx, pid)
    batch_id, _ = stage_rows(conn, ctx, profile, rows, filename, cutoff, "seed:" + filename, source_kind="seed",
                             coverage_from=coverage_from)
    conn.execute(text("UPDATE import_batch SET state='committing' WHERE id=:id"), {"id": batch_id})
    apply_batch(conn, batch_id)


def _plus_minutes(stamp, minutes):
    return (datetime.fromisoformat(stamp.replace("Z", "+00:00")) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_operational(conn):
    """P02: synthetic source connection, versioned import profiles, supplied fixtures + generated history."""
    from app.synthetic_data import ANCHOR, DAYS, generate
    for org in ORGS:
        cid = seed_id(org, "connection", "synthetic")
        conn.execute(text("""INSERT INTO source_connection(id, org_id, namespace, kind, name)
                             VALUES (:id, :o, 'synthetic', 'upload', 'Synthetic uploads') ON CONFLICT DO NOTHING"""),
                     {"id": cid, "o": org_id(org)})
        for name, rtype, mapping in (("Work items · fixture contract", "work_item", RECORD_MAPPING),
                                     ("Record events · fixture contract", "event", EVENT_MAPPING)):
            pid = seed_id(org, "profile", rtype)
            conn.execute(text("""INSERT INTO import_profile(id, org_id, connection_id, name, record_type)
                                 VALUES (:id, :o, :c, :n, :rt) ON CONFLICT DO NOTHING"""),
                         {"id": pid, "o": org_id(org), "c": cid, "n": name, "rt": rtype})
            conn.execute(text("""INSERT INTO import_profile_version(id, org_id, profile_id, version, mapping)
                                 VALUES (:id, :o, :p, 1, CAST(:m AS jsonb)) ON CONFLICT DO NOTHING"""),
                         {"id": seed_id(org, "profile-v1", rtype), "o": org_id(org), "p": pid, "m": json.dumps(mapping)})
    if conn.execute(text("SELECT count(*) FROM import_batch")).scalar_one():
        return  # history already loaded; replays are covered by the canonical pipeline itself
    read = lambda name: list(csv.DictReader(open(FIXTURES / name, encoding="utf-8")))  # noqa: E731
    fixture_cutoff = datetime(2026, 11, 27, 23, 59, tzinfo=timezone.utc)
    _ingest(conn, "demo", "Work items · fixture contract", read("fixture_records.csv"), "fixture_records.csv", fixture_cutoff)
    _ingest(conn, "demo", "Record events · fixture contract", read("fixture_events.csv"), "fixture_events.csv",
            fixture_cutoff, coverage_from=datetime(2026, 11, 24, tzinfo=timezone.utc))
    records, events = generate()
    # Realistic delivery: an "opened" extract (each item as first reported) followed by the current-state extract,
    # so as-of-cutoff reconstruction for earlier weeks sees items that were still open at the time.
    first_seen = [{**r, "status": "New", "closed_at": "", "source_updated_at": _plus_minutes(r["opened_at"], 5)} for r in records]
    _ingest(conn, "demo", "Work items · fixture contract", first_seen, "synthetic-opened-q4.csv", ANCHOR)
    _ingest(conn, "demo", "Work items · fixture contract", records, "synthetic-history-q4.csv", ANCHOR)
    _ingest(conn, "demo", "Record events · fixture contract", events, "synthetic-events-q4.csv", ANCHOR,
            coverage_from=ANCHOR - timedelta(days=DAYS))
    # One equal-version contradiction, held for steward review (does not override the accepted projection).
    conflict = dict(records[-40]); conflict["status"] = "Closed" if conflict["status"] not in ("Closed", "Resolved") else "Open"
    if conflict["status"] == "Closed":
        conflict["closed_at"] = conflict["source_updated_at"]
    else:
        conflict["closed_at"] = ""
    _ingest(conn, "demo", "Work items · fixture contract", [conflict], "resend-from-desk.csv", ANCHOR)
    other = [{"organization": "other", "instance": "synthetic", "record_type": "incident", "source_id": "INC9001",
              "offering": "identity", "opened_at": "2026-12-01T09:00:00Z", "source_updated_at": "2026-12-02T09:00:00Z",
              "status": "Closed", "resolver": "other-resolver", "priority": "P3", "closed_at": "2026-12-02T09:00:00Z",
              "title": "Other-org synthetic incident", "category": "Access"}]
    _ingest(conn, "other", "Work items · fixture contract", other, "other-org.csv", ANCHOR)
    # Same supplied file in the other organization: only its own row is accepted (same source ID, isolated identity).
    _ingest(conn, "other", "Work items · fixture contract", read("fixture_records.csv"), "fixture_records.csv", fixture_cutoff)


SYNTHETIC_POLICY = {
    "label": "Synthetic SLA policy · demonstration only (not an approved production policy)",
    "targets": {"incident": {"P1": 8, "P2": 24, "P3": 72, "P4": 120}, "case": {"P1": 24, "P2": 48, "P3": 120, "P4": 240}},
    "pause_statuses": ["on_hold"],
    "rules": {"min_denominator": 10, "demand_ratio": 1.3, "sla_drop_pts": 0.10, "aged_backlog_days": 7,
              "aged_backlog_share": 0.25, "reassignment_rate": 0.25, "freshness_hours": 48,
              # P06 outcome measurement (configurable per Product Lead decision)
              "outcome_before_days": 28, "outcome_after_days": 28, "outcome_min_sample": 10,
              "outcome_eligible_priorities": ["P1", "P2", "P3", "P4"], "outcome_require_event_coverage": True,
              "outcome_min_coverage_share": 0.8, "outcome_max_mix_shift": 0.2, "outcome_min_effect": 0.05,
              "recurrence_window_days": 90, "recurrence_min_members": 5,
              # P07 small-group disclosure: aggregates below this size are suppressed for aggregate-only viewers
              "workforce_min_group": 3},
}


def seed_policy(conn):
    """P03: version 1 of the SYNTHETIC measurement policy for each organization."""
    for org in ORGS:
        conn.execute(text("""INSERT INTO measurement_policy(id, org_id, version, label, provenance, targets, pause_statuses, rules,
                                                            status, note)
                             VALUES (:id, :o, 1, :l, 'synthetic', CAST(:t AS jsonb), :ps, CAST(:r AS jsonb), 'current',
                                     'Seeded synthetic configuration for local demonstration.') ON CONFLICT DO NOTHING"""),
                     {"id": seed_id(org, "policy", "1"), "o": org_id(org), "l": SYNTHETIC_POLICY["label"],
                      "t": json.dumps(SYNTHETIC_POLICY["targets"]), "ps": SYNTHETIC_POLICY["pause_statuses"],
                      "r": json.dumps(SYNTHETIC_POLICY["rules"])})


AGENT_LIMITS = {"max_tool_calls": 10, "max_turns": 14, "max_total_tokens": 60000, "max_output_tokens": 1200, "timeout_seconds": 30}


def seed_agents(conn):
    """P04: server-side agent profiles (deployment configuration) and two demonstration investigations."""
    for org in ORGS:
        conn.execute(text("""INSERT INTO agent_profile(id, org_id, key, provider, model, limits, config, enabled, is_default, note)
            VALUES (:id, :o, 'fixture-offline', 'fixture', 'deterministic-fixture-v1', CAST(:l AS jsonb), '{"scenario": "normal"}', true, true,
                    'Offline deterministic adapter used for verification with synthetic data.') ON CONFLICT DO NOTHING"""),
                     {"id": seed_id(org, "agent", "fixture"), "o": org_id(org), "l": json.dumps(AGENT_LIMITS)})
        conn.execute(text("""INSERT INTO agent_profile(id, org_id, key, provider, model, endpoint_ref, secret_ref, limits, enabled, note)
            VALUES (:id, :o, 'live-http', 'openai_compatible', 'approved-model-pending', 'approved-llm', 'env:P15_LLM_API_KEY',
                    CAST(:l AS jsonb), false, 'Generic HTTP adapter. Live validation requires separate authorization; disabled.')
            ON CONFLICT DO NOTHING"""), {"id": seed_id(org, "agent", "live"), "o": org_id(org), "l": json.dumps(AGENT_LIMITS)})
    if conn.execute(text("SELECT count(*) FROM investigation_run")).scalar_one():
        return
    from app.modules.investigation import create_run
    for key, question in (("developer", "Why has SLA compliance for Developer Platforms deteriorated, and are resolver handoffs involved?"),
                          ("erp", "Is the high reassignment rate on Finance ERP linked to missed targets?")):
        create_run(conn, str(org_id("demo")), str(principal_id("manager@demo")), str(offering_id("demo", key)), question, "sla_deterioration")


def seed_decisions(conn):
    """P05: drain the demonstration investigations, accept them and record management decisions.

    Uses its own transactions (the API functions commit independently); replays are no-ops.
    """
    if conn.execute(text("SELECT count(*) FROM decision")).scalar_one():
        return
    from datetime import timedelta
    from app import jobs
    from app.core import principal_ctx, utcnow
    from app.modules.decisions import decide, transition
    from app.modules.investigation import apply_review, create_run
    o, me = str(org_id("demo")), str(principal_id("manager@demo"))
    with engine.begin() as c:
        create_run(c, o, me, str(offering_id("demo", "collaboration")),
                   "Are handoffs between Digital Workplace and Local Site Support delaying resolution?", "reassignment_rate")
        create_run(c, o, me, str(offering_id("demo", "network")), "Is rising demand on Network Connectivity putting SLA performance at risk?", "demand_spike")
    jobs.drain(["investigation"])
    with engine.begin() as c:
        ctx = principal_ctx(c, o, me)
        findings = {r.key: str(r.id) for r in c.execute(text(
            "SELECT o.key, f.id FROM finding f JOIN offering o ON o.id = f.offering_id WHERE f.org_id = :o"), {"o": o})}
    now = utcnow()
    for key in ("developer", "erp", "collaboration", "network"):
        if key not in findings:
            continue
        with engine.begin() as c:
            apply_review(c, ctx, findings[key], {"decision": "accept", "reason": "Citations checked against the source records.", "expected_revision": 1})
    plans = {"erp": ("Route ERP invoice incidents directly to Finance Applications", "erp", "in_progress", "Routing rule drafted with the service desk."),
             "collaboration": ("Joint triage rota for Digital Workplace and Local Site Support", "workplace", "blocked", "Waiting for Local Site Support roster confirmation.")}
    for key, (title, team, status, why) in plans.items():
        if key not in findings:
            continue
        with engine.begin() as c:
            res = decide(c, ctx, findings[key], {"kind": "approve", "reason": "Evidence supports a targeted routing change.", "expected_revision": 2,
                                                  "intervention": {"title": title, "owner_team": team, "due_at": (now + timedelta(days=14)).isoformat(),
                                                                   "review_at": (now + timedelta(days=42)).isoformat(),
                                                                   "owner": None}}, f"seed-approve-{key}")
        transition(res["intervention_id"], {"to": "in_progress", "reason": "Work started by the owner team.", "expected_version": 1}, ctx)
        if status == "blocked":
            transition(res["intervention_id"], {"to": "blocked", "reason": why, "expected_version": 2}, ctx)


def seed_improvements(conn):
    """P06: recurring issues, a completed intervention with a measured (approved) outcome, and one awaiting follow-up."""
    if conn.execute(text("SELECT count(*) FROM improvement")).scalar_one():
        return
    from datetime import timedelta
    from app import jobs
    from app.core import principal_ctx, utcnow
    from app.modules.decisions import decide, transition
    from app.modules.improvement import approve_outcome, create_improvement, refresh_recurrences, submit_outcome
    from app.modules.investigation import apply_review, create_run
    from app.modules.portfolio import default_cutoff
    for org in ORGS:
        with engine.begin() as c:
            refresh_recurrences(c, str(org_id(org)))
    o, me = str(org_id("demo")), str(principal_id("manager@demo"))
    with engine.begin() as c:
        run = create_run(c, o, me, str(offering_id("demo", "erp")), "Do recurring invoice posting errors bounce between teams?", "reassignment_high")
    jobs.drain(["investigation"])
    with engine.begin() as c:
        ctx = principal_ctx(c, o, me)
        cutoff = default_cutoff(c, o)
        fid = str(c.execute(text("SELECT id FROM finding WHERE run_id = :r"), {"r": run}).scalar_one())
        gid = c.execute(text("""SELECT g.id FROM recurrence_group g JOIN offering f ON f.id = g.offering_id
                                WHERE g.org_id = :o AND f.key = 'erp' ORDER BY g.member_count DESC LIMIT 1"""), {"o": o}).scalar_one_or_none()
        erp_live = c.execute(text("SELECT id FROM intervention WHERE org_id = :o AND title LIKE 'Route ERP%'"), {"o": o}).scalar_one_or_none()
    with engine.begin() as c:
        apply_review(c, ctx, fid, {"decision": "accept", "reason": "Recurring pattern confirmed in the cited records.", "expected_revision": 1})
    now = utcnow()
    with engine.begin() as c:
        iv = decide(c, ctx, fid, {"kind": "approve", "reason": "Standard triage should cut handoffs.", "expected_revision": 2,
                                  "intervention": {"title": "Standardize ERP invoice triage checklist", "owner_team": "erp",
                                                   "due_at": (now + timedelta(days=7)).isoformat(), "review_at": (now + timedelta(days=35)).isoformat()}},
                    "seed-approve-erp-checklist")["intervention_id"]
    transition(iv, {"to": "in_progress", "reason": "Checklist drafted with Finance Applications.", "expected_version": 1}, ctx)
    transition(iv, {"to": "completed", "reason": "Checklist adopted by the service desk.", "expected_version": 2}, ctx)
    with engine.begin() as c:
        imp = create_improvement(c, ctx, {"intervention_id": iv, "recurrence_id": str(gid) if gid else None, "metric": "reassignment_rate",
                                          "title": "Fewer handoffs on recurring ERP invoice errors",
                                          "hypothesis": "A shared triage checklist lets the first team resolve without reassignment.",
                                          "change_at": (cutoff - timedelta(days=28)).isoformat()})
        c.execute(text("""INSERT INTO knowledge_gap(id, org_id, improvement_id, recurrence_id, observed_failure, owner_team_id, created_by)
                          VALUES (gen_random_uuid(), :o, :i, :r, :f, :t, :by)"""),
                  {"o": o, "i": imp["id"], "r": gid, "t": team_id("demo", "service-desk"), "by": me,
                   "f": "No knowledge article explains how to tell an invoice posting error from a vendor master sync issue."})
    with engine.begin() as c:
        submit_outcome(c, ctx, iv, {"note": "Follow-up window complete."}, "seed-outcome-erp-1")
    with engine.begin() as c:
        approve_outcome(c, principal_ctx(c, o, str(principal_id("manager2@demo"))), imp["id"], 1, {})
    if erp_live:
        with engine.begin() as c:
            create_improvement(c, ctx, {"intervention_id": str(erp_live), "metric": "sla_breach_rate",
                                        "title": "Faster resolution after direct ERP routing",
                                        "hypothesis": "Routing invoice incidents directly to Finance Applications shortens time to resolve."})


def seed_workforce(conn):
    """P07: supplied coverage fixture + supplementary synthetic roster/skills; two support requests."""
    from app.core import principal_ctx
    from app.modules.workforce import create_request, load_fixtures, request_transition
    for org in ORGS:
        with engine.begin() as c:  # committed before the request API (own transactions) reads it
            load_fixtures(c, str(org_id(org)), org)
    if conn.execute(text("SELECT count(*) FROM support_request")).scalar_one():
        return
    o = str(org_id("demo"))
    with engine.begin() as c:
        lead, mgr = principal_ctx(c, o, str(principal_id("lead.developer@demo"))), principal_ctx(c, o, str(principal_id("manager@demo")))
    rid = create_request({"offering": "developer", "kind": "cross_training", "skill": "platform-specialist", "staff_ref": "S-DV-2",
                          "reason": "Renew the lapsed platform specialist skill so two people can cover pipeline incidents.",
                          "window_start": "2026-12-01T09:00:00Z", "window_end": "2026-12-19T17:00:00Z"}, "seed-request-dev", lead)["id"]
    request_transition(rid, {"to": "approved", "reason": "Approved: renewal course booked with the platform team.", "expected_version": 1}, mgr)
    create_request({"offering": "network", "kind": "backup", "skill": "network-specialist",
                    "reason": "Weekend roster evidence is missing; arrange named backup cover for weekend network incidents."}, "seed-request-net", mgr)


def seed_leadership(conn):
    """P08: one staffing scenario (two versions) and an approved weekly operating review with a CSV export."""
    if conn.execute(text("SELECT count(*) FROM scenario")).scalar_one():
        return
    from app.core import principal_ctx
    from app.modules.leadership import add_version, approve_review, create_export, create_scenario, prepare_review
    o = str(org_id("demo"))
    with engine.begin() as c:
        mgr, leader = principal_ctx(c, o, str(principal_id("manager@demo"))), principal_ctx(c, o, str(principal_id("leader@demo")))
    sid = create_scenario({"title": "Identity specialist absent Tue-Wed", "assumption_source": "Planned leave in the synthetic roster week",
                           "inputs": {"offering": "identity", "remove": [{"staff_ref": "S-ID-1", "start": "2026-11-24T08:00:00Z", "end": "2026-11-25T23:59:00Z"}]}}, mgr)["id"]
    with engine.begin() as c:
        add_version(c, mgr, sid, {"offering": "identity", "remove": [{"staff_ref": "S-ID-1", "start": "2026-11-24T08:00:00Z", "end": "2026-11-25T23:59:00Z"}],
                                  "backup": [{"offering": "identity", "start": "2026-11-24T08:00:00Z", "end": "2026-11-25T23:59:00Z", "count": 1}]},
                    "Backup from Shared Platform Services agreed in principle")
        vid = str(c.execute(text("SELECT id FROM scenario_version WHERE scenario_id = :s AND version = 2"), {"s": sid}).scalar_one())
    rid = prepare_review({"cadence": "weekly", "title": "Weekly operating review · w/e 15 Dec 2026", "scenario_version_ids": [vid]}, mgr)["id"]
    with engine.begin() as c:
        ver = c.execute(text("SELECT version FROM operating_review WHERE id = :r"), {"r": rid}).scalar_one()
    approve_review(rid, {"note": "Reviewed with offering leads; figures accepted.", "expected_version": ver}, leader)
    create_export(rid, {}, leader)


def seed_integrations(conn):
    """P09: read-only scripted ServiceNow-style connections on the SAME namespace as the uploads."""
    if conn.execute(text("SELECT count(*) FROM integration_connection")).scalar_one():
        return
    from app import jobs
    from app.core import principal_ctx
    from app.modules.integrations import create_connection, start_sync
    o = str(org_id("demo"))
    with engine.begin() as c:
        st = principal_ctx(c, o, str(principal_id("steward@demo")))
    inc = create_connection({"name": "Synthetic ServiceNow · incidents", "provider": "scripted", "table_name": "incident", "page_size": 250,
                             "schedule": "hourly"}, st)["id"]
    cas = create_connection({"name": "Synthetic ServiceNow · cases", "provider": "scripted", "table_name": "sn_customerservice_case",
                             "page_size": 250, "scenario": "expired_auth", "credential_ref": "env:SYNTHETIC_SN_TOKEN"}, st)["id"]
    for cid in (inc, cas):
        with engine.begin() as c:
            start_sync(c, st, cid, trigger="seed")
        jobs.drain(["integration_sync"])



def seed_publications(conn):
    """P10: only when the deployment enables governed publication. Synthetic target only: one note verified by
    read-back and one whose acknowledgement was lost (left UNKNOWN for reconciliation)."""
    from app.modules import publication as pub
    if not pub.enabled() or conn.execute(text("SELECT count(*) FROM publication_intent")).scalar_one():
        return
    from app import jobs
    from app.core import principal_ctx
    o = str(org_id("demo"))
    with engine.begin() as c:
        req, appr = principal_ctx(c, o, str(principal_id("manager@demo"))), principal_ctx(c, o, str(principal_id("manager2@demo")))
        iv = str(c.execute(text("SELECT id FROM intervention WHERE org_id = :o AND status = 'in_progress' ORDER BY created_at LIMIT 1"), {"o": o}).scalar_one())
        cid = str(c.execute(text("SELECT id FROM integration_connection WHERE org_id = :o AND table_name = 'incident'"), {"o": o}).scalar_one())
    for target, note, fault in (("INC4001", "Joint triage rota agreed with Finance Applications; first-line ERP posting errors now route to them.", None),
                                ("INC4046", "Escalation contact for the invoice posting backlog confirmed; follow-up review booked for next week.", "drop_ack")):
        iid = pub.create_intent({"intervention_id": iv, "connection_id": cid, "target_id": target, "note": note}, ctx=req)["id"]
        with engine.connect() as c:
            row = pub._intent(c, o, iid)
        pub.approve(iid, {"intent_version": row["version"], "payload_hash": row["canonical_payload_hash"], "target_id": target, "expires_in_hours": 72}, ctx=appr)
        pub.dispatch(iid, {"intent_version": row["version"]}, idempotency_key=f"seed-{target}", ctx=req)
        pub.FAULT["mode"] = fault
        try:
            jobs.drain(["publication_dispatch"])
        finally:
            pub.FAULT["mode"] = None


STEPS = [seed_identity, seed_operational, seed_policy, seed_agents, seed_decisions, seed_improvements, seed_workforce, seed_leadership, seed_integrations, seed_publications]


def seed():
    for step in STEPS:
        with engine.begin() as conn:
            step(conn)


if __name__ == "__main__":
    seed()
    print("synthetic demo data seeded")
