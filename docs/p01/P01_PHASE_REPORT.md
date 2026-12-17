# P01 · Organization, identity and service management · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P01 · Organization, identity and service management |
| Phase post | [Discussion #2](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/2) |
| Status | Implemented and validated. **Submitted for review; depends on P00 acceptance** (stacked branch). |
| Branch / base | `p01-identity-service-management` → base `p00-foundation` |
| **Tested commit** | `ed1a3352562cb19fce722cbc078ce48e7b5d0166` (see `docs/evidence/p01/TESTED_COMMIT`) |
| Repomix | `docs/evidence/p01/repomix-p01-ed1a335.xml` · SHA-256 `94ea02d4249f3ec578a9a753de4d169f7609940bf1c963031364a0c0bb0cb061` |
| Migration head | `0002_p01` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p01-identity-service-management` · `ed1a3352562cb19fce722cbc078ce48e7b5d0166` (`docs/evidence/p01/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P01_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Implementation summary

* **Identity boundary (ADR-02 and ADR-03).** Sessions are issued by the server and stored as a SHA-256 hash, and travel in an HttpOnly cookie through the same-origin Next.js BFF. The API resolves organization, actor and capabilities from the session only; caller input is never used as proof of scope. Locally, a synthetic identity adapter (`IDENTITY_ADAPTER=synthetic`) stands in for a real identity provider and is disabled outside local-synthetic mode. The OIDC adapter slot is documented for when an approved IdP exists.
* **Deny-by-default RBAC.** Six roles (organization admin, data steward, operations manager, offering lead, leadership, auditor) map to explicit capabilities. Offering-scoped grants narrow visibility. Foreign or out-of-scope objects return **404**, and a disallowed action on a visible object returns **403**. Grants are version-bound; a revocation applies to the very next server request.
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
| P01-F01 future-dated transfer: earlier and current owner correct | `test_f01_*`: the as-of before, today and after resolve to service-desk, service-desk and identity; a stale version or an overlap returns 409; the audit correlation ID matches | **PASS** |
| P01-S01 no cross-org record, existence or audit leak | `test_s01_*`: another org's admin gets 404 on demo offerings and grants, sees none of demo's audit, and the denial is audited | **PASS** |
| P01-S02 revoked grant denied on the next request | `test_s02_*`: the member reads → admin revokes → the same session is denied; a re-revoke on a stale version returns 409 | **PASS** |
| P01-I01 overlap or cross-org edge rejected without partial write | `test_i01_*`: GiST exclusion and the composite FK reject direct SQL; the API returns 409 or 422; row counts are unchanged | **PASS** |
| P01-U01 registry and scoped granting journey in the browser | `ui-journey.txt`: 13 steps PASS, including a browser **ownership transfer**, **add member with scoped grant**, **revoke**, and the audit showing all three; the offering lead sees one offering only; the other-org admin sees no demo data | **PASS** |
| Regression | P00 `test_foundation` (2/2) still passes; readiness now expects `0002_p01` | **PASS** |

Totals: backend **9/9 tests OK** (`backend-tests.txt`), web typecheck and production build OK, UI journey **13/13 PASS** at desktop (1440 px) and narrow (390 px) widths with no page overflow (`screenshots/`).

## Outstanding limitations

* OIDC authorization-code with PKCE is **not exercised**: no approved IdP is available. The synthetic adapter stands in behind the same session contract (ADR-02 allows this locally).
* CSRF for state changes relies on Next.js Server Actions' built-in origin check plus SameSite=Lax cookies. A separate CSRF token for non-local deployments is recorded for P11 deployment qualification.
* Docker Compose is still NOT_RUN on this host (see P00 L1). `compose.yaml` was updated to run `app.seed_demo`.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P01 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p01-identity-service-management` |
| Predecessor commit | `3d295e041f730b5fa0bfb2dd0d48ced0f87a1399` (P00 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `ed1a3352562cb19fce722cbc078ce48e7b5d0166` |
| Business requirements covered | BR-003, BR-021, BR-022 |
| Parent validations | VA-02, VA-12 |
| Result ledger | [`docs/p01/P01_ACCEPTANCE_LEDGER.csv`](P01_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | A real OIDC identity provider; the synthetic identity adapter is enabled only in local-synthetic mode. |
| Open decisions | Choice of the approved production identity provider. |
| UI and adapter paths | UI in phase (captured). Adapter: synthetic identity adapter (captured through sign-in). |

**Changed paths.** 36 source and documentation paths changed between the predecessor tested commit `3d295e0` and `ed1a335` (evidence excluded):

* `backend/app`: 3
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/requirements.lock.txt`: 1
* `backend/requirements.txt`: 1
* `backend/tests`: 4
* `compose.yaml`: 1
* `docs/gap-analysis`: 1
* `docs/p00`: 2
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

These were run against the tested commit `ed1a3352562cb19fce722cbc078ce48e7b5d0166` on a fresh database with synthetic data (`docs/evidence/p01/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 9 tests in 0.354 s | `docs/evidence/p01/backend-tests.txt` |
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
| File | `docs/evidence/p01/repomix-p01-ed1a335.xml` |
| SHA-256 | `94ea02d4249f3ec578a9a753de4d169f7609940bf1c963031364a0c0bb0cb061` (`repomix-p01-ed1a335.xml.sha256`) |
| Source | Tested commit `ed1a3352562cb19fce722cbc078ce48e7b5d0166` |
| Files packed | 74 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P01 at tested commit `ed1a3352562cb19fce722cbc078ce48e7b5d0166` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p01-identity-service-management` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

NO_NEW_NONBLOCKING_GAPS. No functional, security or data-integrity defects are open for this phase.

## CONTINUITY

next is P02 (stacked branch `p02-operational-data`).
