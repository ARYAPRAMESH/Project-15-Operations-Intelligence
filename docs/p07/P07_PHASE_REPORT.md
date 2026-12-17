# P07 · Workforce Intelligence · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P07 · Workforce Intelligence |
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P06 acceptance** (stacked branch). |
| Branch / base | `p07-workforce-intelligence` → base `p06-improvement-tracking` |
| **Tested commit** | `6292061e09babbfa97a72e3a78963cf83fbb0e31` |
| Repomix | `docs/evidence/p07/repomix-p07-6292061.xml` · SHA-256 `5296eb1f12e8eb797942ccffaad61403b5ec3ea7eab9a2a4de6b406eb8b239db` (204 files, security check clean) |
| Migration head | `0008_p07` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p07-workforce-intelligence` · `6292061e09babbfa97a72e3a78963cf83fbb0e31` (`docs/evidence/p07/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P07_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Product Lead decision applied

The **supplied** `fixture_coverage.csv` is used unchanged. **Supplementary synthetic fixtures** are generated deterministically by `backend/tools/make_workforce_fixtures.py`, with fictional people only:

* `synthetic_roster.csv`
* `synthetic_skills.csv`
* `synthetic_workforce_coverage.csv`

They are loaded by a separate workforce loader that records provenance (`supplied_fixture` / `supplementary_synthetic`) and a checksum. **The P02 intake contract is not expanded.**

## Implementation summary

* **Coverage from evidence, not assertion.** A shift's available cover is the number of rostered people holding the shift's skill, for that offering, *valid for the whole shift*.
  * People who are rostered but not counted are listed with the reason, for example "skill expired 2026-11-20".
  * A shift with **no roster evidence is UNKNOWN**, with no proposed diagnosis.
  * The supplied fixture's declared `available` is cross-checked: identity 1/1 and developer 0/1 match the derived values.
* **No staff scoring and no automated allocation.**
  * Workload compares new and closed work with rostered specialist hours per offering only, and shows a note where roster evidence is missing.
  * Specialist dependency shows how many people hold a skill (critical ≤ 1, elevated 2), not how they perform.
* **Disclosure is enforced server-side** across the API and the CSV export (`GET /workforce/export.csv`, BFF route `/workforce/export`):
  * **named** (`workforce.named`: operations manager, offering lead within scope) sees names;
  * **team** level sees counts only;
  * **aggregate** (`workforce.aggregate`: leadership) sees daily or offering aggregates, with no shift staffing, no matrix and no names.
  * Counts below the policy `workforce_min_group` (3) are suppressed as "fewer than 3" for aggregate viewers, which prevents small-group inference.
* **Support and training requests** (backup, mentoring, cross-training, temporary pairing):
  * The owner team is the offering's current owner team. The **approver is a supervisor** (`workforce.approve`, operations manager).
  * Status flow: requested → approved / declined → completed, or cancelled (by the requester or a supervisor).
  * Each request is versioned (`expected_version`), and scope is rechecked against *current* grants on every transition.
  * The transition log is append-only (trigger) and records actor, role and reason. Every action is audited.
* **API:** `GET /workforce/coverage`, `/workforce/skills`, `/workforce/workload`, `/workforce/dependencies`, `/workforce/export.csv`, `GET/POST /workforce/support-requests`, `GET /workforce/support-requests/{id}`, `POST /workforce/support-requests/{id}/transitions`.
* **UI:**
  * **Coverage**: KPIs, a heatmap (offering × shift, valid/required, colour by status), a gaps and unknown table with the evidence behind each, a per-offering bar, evidence sources with load time, and CSV export. Leadership gets an aggregate variant.
  * **Skills and dependencies**: dependency cards and a named skills matrix (aggregate table for leadership).
  * **Team workload**: bar chart and table.
  * **Support requests**: list and form, plus a detail page with history and supervisor actions.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P07-F01 fully staffed vs uncovered windows | `test_f01_*`: 27 Nov 08:00, from the supplied fixture: identity is required 1 / available 1, covered; developer is required 1 / available 0, gap 1, with Femi not counted (skill expired). ERP evening is 1/2, a gap. Browser: `p07-coverage` | **PASS** |
| P07-F02 roster removed or skill expired | `test_f02_*`: network weekend shifts have no roster → unknown, with available and gap left empty; workload flags the unrostered shifts. Expiring Elif's skill on 25 Nov increases developer gaps, sets later shifts to 0 available and makes the dependency critical with 0 specialists | **PASS** |
| P07-S01 leadership names and indirect export | `test_s01_*`: no names or staff refs anywhere in leadership's coverage, skills, dependencies, workload or CSV export; the developer skill count is suppressed (1 < 3); leadership has no access to requests; the auditor gets 403; the identity lead's view and export are scoped; the other org sees nothing. Browser: `p07-leadership-aggregate`, `p07-leadership-skills` | **PASS** |
| P07-I01 retry after role change | `test_i01_*`: a retry with an old version → `STALE_VERSION`; after the requester's grant is revoked, the retry is denied and the request stays approved | **PASS** |
| P07-U01 temporary pairing request | `test_u01_*` and browser `p07-request-pairing` / `p07-supervisor-approve`: the owner team is Developer Platform Engineering, the requester Noah Fischer, the named person Elif Kaya; the lead cannot approve; the supervisor approves and completes; the trail and the audit actions are exact | **PASS** |
| Regression | P00–P06 suites passing | **PASS** |

Totals: backend **43/43 tests OK**, web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Outstanding limitations

* The roster covers one synthetic week (23–29 Nov 2026). Workload uses that window.
* A retention policy for named workforce data is not yet configurable. It is recorded for qualification (P11).


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P07 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p07-workforce-intelligence` |
| Predecessor commit | `977fde03ab6467b39544dd8f9aeddc81a8de3ba2` (P06 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `6292061e09babbfa97a72e3a78963cf83fbb0e31` |
| Business requirements covered | BR-011, BR-012 |
| Parent validations | VA-06 |
| Result ledger | [`docs/p07/P07_ACCEPTANCE_LEDGER.csv`](P07_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | No change to the P02 intake contract; no live HR or roster integration. |
| Open decisions | None. |
| UI and adapter paths | UI in phase (captured). Adapter: synthetic roster, skills and coverage fixtures (captured). |

**Changed paths.** 19 source and documentation paths changed between the predecessor tested commit `977fde0` and `6292061` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 2
* `backend/fixtures`: 3
* `backend/migrations/versions`: 1
* `backend/tests`: 1
* `backend/tools`: 1
* `docs/p06`: 1
* `scripts/ui/specs`: 1
* `web/app/(app)`: 6
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `6292061e09babbfa97a72e3a78963cf83fbb0e31` on a fresh database with synthetic data (`docs/evidence/p07/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 43 tests in 7.166 s | `docs/evidence/p07/backend-tests.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p07/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p07/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0008_p07"}` | `docs/evidence/p07/stack-start.txt` |
| Browser journey | **PASS**: 9 of 9 steps | `docs/evidence/p07/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p07-coverage` | manager@demo /workforce | PASS |
| `p07-skills` | manager@demo /workforce/skills | PASS |
| `p07-workload` | manager@demo /workforce/workload | PASS |
| `p07-request-pairing` | lead.developer@demo /workforce/requests | PASS |
| `p07-supervisor-approve` | manager@demo /workforce/requests | PASS |
| `p07-leadership-aggregate` | leader@demo /workforce | PASS |
| `p07-leadership-skills` | leader@demo /workforce/skills | PASS |
| `p07-lead-scope` | lead.identity@demo /workforce | PASS |
| `p07-other-org` | manager@other /workforce | PASS |

**Screenshots** (`docs/evidence/p07/screenshots/`, 18 files): `p07-coverage-desktop.png`, `p07-coverage-narrow.png`, `p07-lead-scope-desktop.png`, `p07-lead-scope-narrow.png`, `p07-leadership-aggregate-desktop.png`, `p07-leadership-aggregate-narrow.png`, `p07-leadership-skills-desktop.png`, `p07-leadership-skills-narrow.png`, `p07-other-org-desktop.png`, `p07-other-org-narrow.png`, `p07-request-pairing-desktop.png`, `p07-request-pairing-narrow.png`, `p07-skills-desktop.png`, `p07-skills-narrow.png`, `p07-supervisor-approve-desktop.png`, `p07-supervisor-approve-narrow.png`, `p07-workload-desktop.png`, `p07-workload-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p07/repomix-p07-6292061.xml` |
| SHA-256 | `5296eb1f12e8eb797942ccffaad61403b5ec3ea7eab9a2a4de6b406eb8b239db` (`repomix-p07-6292061.xml.sha256`) |
| Source | Tested commit `6292061e09babbfa97a72e3a78963cf83fbb0e31` |
| Files packed | 204 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P07 at tested commit `6292061e09babbfa97a72e3a78963cf83fbb0e31` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p07-workforce-intelligence` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

NO_NEW_NONBLOCKING_GAPS. No functional, security or data-integrity defects are open for this phase.

## CONTINUITY

next is P08 (stacked branch `p08-executive-reviews`).
