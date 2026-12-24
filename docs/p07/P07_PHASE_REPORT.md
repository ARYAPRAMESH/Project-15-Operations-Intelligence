# P07 · Workforce Intelligence · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P07 · Workforce Intelligence |
| Phase post | [Discussion #8](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/8) |
| Authorization | P07 **AUTHORIZED** in the [P06 acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/7#discussioncomment-20686473), following P06 baseline closure (completed: [`P06_BASELINE_CLOSURE.md`](../p06/P06_BASELINE_CLOSURE.md)) |
| Status | Reconciled against the accepted P06 baseline, implemented and validated offline. **Submitted for review.** |
| Branch / base | `p07-workforce-intelligence` → base `main` (accepted P06 baseline `86a1e97`) |
| **Tested commit** | `fd2a125c8b219b858c49d29656c596e87f648d22` (see `docs/evidence/p07/TESTED_COMMIT`): a merge of the accepted baseline into P07 together with the authorization, disclosure and attribution carry-forward. It supersedes the prepared commit `6292061`. |
| Repomix | `docs/evidence/p07/repomix-p07-fd2a125.xml` · SHA-256 `5708577728440b3e5aa5341c85e2eea1170c1411d51f78f23116aec1ad7b7c4c` (252 files, security check clean) |
| Migration head | `0008_p07` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p07-workforce-intelligence` · `fd2a125c8b219b858c49d29656c596e87f648d22` (`docs/evidence/p07/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P07_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P07 branch was based on the pre-acceptance P06 commit `056650f`. P06 then changed during reconciliation (authorization carry-forward, recurrence attribution and presentation fixes), so the accepted baseline **differs** from the base P07 was built on.
  * The submitted P06 Repomix was first verified: regenerated from `e52ab62` with the identical SHA-256 `2c44750f…3732`.
  * PR #7 was merged as `49a1f52`, and the closure record was merged as `86a1e97` ([`P06_BASELINE_CLOSURE.md`](../p06/P06_BASELINE_CLOSURE.md)).
* **Merge.** The accepted baseline `86a1e97` was merged into P07. Git merged it without conflicts. The stacked branch's own edits to earlier phase reports were superseded: after the merge, `docs/p00`–`docs/p06`, the gap register and the tracker are identical to the accepted baseline.
* **Accepted controls carried forward:**
  * capability-and-scope authorization (P01-FIND-001/002 through P06-AUTHZ);
  * bounded parsing and fenced worker denial (P02-FIND-001/002);
  * historical attribution at the cut-off (P02-FIND-003, P03-FIND-001, P04-FIND-001; P06 recurrence attribution);
  * the read-only agentic layer (P04);
  * decision accountability and intervention lifecycle integrity (P05);
  * governed outcome measurement (P06).
  * P07 adds no background job.
* **Accepted limitations carried forward, not passed:** P00-L1 through P06-L14, and P15-GAP-0007 (open).

## Authorization, disclosure and attribution carry-forward

`backend/app/modules/workforce.py` was reviewed endpoint by endpoint:

| P07 area | Before (prepared P07 on the accepted baseline) | Now |
|---|---|---|
| Coverage, skills, dependencies, workload, CSV export | Rows from the **union of all grants**, so an organization-level grant without a workforce capability plus `workforce.read` on one offering exposed every offering's shifts, skills matrix and names | Rows only for offerings where the caller holds `workforce.read` (or `workforce.aggregate` for the aggregate view) |
| Named detail | One level per user: `workforce.named` held **anywhere** gave names for every visible offering | Names only where `workforce.named` is held **for that offering**; counts-only detail elsewhere |
| Support requests: list, detail, create | Union scope; creating used `sees()`; naming staff needed `workforce.named` anywhere | `workforce.request` **for the offering** (404 otherwise); naming staff needs `workforce.named` for it |
| Approve, decline, complete, cancel (P07-I01) | `workforce.approve` held anywhere | `workforce.approve` **for the request's offering**, rechecked against current grants with the expected version |
| Request `Idempotency-Key` | Any matching key replayed, returning another person's request id | Replays only the same requester's request for the same offering (409 `IDEMPOTENCY_KEY_REUSED` otherwise) |
| Small-group disclosure (P07-S01) | A suppressed specialist count ("fewer than 3") was still recoverable from the dependency label (critical = 1, elevated = 2); the aggregate CSV export carried **shift-level** rows the API withholds | A suppressed count gets one label, "Small group: detail withheld". The aggregate export carries the **same daily aggregate** as the API |
| Workload: historical attribution | Records counted in their **current** offering | Records counted in the offering in their **as-of observation** (P03-FIND-001 principle) |
| Workload: capacity denominator | Rostered hours were summed through a join on coverage rows, so a roster assignment counted once **per skill row** sharing its shift | Each roster assignment's hours in the window are counted **once** |

**Confirmed by execution.** The new `tests/test_p07_authz_scope.py` (5 tests) was run on the merged code before the carry-forward, and **all 5 failed** (`docs/evidence/p07/authz-carry-forward/before-uncorrected-merge.txt`). Two further reproductions are in the same file:
* adding a second skill row for an already-rostered developer shift raised rostered hours from 95.9 to 103.9;
* an identity lead reusing the developer request's key received HTTP 201 with that request's id.

All 5 pass on `fd2a125`. The existing P07 tests (F01, F02, S01, I01, U01) pass unchanged, and the seeded workload figures are unchanged, because the synthetic roster has one skill per shift and its records have not moved.

**No change** to the schema, metrics, coverage rules or request lifecycle. Workload remains offering-level, and no individual is scored or ranked.

## Data-model alignment (P07-DEV-002, for your disposition)

Compared with the approved P07 entities (Set 02 v2.0.0 `phase-feeders/P07_IMPLEMENTATION_FEEDER.md`, *Domain entities*):

| Approved entity | Prepared implementation |
|---|---|
| `coverage_shift(org_id, team_id, offering_id, start, end, roles_required, available, version)` | `coverage_shift(org_id, offering_id, skill_id, shift tstzrange, required, declared_available, source_id)`: keyed by offering and **skill** (roles are skills); no `team_id` or `version`. Rows are append-only fixture evidence with provenance |
| `skill`; scoped `member_skill` with validity | As approved (`member_skill.valid tstzrange`, scoped by offering) |
| `staffing_dependency` | **Derived on read** from valid `member_skill` rows (`GET /workforce/dependencies`); not stored |
| `workload_snapshot(team, cutoff, work, eligibility)` | **Derived on read** at offering level for the roster window; not stored (same approach as P03-L7) |
| `support_request(type, scope, reason, owner, status)` | As approved, plus `version` and an append-only transition log |
| Named data with explicit grant and **retention policy** | Explicit grant implemented (`workforce.named` per offering); **retention policy not implemented** (P07-L16) |

I did not add speculative schema to close these. The options are:
* (a) accept the derived-on-read dependency and workload views and the skill-keyed coverage shift as the bounded implementation for P07; or
* (b) direct a specific schema change.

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
  * Specialist dependency shows how many people hold a skill (critical ≤ 1, elevated 2), not how they perform. For aggregate viewers, a count below the minimum group is withheld together with its label.
* **Disclosure is enforced server-side** across the API and the CSV export (`GET /workforce/export.csv`, BFF route `/workforce/export`):
  * **named** (`workforce.named` for the offering: operations manager, offering lead within scope) sees names;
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
  * **Team workload**: bar chart and table, with a definitions card: workload (demand), capacity (rostered hours), new items per rostered hour (demand intensity, **not** utilization or performance), and closures (by the offering, **not** anyone's productivity). A missing roster shows "no roster evidence", not zero.
  * **Support requests**: list and form, plus a detail page with history and supervisor actions.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P07-F01 fully staffed vs uncovered windows | `test_f01_*`: 27 Nov 08:00, from the supplied fixture: identity is required 1 / available 1, covered; developer is required 1 / available 0, gap 1, with Femi not counted (skill expired). ERP evening is 1/2, a gap. Browser: `p07-coverage` | **PASS** |
| P07-F02 roster removed or skill expired | `test_f02_*`: network weekend shifts have no roster → unknown, with available and gap left empty; workload flags the unrostered shifts. Expiring Elif's skill on 25 Nov increases developer gaps, sets later shifts to 0 available and makes the dependency critical with 0 specialists | **PASS** |
| P07-S01 leadership names and indirect export | `test_s01_*`: no names or staff refs anywhere in leadership's coverage, skills, dependencies, workload or CSV export; the developer skill count is suppressed (1 < 3); leadership has no access to requests; the auditor gets 403; the identity lead's view and export are scoped; the other org sees nothing. Browser: `p07-leadership-aggregate`, `p07-leadership-skills` | **PASS** |
| P07-I01 retry after role change | `test_i01_*`: a retry with an old version → `STALE_VERSION`; after the requester's grant is revoked, the retry is denied and the request stays approved | **PASS** |
| P07-U01 temporary pairing request | `test_u01_*` and browser `p07-request-pairing` / `p07-supervisor-approve`: the owner team is Developer Platform Engineering, the requester Noah Fischer, the named person Elif Kaya; the lead cannot approve; the supervisor approves and completes; the trail and the audit actions are exact | **PASS** |
| P07-AUTHZ capability-scoped reads, names, requests and approvals; small-group inference; as-of workload attribution | `test_reads_follow_workforce_read_scope`, `test_named_detail_follows_named_scope`, `test_requests_follow_request_and_approve_scope`, `test_aggregate_view_does_not_infer_small_groups`, `test_workload_attribution_and_rostered_hours`: no out-of-scope rows or names in API or export; 404 for out-of-scope requests and creation; 409 on key reuse; 403 to approve another offering's request, which stays requested at version 1; withheld label for suppressed counts; daily-only aggregate export; moved record stays in its observed offering; rostered hours counted once | **PASS** |
| Regression | P00–P06 suites passing unchanged on the merged code | **PASS** |

Totals: backend **79/79 tests OK** (P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9, P07 10: workforce 5 + carry-forward 5), web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Outstanding limitations

Proposed for reviewer disposition (recorded OPEN in the gap register; not represented as accepted):

* **P07-L15** · The supplementary synthetic roster covers one week (23–29 Nov 2026). Workload and capacity use that window only.
* **P07-L16** · A retention policy for named workforce data is **not implemented**, although the approved model names one. Named data is protected by explicit per-offering grants only.
* **P07-L17** · A person holding both organization-wide aggregate access and detail access for some offerings receives the detail view for those offerings only; the organization-wide aggregate is not combined into the same view. This fails safe.
* **P07-DEV-002** · Dependency and workload views are derived on read, and coverage shifts are keyed by skill (see *Data-model alignment*); awaiting your disposition.

Carried forward and still open: P00-L1 through P06-L14, and P15-GAP-0007.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P07 · tested 2026-12-24 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p07-workforce-intelligence` |
| Predecessor commit | `86a1e97da622e32adb34abb0e8a9f611a0d9cc22` (accepted P06 main `49a1f52` plus its closure record) |
| Current tested commit | `fd2a125c8b219b858c49d29656c596e87f648d22` |
| Business requirements covered | BR-011, BR-012 |
| Parent validations | VA-06 |
| Result ledger | [`docs/p07/P07_ACCEPTANCE_LEDGER.csv`](P07_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | No change to the P02 intake contract; no live HR or roster integration; no staff scoring, ranking, automated allocation or personnel decision; no surveillance. |
| Open decisions | Disposition of P07-DEV-002 and P07-L15..L17. |
| UI and adapter paths | UI in phase (captured). Adapter: synthetic roster, skills and coverage fixtures (captured). |

**Changed paths.** 22 source and documentation paths changed between the accepted baseline `86a1e97` and `fd2a125` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 2
* `backend/fixtures`: 3
* `backend/migrations/versions`: 1
* `backend/tests`: 2
* `backend/tools`: 1
* `docs/p07`: 2
* `scripts/ui/specs`: 1
* `web/app`: 1
* `web/app/(app)`: 6
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `fd2a125c8b219b858c49d29656c596e87f648d22` on a fresh database with synthetic data (`docs/evidence/p07/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`). They are developer-executed and not independently verified.

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 79 tests in 18.024 s | `docs/evidence/p07/backend-tests.txt` |
| Carry-forward reproduction before correction | 5 of 5 failed on the merged, uncorrected code, plus the rostered-hours and key-reuse reproductions | `docs/evidence/p07/authz-carry-forward/before-uncorrected-merge.txt` |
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
| File | `docs/evidence/p07/repomix-p07-fd2a125.xml` |
| SHA-256 | `5708577728440b3e5aa5341c85e2eea1170c1411d51f78f23116aec1ad7b7c4c` (`repomix-p07-fd2a125.xml.sha256`) |
| Source | Tested commit `fd2a125c8b219b858c49d29656c596e87f648d22` (clean worktree) |
| Files packed | 252 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

The prepared Repomix `repomix-p07-6292061.xml` (`5296eb1f…39db`) stays in history.

## Requested reviewer disposition

* **Phase acceptance:** please review P07 at tested commit `fd2a125c8b219b858c49d29656c596e87f648d22` and record a formal accept or reject at the phase acceptance gate.
* **P07-DEV-002:** please choose option (a) or (b) under *Data-model alignment*.
* **Outstanding limitations:** please confirm whether P07-L15, P07-L16 and P07-L17 are acceptable as recorded (non-blocking).
* **Merge:** the PR for `p07-workforce-intelligence` targets `main` and stays unmerged until P07 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* No new current-phase defect. The authorization, disclosure and attribution carry-forward is recorded as P07-AUTHZ in the ledger, reproduced before correction and validated.
* **P07-DEV-002** · Data-model deviation, awaiting change-control disposition.
* **P07-L15**, **P07-L16**, **P07-L17** · Proposed limitations, OPEN, awaiting reviewer disposition.
* Retained: P15-GAP-0001..0007; P00-L1 through P06-L14 (OPEN); P06-DEV-001 (accepted, option a).

## CONTINUITY

Next is P08 · Leadership and Planning Centre, after formal P07 acceptance. P10 and live AI provider execution remain unauthorized, and external write-back stays disabled.
