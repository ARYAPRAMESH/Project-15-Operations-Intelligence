"""P01-FIND-001: capability and scope binding across multiple grants.

Every capability must stay bound to the scope of the grant that confers it:
- a capability granted in one offering never authorizes the same action in another offering;
- combining organization-level read authority with an offering-level grant never widens write authority;
- organization-level operations need the capability from an organization-level grant;
- revoking one grant removes exactly its capability and scope, leaving independent grants intact;
- P01-FIND-002: team directory aggregates are limited to the caller's read scope.
"""
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from tests.helpers import get, login, post, put

FUTURE = (datetime.now(timezone.utc) + timedelta(days=400)).replace(microsecond=0)


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class P01AuthorizationBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin = login("admin@demo")
        tag = uuid.uuid4().hex[:6]
        cls.a, cls.b = f"authz-a-{tag}", f"authz-b-{tag}"
        for key, name in ((cls.a, "Authorization Check A"), (cls.b, "Authorization Check B")):
            r = post("/api/v1/offerings", cls.admin, {"key": key, "name": name, "owner_team": "service-desk",
                                                      "criticality": "medium", "effective_at": "2026-01-01T00:00:00Z"})
            assert r.status_code == 201, r.text

    # ------------------------------------------------------------ helpers
    def member(self, *grants):
        """Create a synthetic member with the given (role, scope_key|None) grants; return (headers, subject)."""
        subject = f"authz-{uuid.uuid4().hex[:8]}@demo"
        role, scope = grants[0]
        r = post("/api/v1/admin/memberships", self.admin,
                 {"subject": subject, "display_name": "Authorization Check Member", "role": role, "scope_key": scope})
        self.assertEqual(r.status_code, 201, r.text)
        for role, scope in grants[1:]:
            g = post("/api/v1/admin/grants", self.admin, {"principal_id": r.json()["id"], "role": role, "scope_key": scope})
            self.assertEqual(g.status_code, 201, g.text)
        return login(subject), subject

    def grants_of(self, subject):
        return next(m["grants"] for m in get("/api/v1/admin/memberships", self.admin).json()["items"]
                    if m["subject"] == subject)

    def transfer(self, who, key, days):
        version = get(f"/api/v1/offerings/{key}", self.admin).json()["offering"]["ownership_version"]
        return put(f"/api/v1/offerings/{key}/ownership", who,
                   {"owner_team": "identity", "effective_at": iso(FUTURE + timedelta(days=days)),
                    "expected_version": version})

    def add_resolver(self, who, key, team="shared"):
        return post(f"/api/v1/offerings/{key}/resolver-relations", who,
                    {"resolver_team": team, "effective_from": iso(FUTURE)})

    # ------------------------------------------------------------ checks
    def test_multiple_roles_across_offering_scopes(self):
        """Manage authority in offering A plus a read-only lead role in B: write allowed in A only."""
        who, _ = self.member(("org_admin", self.a), ("offering_lead", self.b))
        self.assertEqual(get(f"/api/v1/offerings/{self.a}", who).status_code, 200)
        self.assertEqual(get(f"/api/v1/offerings/{self.b}", who).status_code, 200)
        self.assertEqual(self.transfer(who, self.a, 1).status_code, 200)
        denied = self.transfer(who, self.b, 2)
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(denied.json()["error"]["capability"], "registry.manage")
        self.assertEqual(self.add_resolver(who, self.b).status_code, 403)
        # Offerings outside every grant stay invisible (404), not merely forbidden.
        self.assertEqual(get("/api/v1/offerings/identity", who).status_code, 404)
        self.assertEqual(sorted(o["key"] for o in get("/api/v1/offerings", who).json()["items"]), sorted([self.a, self.b]))
        detail_b = get(f"/api/v1/offerings/{self.b}", who).json()
        self.assertFalse(detail_b["can_manage"])
        self.assertTrue(get(f"/api/v1/offerings/{self.a}", who).json()["can_manage"])

    def test_capability_in_one_offering_does_not_authorize_another(self):
        who, _ = self.member(("org_admin", self.a), ("org_admin", self.b))
        other, _ = self.member(("org_admin", self.a))
        self.assertEqual(self.add_resolver(who, self.b).status_code, 201)
        self.assertEqual(self.add_resolver(other, self.b).status_code, 404)  # B is outside every grant of `other`
        # Audit authority scoped to A shows only A's offering events.
        targets = {e["target_type"] for e in get("/api/v1/audit/events", other, limit="100").json()["items"]}
        self.assertLessEqual(targets, {"offering"})
        ids = {e["target_id"] for e in get("/api/v1/audit/events", other, limit="100").json()["items"]}
        a_id = get(f"/api/v1/offerings/{self.a}", self.admin).json()["offering"]["id"]
        self.assertLessEqual(ids, {a_id, self.a})

    def test_org_read_plus_offering_grant_does_not_widen_write(self):
        """Organization-wide auditor (read) + manage authority in A: B is readable but not writable."""
        who, _ = self.member(("auditor", None), ("org_admin", self.a))
        self.assertEqual(get(f"/api/v1/offerings/{self.b}", who).status_code, 200)
        self.assertEqual(get("/api/v1/offerings/identity", who).status_code, 200)
        self.assertEqual(self.transfer(who, self.a, 3).status_code, 200)
        self.assertEqual(self.transfer(who, self.b, 4).status_code, 403)
        self.assertEqual(self.add_resolver(who, "identity").status_code, 403)
        self.assertEqual(post("/api/v1/offerings", who, {"key": f"x-{uuid.uuid4().hex[:6]}", "name": "Widening Probe",
                                                         "owner_team": "identity", "criticality": "low"}).status_code, 403)
        # Organization-wide audit read still comes from the auditor grant.
        self.assertEqual(get("/api/v1/audit/events", who).status_code, 200)
        session = get("/api/v1/session", who).json()
        self.assertIn("audit.read", session["org_capabilities"])
        self.assertNotIn("registry.manage", session["org_capabilities"])

    def test_org_level_operations_require_org_level_authority(self):
        """An administrator role scoped to one offering cannot perform organization-level administration."""
        who, _ = self.member(("org_admin", self.a))
        self.assertEqual(get("/api/v1/admin/memberships", who).status_code, 403)
        self.assertEqual(post("/api/v1/admin/memberships", who, {"subject": f"probe-{uuid.uuid4().hex[:6]}@demo",
                                                                 "display_name": "Probe Member"}).status_code, 403)
        target, target_subject = self.member(("offering_lead", self.a))
        gid = self.grants_of(target_subject)[0]["id"]
        self.assertEqual(post("/api/v1/admin/grants", who, {"principal_id": str(uuid.uuid4()), "role": "auditor"}).status_code, 403)
        self.assertEqual(put(f"/api/v1/admin/grants/{gid}", who, {"action": "revoke", "expected_version": 1}).status_code, 403)
        self.assertEqual(post("/api/v1/teams", who, {"key": f"t-{uuid.uuid4().hex[:6]}", "name": "Probe Team",
                                                    "kind": "resolver"}).status_code, 403)
        self.assertEqual(post("/api/v1/offerings", who, {"key": f"o-{uuid.uuid4().hex[:6]}", "name": "Probe Offering",
                                                        "owner_team": "identity", "criticality": "low"}).status_code, 403)
        # The organization-level administrator keeps every organization-level operation.
        self.assertEqual(get("/api/v1/admin/memberships", self.admin).status_code, 200)
        # Team directory is limited to teams related to the offerings the caller may read.
        teams = {t["key"] for t in get("/api/v1/teams", who).json()["items"]}
        self.assertIn("service-desk", teams)  # owner of A
        self.assertLessEqual(teams, {"service-desk", "identity", "shared"})  # only A's owners and resolvers
        self.assertGreater(len(get("/api/v1/teams", self.admin).json()["items"]), len(teams))

    def test_team_directory_aggregates_follow_read_scope(self):
        """P01-FIND-002: restricted counts cover only readable offerings; changing an unauthorized offering does not
        change them, while organization-wide readers keep organization-wide counts."""
        who, _ = self.member(("offering_lead", self.a))

        def counts(headers):
            return {t["key"]: (t["owned_offerings"], t["resolver_links"])
                    for t in get("/api/v1/teams", headers).json()["items"]}

        before, admin_before = counts(who), counts(self.admin)
        # Restricted view: service-desk owns exactly A among readable offerings, although it owns many in the org.
        self.assertEqual(before["service-desk"][0], 1)
        self.assertGreater(admin_before["service-desk"][0], 1)
        # Change an offering outside the caller's scope: a new resolver link and a new owned offering.
        tag = uuid.uuid4().hex[:6]
        link = post("/api/v1/offerings/identity/resolver-relations", self.admin, {"resolver_team": "local"})  # effective now
        self.assertEqual(link.status_code, 201, link.text)
        self.assertEqual(post("/api/v1/offerings", self.admin, {"key": f"agg-{tag}", "name": "Aggregate Probe",
                                                                "owner_team": "service-desk", "criticality": "low",
                                                                "effective_at": "2026-01-01T00:00:00Z"}).status_code, 201)
        self.assertEqual(counts(who), before)
        after_admin = counts(self.admin)
        self.assertEqual(after_admin["service-desk"][0], admin_before["service-desk"][0] + 1)
        self.assertEqual(after_admin["local"][1], admin_before["local"][1] + 1)

    def test_revocation_removes_only_that_grant(self):
        who, subject = self.member(("auditor", None), ("org_admin", self.a), ("org_admin", self.b))
        self.assertEqual(self.transfer(who, self.a, 5).status_code, 200)
        grant_a = next(g for g in self.grants_of(subject) if g["role"] == "org_admin" and g["scope_key"] == self.a)
        r = put(f"/api/v1/admin/grants/{grant_a['id']}", self.admin, {"action": "revoke", "expected_version": grant_a["version"]})
        self.assertEqual(r.status_code, 200, r.text)
        # Same session, next request: write in A gone; A still readable via the auditor grant; B write intact.
        self.assertEqual(self.transfer(who, self.a, 6).status_code, 403)
        self.assertEqual(get(f"/api/v1/offerings/{self.a}", who).status_code, 200)
        self.assertEqual(self.add_resolver(who, self.b, team="network").status_code, 201)
        self.assertEqual(get("/api/v1/audit/events", who).status_code, 200)
        roles = sorted((g["role"], g["scope_key"]) for g in get("/api/v1/session", who).json()["grants"])
        self.assertEqual(roles, sorted([("auditor", None), ("org_admin", self.b)]))


if __name__ == "__main__":
    unittest.main()
