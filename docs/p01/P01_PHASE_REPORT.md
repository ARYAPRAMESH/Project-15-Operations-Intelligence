# P01 · Organization, identity and service management · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P01 · Organization, identity and service management |
| Phase post | [Discussion #2](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/2) |
| Status | **Corrective update for P01-FIND-001** (review decision: SUBSTANTIALLY COMPLETE, TARGETED CORRECTION REQUIRED, [review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/2)). Corrected, re-validated and **submitted for formal acceptance.** |
| Branch / base | `p01-identity-service-management` → base `main` (accepted P00) |
| Accepted predecessor | P00 · PASS WITH ACCEPTED LIMITATIONS ([acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/1#discussioncomment-20490522)) · accepted main commit `8b8e56ba81fd6623a6d6f46b808ba459b87b04f6` · Repomix `docs/evidence/p00/accepted-baseline/repomix-p00-accepted-8b8e56b.xml` SHA-256 `3727e264baa47fad120982bfb2f50bfec264d6ed45e11ae716c11467ee22827d` |
| **Tested commit** | `155d740bfc465dbce555b50a62b290138eb354ad` (see `docs/evidence/p01/TESTED_COMMIT`). It supersedes the reviewed submission `becf5d4` (and the pre-acceptance `ed1a335`). |
| Repomix | `docs/evidence/p01/repomix-p01-155d740.xml` · SHA-256 `bedaeec48fe583e3730b6b30ab07198aaa00cd7d9b1622e194112f0a8c57df8a` (87 files, security check clean). The reviewed `becf5d4` Repomix (`4b337652…e450`) stays in history at commit `4551a29`. |
| Migration head | `0002_p01` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p01-identity-service-management` · `155d740bfc465dbce555b50a62b290138eb354ad` (`docs/evidence/p01/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P01_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Corrective update · P01-FIND-001 (capability and scope binding)

| Field | Value |
|---|---|
| Finding | P01-FIND-001 · current-phase authorization defect · priority High · identified by the Product Lead through source inspection of `becf5d4` |
| Source | `backend/app/core.py` (`load_ctx`, `Ctx`) · `backend/app/modules/identity.py` (registry, administration, team directory and audit endpoints) |
| Defect | `load_ctx` built two independent unions: all capabilities from every active grant, and all offering scopes (or organization-wide if any grant was organization-level). A capability from one grant was therefore honoured in the scope of any other grant. |
| Business impact | A principal holding manage authority in one offering could change ownership and resolver links of other offerings it could merely read; an administrator role scoped to one offering could add members and issue or revoke organization-wide grants; offering-scoped audit authority returned organization-wide audit events. Every later phase reuses this control. |
| Confirmed by execution | The new targeted tests were run against the unmodified `becf5d4` source: **5 of 5 FAIL** (e.g. a cross-offering ownership transfer returned 200 instead of 403). Evidence: `docs/evidence/p01/find-001/before-fix-becf5d4.txt`. |
| Correction | Within the existing architecture (same roles, grant table and API; no new framework, no migration). See *What changed* below. |
| Validation | Same tests on `155d740`: **5 of 5 PASS**; cumulative backend 15/15; typecheck, production build, fresh stack and the 13-step browser journey PASS. |
| Disposition | Corrected in P01. Recorded as `P01-FIND-001` in `docs/gap-analysis/GAP_REGISTER.csv` (classification CURRENT_PHASE_ACCEPTANCE_DEFECT, not deferred UX or optional enhancement). |

**What changed**

* **Capability bound to grant scope.** `Ctx.cap_scopes` records, per capability, the scope of the grants that confer it: organization-wide, or the exact set of offerings. `ctx.can(cap, offering_id)` and `ctx.require(cap, offering_id)` answer for that offering only, so combining grants never widens an individual grant. The plain union is kept only for navigation.
* **Offering operations.** Ownership transfer, resolver add and resolver end resolve the offering by the read capability (404 when not visible) and then require `registry.manage` **for that offering** (403, audited as `capability_not_granted_for_offering`).
* **Organization-level operations** (`ctx.require_org`). Listing and adding members, creating, changing and revoking grants, creating teams and creating offerings require the capability from an **organization-level** grant.
* **Scoped reads.** The offering list uses the scope of `registry.read`; the team directory shows all teams only with organization-level read, otherwise only owners and resolvers of readable offerings; the audit trail is organization-wide only with organization-level `audit.read`, otherwise only events of offerings in its scope.
* **UI.** `GET /session` adds `org_capabilities`, and `GET /offerings/{key}` adds `can_manage` and `can_audit`; pages show administration, creation and manage forms only where the server would allow them.
* **Preserved.** Deny-by-default, 404 for foreign or out-of-scope objects, organization isolation, immediate revocation on the next request, and all earlier P01 behaviour (the existing 10 tests pass unchanged).

**Targeted validation** (`backend/tests/test_p01_authz_binding.py`)

| Required evidence | Test | Before (`becf5d4`) | After (`155d740`) |
|---|---|---|---|
| Multiple roles across different offering scopes | `test_multiple_roles_across_offering_scopes`: manage in A, lead in B; transfer and resolver change in B return 403; unrelated offerings stay 404 | FAIL | **PASS** |
| A capability in one offering does not authorize another | `test_capability_in_one_offering_does_not_authorize_another`: manage in A cannot touch B (404); audit scoped to A returns only A's events | FAIL | **PASS** |
| Organization read + offering grant does not widen write | `test_org_read_plus_offering_grant_does_not_widen_write`: org-wide auditor + manage in A can read B and `identity` but cannot write them or create offerings | FAIL | **PASS** |
| Organization-level operations need organization-level authority | `test_org_level_operations_require_org_level_authority`: an admin role scoped to A gets 403 on members, grants, revoke, team and offering creation; team directory narrowed | FAIL | **PASS** |
| Revocation removes only that grant | `test_revocation_removes_only_that_grant`: revoking manage-in-A denies writes in A on the same session's next request; read of A (auditor) and manage in B remain | FAIL | **PASS** |
| Organization isolation and existing P01 regression | `test_p01_identity.py` (8) and P00 `test_foundation.py` (2) | PASS | **PASS** |

## Previous-phase Repomix gate and reconciliation

* **Gate.** P01 was developed on `a8e001e` (the reviewed P00 evidence commit). The tree of the accepted main commit `8b8e56b` is **identical** to `a8e001e`, and the accepted P00 Repomix was regenerated from `8b8e56b`. **No mismatch** was found, so nothing needed to be raised.
* **Reconciliation.**
  * The accepted baseline and its closure records (tracker disposition, gap dispositions, accepted Repomix) were merged into this branch.
  * The P00 limitations L1 (Docker Compose NOT_RUN) and L2 (no screen-reader pass) are carried forward unchanged and are **not** represented as passed.
  * The full P01 gate was re-run on the reconciled source.
* **Contract alignment found during the reconciliation review.** The Set 02 API example names the ownership field `owner_team_id`, while the pre-acceptance build accepted only `owner_team` (the team key).
  * `PUT /offerings/{key}/ownership` and `POST /offerings` now also accept `owner_team_id`: a team UUID, resolved only inside the caller's organization, so a foreign team id is rejected as unknown (422) with no write.
  * The offering key in the path follows the same API example (`/offerings/identity/ownership`).
  * A regression test was added (`test_contract_owner_team_id`).

## Implementation summary

* **Identity boundary (ADR-02 and ADR-03).** Sessions are issued by the server and stored as a SHA-256 hash, and travel in an HttpOnly cookie through the same-origin Next.js BFF. The API resolves organization, actor and capabilities from the session only; caller input is never used as proof of scope. Locally, a synthetic identity adapter (`IDENTITY_ADAPTER=synthetic`) stands in for a real identity provider and is disabled outside local-synthetic mode. The OIDC adapter slot is documented for when an approved IdP exists.
* **Deny-by-default RBAC.** Six roles (organization admin, data steward, operations manager, offering lead, leadership, auditor) map to explicit capabilities. Each capability is bound to the scope of the grant that confers it (P01-FIND-001): offering-scoped grants authorize only their offering, and organization-level operations need an organization-level grant. Foreign or out-of-scope objects return **404**, and a disallowed action on a visible object returns **403**. Grants are version-bound; a revocation applies to the very next server request.
* **Effective-dated registry** (Product Lead decision for P01). `offering_version` and `resolver_relation` use `tstzrange` with **GiST exclusion constraints**, so overlapping periods are impossible at the database level. All org-owned references are **composite foreign keys `(org_id, id)`**, so a cross-org edge fails in the database, not only in the API. An ownership transfer appends a new version and closes the prior one at the effective time; history and as-of queries are preserved.
* **Audit.** `audit_event` is append-only (a trigger rejects UPDATE and DELETE). Each entry records the actor, target, result (including scope-safe denials), correlation ID and policy version.
* **API:** `GET /session`, `GET|POST /admin/memberships`, `POST /admin/grants`, `PUT /admin/grants/{id}`, `GET|POST /teams`, `GET|POST /offerings`, `GET /offerings/{key}`, `GET /offerings/{key}/history?as_of`, `PUT /offerings/{key}/ownership`, `GET|POST /offerings/{key}/resolver-relations`, `PUT …/resolver-relations/{id}`, `GET /audit/events` (cursor pagination).
* **UI** (professional design system, no third-party UI kit):
  * Synthetic sign-in.
  * Role-aware sidebar that lists only implemented, authorized modules.
  * Home.
  * Service portfolio with an as-of date.
  * Offering detail with an **ownership timeline graphic**, transfer form, resolver management and scoped audit.
  * Administration: members, grants and revoke, plus the team directory.
  * Audit trail with filters and cursor paging.
  * System status (P00 checks).
  * The P00 shell is preserved unchanged in behaviour at `/foundation`; `scripts/smoke.py` now checks that path.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P01-F01 future-dated transfer: earlier and current owner correct | `test_contract_owner_team_id`: a transfer by `owner_team_id` resolves the earlier and later owner correctly, and a foreign-organization team id is rejected with no new version. `test_f01_*`: the as-of before, today and after resolve to service-desk, service-desk and identity; a stale version or an overlap returns 409; the audit correlation ID matches | **PASS** |
| P01-S01 no cross-org record, existence or audit leak | `test_s01_*`: another org's admin gets 404 on demo offerings and grants, sees none of demo's audit, and the denial is audited | **PASS** |
| P01-S02 revoked grant denied on the next request | `test_s02_*`: the member reads → admin revokes → the same session is denied; a re-revoke on a stale version returns 409 | **PASS** |
| P01-I01 overlap or cross-org edge rejected without partial write | `test_i01_*`: GiST exclusion and the composite FK reject direct SQL; the API returns 409 or 422; row counts are unchanged | **PASS** |
| P01-U01 registry and scoped granting journey in the browser | `ui-journey.txt`: 13 steps PASS, including a browser **ownership transfer**, **add member with scoped grant**, **revoke**, and the audit showing all three; the offering lead sees one offering only; the other-org admin sees no demo data | **PASS** |
| P01-FIND-001 capability and scope binding | `test_p01_authz_binding.py`: 5 targeted tests (see the corrective update above); 5/5 FAIL on `becf5d4`, 5/5 PASS now | **PASS** |
| Regression | P00 `test_foundation` (2/2) still passes; readiness now expects `0002_p01` | **PASS** |

Totals: backend **15/15 tests OK** (`backend-tests.txt`), web typecheck and production build OK, UI journey **13/13 PASS** at desktop (1440 px) and narrow (390 px) widths with no page overflow (`screenshots/`).

## Outstanding limitations

* **P01-L3** (accepted for local-synthetic scope): OIDC authorization-code with PKCE is **not exercised**: no approved IdP is available. The synthetic adapter stands in behind the same session contract (ADR-02 allows this locally).
* **P01-L4** (accepted for local-synthetic scope; mandatory P11 deployment-security item): CSRF for state changes relies on Next.js Server Actions' built-in origin check plus SameSite=Lax cookies. A separate CSRF token for non-local deployments is recorded for P11 deployment qualification.
* **P00-L1**: Docker Compose is **NOT_RUN** on this host. This is the accepted P00 limitation L1; container qualification stays outstanding before containerized deployment acceptance. `compose.yaml` was updated to run `app.seed_demo`, but it is not executed here.
* **P00-L2**: Screen-reader validation was **not performed**. This is the accepted P00 limitation L2, carried forward.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P01 · tested 2026-12-22 (corrective update; first submission tested 2026-12-17) |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p01-identity-service-management` |
| Predecessor commit | `8b8e56ba81fd6623a6d6f46b808ba459b87b04f6` (accepted P00 main commit; PASS WITH ACCEPTED LIMITATIONS) |
| Current tested commit | `155d740bfc465dbce555b50a62b290138eb354ad` |
| Business requirements covered | BR-003, BR-021, BR-022 |
| Parent validations | VA-02, VA-12 |
| Result ledger | [`docs/p01/P01_ACCEPTANCE_LEDGER.csv`](P01_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | A real OIDC identity provider; the synthetic identity adapter is enabled only in local-synthetic mode. |
| Open decisions | Choice of the approved production identity provider. |
| Findings | P01-FIND-001 (High) corrected in this update. |
| UI and adapter paths | UI in phase (captured). Adapter: synthetic identity adapter (captured through sign-in). |

**Changed paths.** 38 source and documentation paths changed between the accepted P00 main commit `8b8e56b` and `155d740` (evidence excluded). The P01-FIND-001 correction itself changed 8: `backend/app/core.py`, `backend/app/modules/identity.py`, `backend/tests/test_p01_authz_binding.py` (new), `web/app/_lib/api.ts`, and the pages `(app)/page.tsx`, `(app)/admin/page.tsx`, `(app)/services/page.tsx`, `(app)/services/[key]/page.tsx`. By folder:

* `backend/app`: 3
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/requirements.lock.txt`: 1
* `backend/requirements.txt`: 1
* `backend/tests`: 5
* `compose.yaml`: 1
* `docs/gap-analysis`: 1
* `docs/p00`: 1
* `docs/p01`: 2
* `docs/tracker`: 1
* `scripts/smoke.py`: 1
* `scripts/ui`: 1
* `scripts/ui/specs`: 1
* `web/app`: 2
* `web/app/(app)`: 7
* `web/app/_components`: 3
* `web/app/_lib`: 2
* `web/app/foundation`: 1
* `web/app/login`: 1

## Actual validation results

These were run against the tested commit `155d740bfc465dbce555b50a62b290138eb354ad` on a fresh database with synthetic data (`docs/evidence/p01/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 15 tests in 3.602 s (5 new P01-FIND-001 tests) | `docs/evidence/p01/backend-tests.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p01/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p01/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0002_p01"}` | `docs/evidence/p01/stack-start.txt` |
| Browser journey | **PASS**: 13 of 13 steps | `docs/evidence/p01/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p01-login` | anonymous /login | PASS |
| `p01-home-admin` | admin@demo / | PASS |
| `p01-services` | admin@demo /services | PASS |
| `p01-service-identity` | admin@demo /services/identity | PASS |
| `p01-service-identity-asof-2025` | admin@demo /services/identity?as_of=2025-09-01 | PASS |
| `p01-admin` | admin@demo /admin | PASS |
| `p01-admin-teams` | admin@demo /admin?tab=teams | PASS |
| `p01-audit` | auditor@demo /audit | PASS |
| `p01-lead-scoped` | lead.identity@demo /services | PASS |
| `p01-other-org` | admin@other /services | PASS |
| `p01-u01-transfer` | admin@demo /services/developer | PASS |
| `p01-u01-grant` | admin@demo /admin | PASS |
| `p01-u01-audit-after` | auditor@demo /audit | PASS |

**Screenshots** (`docs/evidence/p01/screenshots/`, 26 files): `p01-admin-desktop.png`, `p01-admin-narrow.png`, `p01-admin-teams-desktop.png`, `p01-admin-teams-narrow.png`, `p01-audit-desktop.png`, `p01-audit-narrow.png`, `p01-home-admin-desktop.png`, `p01-home-admin-narrow.png`, `p01-lead-scoped-desktop.png`, `p01-lead-scoped-narrow.png`, `p01-login-desktop.png`, `p01-login-narrow.png`, `p01-other-org-desktop.png`, `p01-other-org-narrow.png`, `p01-service-identity-asof-2025-desktop.png`, `p01-service-identity-asof-2025-narrow.png`, `p01-service-identity-desktop.png`, `p01-service-identity-narrow.png`, `p01-services-desktop.png`, `p01-services-narrow.png`, `p01-u01-audit-after-desktop.png`, `p01-u01-audit-after-narrow.png`, `p01-u01-grant-desktop.png`, `p01-u01-grant-narrow.png`, `p01-u01-transfer-desktop.png`, `p01-u01-transfer-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p01/repomix-p01-155d740.xml` |
| SHA-256 | `bedaeec48fe583e3730b6b30ab07198aaa00cd7d9b1622e194112f0a8c57df8a` (`repomix-p01-155d740.xml.sha256`) |
| Source | Tested commit `155d740bfc465dbce555b50a62b290138eb354ad` |
| Files packed | 87 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review the P01-FIND-001 correction and P01 at tested commit `155d740bfc465dbce555b50a62b290138eb354ad`, and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** PR #2 targets `main` (accepted P00). It stays unmerged until P01 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. P01-FIND-001 is corrected and its targeted validation passes; all required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* **P01-FIND-001** · current-phase authorization finding (High) · corrected in this update; record in `docs/gap-analysis/GAP_REGISTER.csv` with source reference, business impact, corrective disposition and validation evidence. Not classified as deferred UX or optional enhancement.
* P15-GAP-0001..0003 (P00) retained with the Product Lead's disposition.
* Accepted limitations P00-L1, P00-L2, P01-L3 and P01-L4 retained in the tracker (Decisions and risks) and under *Outstanding limitations*.
* NO_NEW_NONBLOCKING_GAPS otherwise. No other functional, security or data-integrity defects are open for this phase.

## CONTINUITY

next is P02 · Operational data management (stacked branch `p02-operational-data`). The corrected authorization foundation will be carried forward and each later phase reconciled against its formally accepted predecessor before submission. P10 remains unauthorized; external write-back stays disabled.
