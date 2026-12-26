# P08 · Leadership and Planning Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P08 · Leadership and Planning Centre |
| Phase post | [Discussion #9](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/9) |
| Authorization | P08 **AUTHORIZED** in the [P07 acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/8#discussioncomment-20687978), following P07 baseline closure (completed: [`P07_BASELINE_CLOSURE.md`](../p07/P07_BASELINE_CLOSURE.md)) |
| Status | Reconciled against the accepted P07 baseline, implemented and validated offline. **Submitted for review.** |
| Branch / base | `p08-executive-reviews` → base `main` (accepted P07 baseline `3705953`) |
| **Tested commit** | `2a4bdda435ac6c10164aaa1b9c7b643efecd27b3` (see `docs/evidence/p08/TESTED_COMMIT`): a merge of the accepted baseline into P08 together with the authorization, disclosure and attribution carry-forward and the Leadership centre. It supersedes the prepared commit `c110dc3`. |
| Repomix | `docs/evidence/p08/repomix-p08-2a4bdda.xml` · SHA-256 `a0bd84d23442d160578b112dab5e96d98ab4a3555e9bee09ec0a092d5bbbacd6` (278 files, security check clean) |
| Migration head | `0009_p08` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p08-executive-reviews` · `2a4bdda435ac6c10164aaa1b9c7b643efecd27b3` (`docs/evidence/p08/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P08_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P08 branch was based on the pre-acceptance P07 commit `ad56f9e`. P07 then changed during reconciliation (per-offering workforce authorization, small-group disclosure, as-of workload attribution), so the accepted baseline **differs** from the base P08 was built on.
  * The submitted P07 Repomix was first verified: regenerated from `fd2a125` with the identical SHA-256 `57085777…7c4c`.
  * PR #8 was merged as `e5ce680`, and the closure record was merged as `3705953` ([`P07_BASELINE_CLOSURE.md`](../p07/P07_BASELINE_CLOSURE.md)).
* **Merge.** The accepted baseline `3705953` was merged into P08.
  * One textual conflict, in the gap register: the prepared branch had recorded the PDF-export gap under `P15-GAP-0005`, an id the accepted baseline already uses. The accepted register was kept and the gap re-added as **P15-GAP-0010**. After the merge, `docs/p00`–`docs/p07` and the tracker are identical to the accepted baseline.
  * **The unchanged merge did not run.** P07 reconciliation added a required disclosure-level argument to `compute_coverage`, so the P08 seed failed with `TypeError` (`docs/evidence/p08/authz-carry-forward/before-uncorrected-merge.txt`, section 1). P08 now passes the caller's P07 access level; that compatibility change alone made the prepared P08 tests pass 5/5.
* **Accepted controls carried forward:**
  * capability-and-scope authorization (P01-FIND-001/002 through P07-AUTHZ);
  * bounded parsing and fenced worker denial (P02-FIND-001/002);
  * historical attribution at the cut-off (P02-FIND-003, P03-FIND-001, P04-FIND-001, P06 recurrence, P07 workload);
  * the read-only agentic layer (P04); decision accountability and intervention lifecycle integrity (P05);
  * governed outcome measurement (P06); workforce privacy and aggregate disclosure (P07).
  * P08 adds no background job and no write to staffing, roster, skill or ticket data.
* **Accepted limitations carried forward, not passed:** P00-L1 through P07-L17 (P07-L16 retention remains a production blocker), P15-GAP-0007 and P15-GAP-0009 (open). P15-GAP-0008 is remediated in this phase, pending your confirmation (below).

## Authorization, disclosure and attribution carry-forward

`backend/app/modules/leadership.py` was reviewed endpoint by endpoint:

| P08 area | Before (prepared P08 on the accepted baseline) | Now |
|---|---|---|
| Scenarios: list, comparison, author, new version | `scenarios.read`/`scenarios.manage` held **anywhere**, so an operations manager scoped to one offering listed every scenario and authored portfolio-wide scenarios over every offering's roster | Scenarios cover the whole portfolio's staffing evidence, so they need an **organization-level** scenarios grant; authoring also needs organization-level `workforce.read`, and removing a named specialist organization-level `workforce.named` (403 otherwise, nothing written) |
| Scenario disclosure | Every viewer, including aggregate-only leadership, saw `required` and `available` **per uncovered shift**, re-exposing the shift-level staffing detail P07 withholds; staff refs shown with `workforce.named` held anywhere | Shift staffing counts only with organization-level `workforce.read`; the page says they are withheld. Staff refs only with organization-level `workforce.named`, otherwise "a specialist" |
| Scenario demand attribution | Records counted in their **current** offering | Records counted in the offering of their **as-of observation** (P03-FIND-001) |
| Reviews: list, detail, prepare | `reviews.read`/`reviews.manage` held anywhere; every review in the organization listed | A review is visible only with `reviews.read` or `reviews.manage` **for every offering in its scope** ("all" needs an organization-level grant; 404 otherwise). Preparing needs `reviews.manage` and `portfolio.read` over the requested scope; linking scenarios needs organization-level scenario access |
| Approve, export, download | `reviews.approve` / `reviews.export` held anywhere; download rechecked only that `reviews.export` was still held somewhere | Each needs the capability **for every offering in the review's scope**; download rechecks this against **current** grants |
| Scorecard interventions | Counted every intervention in the organization by its **current** status, so preparing the same review later changed the figures and an offering-scoped review counted other offerings | Counted for the review's offerings only, with each intervention's status **as of the cut-off** from the append-only transition history (P05) |
| Scorecard offerings | Portfolio rows from `portfolio.read` scope only | Rows from `portfolio.read` or `reviews.manage` scope, then limited to the review scope (prepare already requires both) |

**P15-GAP-0008 (aggregate inference), remediated.** The aggregate coverage response no longer returns `required` and `available` totals. API, UI and export now give the same figures: shifts, shifts with a gap and unknown shifts by offering and day. Neither the UI nor the export used the removed totals.

**Confirmed by execution.** The new `tests/test_p08_authz_scope.py` (7 tests) was run on the merged code with only the compatibility argument, and **all 7 failed** (`docs/evidence/p08/authz-carry-forward/before-uncorrected-merge.txt`, sections 2–3). Examples:
* an identity-scoped leader approved an all-offering review (HTTP 200);
* moving one record to another offering changed scenario demand from 24 to 23;
* the same review prepared at the same cut-off after an intervention changed status gave different counts;
* leadership read `available 1` for a single developer shift.

All 7 pass on `2a4bdda`. The prepared P08 tests (F01, F02, S01, I01, U01) pass unchanged.

**No change** to the schema, metrics, scenario method, review lifecycle or export rules. No new business rule: the scope checks apply the existing capabilities to the review's own frozen scope.

## Data-model alignment (P08-DEV-003, for your disposition)

Compared with the approved P08 entities (Set 02 v2.0.0 `phase-feeders/P08_IMPLEMENTATION_FEEDER.md`, *Domain entities*):

| Approved entity | Prepared implementation |
|---|---|
| `scenario(org_id, baseline_snapshot_id, title, status)` | `scenario(org_id, title, status 'exploration', created_by)`: no `baseline_snapshot_id`; **each version freezes its own baseline** and the workforce source checksums it was calculated from |
| `scenario_version(inputs, assumption_source, author, cutoff)` | As approved, plus `version`, frozen `baseline`, `result` and `evidence`; immutable (trigger). The roster evidence is pinned by checksum rather than a cut-off timestamp |
| `scenario_result(coverage, uncovered_windows, sensitivity, limitations)` | **Embedded** as `scenario_version.result` (same fields), immutable with the version; not a separate table |
| `operating_review(org, period, cadence, scope, cutoff, state)` | As approved; the period is `cadence` + `window_days` ending at `cutoff`. Adds `version` and approval fields; immutable once approved (trigger) |
| `scorecard_metric` version/evidence | **Embedded** as the frozen `operating_review.scorecard` with the P03 policy version and provenance, numerators and denominators; not a separate table |
| `export_artifact(reviewer_scope, format, rules_version, expires_at)` | As approved except `reviewer_scope`: the scope is the review's frozen scope, **rechecked against current grants at download**. Adds columns, removed columns and SHA-256 |

I did not add speculative schema to close these. The options are:
* (a) accept the embedded immutable results and scorecard and the review-derived export scope as the bounded implementation for P08; or
* (b) direct a specific schema change.

## Product Lead decision applied

**CSV export only.** PDF export is recorded below as an optional enhancement and is not implemented.

## Implementation summary

* **Staffing scenarios.** These are bounded, deterministic explorations on the P07 coverage evidence.
  * Each scenario can remove a specialist for a time window, add backup people for that window, and apply a demand multiplier (0.5–2.0).
  * Every **version is immutable** (trigger). It pins the inputs, the assumption source, the frozen baseline, the result and the evidence (workforce source checksums and the method `deterministic-coverage-v1`).
  * Each result includes covered, unserved and unknown shifts, the list of unserved windows, covered hours, demand per covered hour with ±10% sensitivity, and limitations. Unknown shifts are excluded, never assumed to be covered.
  * **Scenarios never write staffing, roster, skill or ticket data.** The test fingerprints those tables to prove it.
  * Pages label every scenario as a "Hypothetical schedule", not a committed plan.
  * Viewers without named access (leadership) see assumptions with staff refs redacted to "a specialist".
* **Operating reviews** (daily 1-day, weekly 7-day or monthly 28-day windows):
  * An operations manager prepares a review, which **freezes the scope, cut-off and scorecard**.
  * The scorecard holds the P03 measures with numerators and denominators. Values below the policy minimum show as unavailable, never zero, and no targets are invented. It also counts interventions at the cut-off and lists any attached scenario versions.
  * Leadership approves with a note and `expected_version`. **Approved reviews are immutable** (trigger).
* **Exports** (rules `export-rules-v1`):
  * Only leadership can export, and only an approved review.
  * Columns are limited to an allow-list. **Injected or restricted columns are removed and recorded.** If nothing allowed remains, the request returns 422.
  * The CSV is stored with its SHA-256, is immutable and expires after 24 hours.
  * **Download re-checks the caller's current grants and the expiry** through the BFF route `/leadership/exports/{id}` (401/403 after revocation, 410 after expiry). Every download is audited.
* **Leadership centre** (`/leadership`, new in reconciliation, P07 review UI priorities):
  * One page in executive order: portfolio at the latest cut-off, operating reviews, staffing scenarios, workforce coverage and specialist dependency, each linking to its full workspace.
  * Every panel is labelled as a **measured fact**, a **planning assumption** or a **human decision**.
  * A panel the viewer may not see says so instead of disappearing; each panel loads under the viewer's own grants.
  * It shows coverage gaps and unknown shifts by offering and dependency risk counts, never individual measures.
* **API:** `GET/POST /leadership/scenarios`, `POST /leadership/scenarios/{id}/versions`, `GET /leadership/scenarios/{id}/comparison?a=&b=`, `GET/POST /leadership/reviews`, `GET /leadership/reviews/{id}`, `POST /leadership/reviews/{id}/approve`, `POST /leadership/reviews/{id}/exports`, `GET /leadership/exports/{id}`.
* **UI:**
  * **Staffing scenarios**: list and authoring form.
  * **Scenario comparison**: KPIs with deltas, paired before/after coverage bars, demand sensitivity, unserved windows, version timeline with assumptions, limitations, and a "Try another version" form.
  * **Operating reviews**: history and the prepare form (cadence, scope, attached scenarios).
  * **Review detail**: frozen scorecard with denominators, a bar chart, interventions, attached scenarios, approval, the export form with column choice, and the export list with download.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P08-F01 remove a specialist across two shifts, then backup | `test_f01_*`: removing the person rostered on two consecutive identity shifts makes exactly those two windows unserved (required 1, available 0, gap delta +2); the backup version restores them (delta −2, no unserved windows); sensitivity is bounded; the staffing fingerprint is unchanged; demand ×5 is rejected; leadership cannot author. Browser: `p08-author-scenario`, `p08-scenario-backup-version` | **PASS** |
| P08-F02 assumptions change after approval | `test_f02_*`: after approval, a new scenario version and a change to an ERP skill's validity leave the review's scorecard, attached scenario totals and version-1 comparison unchanged; triggers reject edits to the approved review and to scenario versions | **PASS** |
| P08-S01 revoked role or injected export field | `test_s01_*`: `staff_names`, `assignee_email` and `title` are removed and recorded, and the CSV header holds only the allowed columns; only-restricted columns → 422; the manager cannot export; a draft review gets `NOT_APPROVED`; after the exporter's grant is revoked the download is refused; the other org is refused; an expired export → 410 | **PASS** |
| P08-I01 report vs saved scorecard, calendar and cut-off | `test_i01_*`: a monthly review uses a 28-day window at the frozen cut-off; the downloaded CSV's SHA-256 matches; every offering's opened, closed, backlog, SLA rate and denominator equal the saved scorecard (blank stays blank); totals equal the live P03 summary at the same cut-off and window | **PASS** |
| P08-AUTHZ carry-forward | `tests/test_p08_authz_scope.py`, 7 tests: scenarios need organization-level grants; scenario disclosure; reviews, approval, export and download follow the review scope; scorecard interventions as of the cut-off; scenario demand by as-of offering; aggregate coverage has no isolatable counts. 7/7 failed before the carry-forward | **PASS** |
| P08-U01 scenario authoring and leadership review journey | Browser: `p08-scenarios` → `p08-author-scenario` → `p08-scenario-backup-version` → `p08-leader-scenario` (no names) → `p08-prepare-review` → `p08-approve-review` (approve, then create the export) → `p08-leadership-centre` (leader) → `p08-centre-restricted` (identity lead) → `p08-weekly-history` (auditor) → `p08-lead-denied` → `p08-other-org` | **PASS** |
| Regression | P00–P07 suites passing on the merged accepted baseline | **PASS** |

Totals: backend **91/91 tests OK** (P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9, P07 10, P08 12), web typecheck and production build OK, UI journey **11/11 PASS** at 1440 px and 390 px.

## Outstanding limitations

Proposed for your disposition:

* **P08-L18.** Scenario demand is opened work in the one-week synthetic roster window, scaled by an optional multiplier with ±10% sensitivity. It is a bounded exploration, **not a forecast**.
* **P08-L19.** Scenarios need organization-level grants. Offering-scoped holders of scenario capabilities are refused rather than shown a partial portfolio; offering-scoped scenarios would need an approved scoping rule.
* **P08-DEV-003.** Data-model alignment above.
* **P15-GAP-0010.** PDF export is an optional enhancement (Product Lead decision); CSV is the approved format.
* **P15-GAP-0011.** Broader leadership UX (scorecard-to-record drill-down, review-to-review comparison, decision-to-action links) recorded for the final stage.

Scenario results and review scorecards are **frozen at creation** and stored immutably; they are not re-derived. Coverage, dependency and workload views remain derived on read (P07-DEV-002).


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P08 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p08-executive-reviews` |
| Predecessor commit | `3705953afe06a7e0e9b2cef7e4b323f07b938199` (accepted P07 baseline on `main`, including the P07 closure record) |
| Current tested commit | `2a4bdda435ac6c10164aaa1b9c7b643efecd27b3` |
| Business requirements covered | BR-017, BR-018 |
| Parent validations | VA-09, VA-10 |
| Result ledger | [`docs/p08/P08_ACCEPTANCE_LEDGER.csv`](P08_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | PDF export (optional enhancement, P15-GAP-0010); forecasting; any write to staffing, roster, skill or ticket data; P10 automation. |
| Open decisions | P08-DEV-003, P08-L18, P08-L19 and confirmation of the P15-GAP-0008 remediation. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 20 source and documentation paths changed between the accepted baseline `3705953` and `2a4bdda` (evidence excluded):

* `backend/app`: 2 (`core.py`, `seed_demo.py`) · `backend/app/modules`: 3 (`leadership.py` new; `__init__.py` router; `workforce.py` aggregate summary)
* `backend/migrations/versions`: 1 · `backend/tests`: 2 (`test_p08_leadership.py`, `test_p08_authz_scope.py`)
* `docs/p08`: 2 · `scripts/ui/specs`: 1
* `web/app/(app)/leadership`: 6 (Leadership centre, reviews, scenarios, export route) · `web/app/_components`: 1 · `web/app/_lib`: 1 · `web/app/styles.css`

## Actual validation results

These were run against the tested commit `2a4bdda435ac6c10164aaa1b9c7b643efecd27b3` on a fresh database with synthetic data (`docs/evidence/p08/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 91 tests in 22.319 s | `docs/evidence/p08/backend-tests.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p08/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p08/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0009_p08"}` | `docs/evidence/p08/stack-start.txt` |
| Browser journey | **PASS**: 11 of 11 steps | `docs/evidence/p08/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p08-scenarios` | manager@demo /leadership/scenarios | PASS |
| `p08-author-scenario` | manager@demo /leadership/scenarios | PASS |
| `p08-scenario-backup-version` | manager@demo /leadership/scenarios | PASS |
| `p08-leader-scenario` | leader@demo /leadership/scenarios | PASS |
| `p08-prepare-review` | manager@demo /leadership/reviews | PASS |
| `p08-approve-review` | leader@demo /leadership/reviews | PASS |
| `p08-leadership-centre` | leader@demo /leadership | PASS |
| `p08-centre-restricted` | lead.identity@demo /leadership | PASS |
| `p08-weekly-history` | auditor@demo /leadership/reviews | PASS |
| `p08-lead-denied` | lead.identity@demo /leadership/reviews | PASS |
| `p08-other-org` | manager@other /leadership/reviews | PASS |

**Screenshots** (`docs/evidence/p08/screenshots/`, 22 files): each step at `-desktop.png` and `-narrow.png`, plus `journey-results.json`.

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p08/repomix-p08-2a4bdda.xml` |
| SHA-256 | `a0bd84d23442d160578b112dab5e96d98ab4a3555e9bee09ec0a092d5bbbacd6` (`repomix-p08-2a4bdda.xml.sha256`) |
| Source | Tested commit `2a4bdda435ac6c10164aaa1b9c7b643efecd27b3` |
| Files packed | 278 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P08 at tested commit `2a4bdda435ac6c10164aaa1b9c7b643efecd27b3` and record a formal accept or reject at the phase acceptance gate.
* **Data model:** P08-DEV-003, option (a) or (b).
* **Outstanding limitations:** please confirm P08-L18 and P08-L19 as recorded (non-blocking).
* **P15-GAP-0008:** please confirm the remediation, or direct a different disclosure rule.
* **Merge:** the PR for `p08-executive-reviews` now targets `main` and stays unmerged until P08 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass. These are developer-executed results on synthetic data, not independent verification.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* **P15-GAP-0010** · NONBLOCKING_UX_PRODUCT_GAP · OPTIONAL_ENHANCEMENT · OPEN: a formatted PDF of the approved review (renumbered from the colliding P15-GAP-0005).
* **P15-GAP-0011** · NONBLOCKING_UX_PRODUCT_GAP · RECORDED_FOR_FINAL_STAGE · OPEN: scorecard-to-record drill-down, review-to-review comparison, decision-to-action links.
* **P15-GAP-0008** · TECHNICAL_GAP_PRIVACY · REMEDIATION_SUBMITTED_IN_P08 · OPEN pending confirmation.
* **P08-DEV-003**, **P08-L18**, **P08-L19** · disposition requested.

## CONTINUITY

Next is P09 · Enterprise Integration Centre (prepared branch `p09-integration-hub`), only after P08 is accepted and its baseline closed. P10 remains unauthorized; live AI execution and external write-back remain disabled.
