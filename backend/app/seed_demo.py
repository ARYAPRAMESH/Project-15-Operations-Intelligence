"""Synthetic demonstration data for local development (idempotent; deterministic IDs).

All people, teams, offerings and tickets are fictional. Two organizations exist so
cross-organization isolation can be exercised. Later phases extend this module.
"""
from datetime import datetime, timezone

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
    ("demo", "leader@demo", "Jordan Blake", "VP Technology Services", "leadership", None),
    ("demo", "auditor@demo", "Avery Chen", "Internal Auditor", "auditor", None),
    ("other", "admin@other", "Casey Novak", "Sandbox Administrator", "org_admin", None),
    ("other", "manager@other", "Riley Adams", "Sandbox Operations Manager", "operations_manager", None),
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
TEAM_MEMBERS = [("demo", "identity", "lead.identity@demo"), ("demo", "service-desk", "manager@demo")]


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


STEPS = [seed_identity]


def seed():
    for step in STEPS:
        with engine.begin() as conn:
            step(conn)


if __name__ == "__main__":
    seed()
    print("synthetic demo data seeded")
