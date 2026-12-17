# P08 · Leadership and Planning Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P08 · Leadership and Planning Centre |
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P07 acceptance** (stacked branch). |
| Branch / base | `p08-executive-reviews` → base `p07-workforce-intelligence` |
| **Tested commit** | `c110dc37cf6efc647f2c3c1bef9493b9774900be` |
| Repomix | `docs/evidence/p08/repomix-p08-c110dc3.xml` · SHA-256 `30bf6e493a28e02f6ad2485caa0f0c5118c6149f1165bfdf76024217167a42b7` (223 files, security check clean) |
| Migration head | `0009_p08` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p08-executive-reviews` · `c110dc37cf6efc647f2c3c1bef9493b9774900be` (`docs/evidence/p08/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P08_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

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
| P08-U01 scenario authoring and leadership review journey | Browser: `p08-scenarios` → `p08-author-scenario` → `p08-scenario-backup-version` → `p08-leader-scenario` (no names) → `p08-prepare-review` → `p08-approve-review` (approve, then create the export) → `p08-weekly-history` (auditor) → `p08-lead-denied` → `p08-other-org` | **PASS** |
| Regression | P00–P07 suites passing | **PASS** |

Totals: backend **48/48 tests OK**, web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Outstanding limitations

* **PDF export** is an optional enhancement (Product Lead decision); CSV is the approved format.
* Scenario demand uses opened work in the synthetic roster week; it is a bounded exploration, not a forecast.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P08 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p08-executive-reviews` |
| Predecessor commit | `6292061e09babbfa97a72e3a78963cf83fbb0e31` (P07 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `c110dc37cf6efc647f2c3c1bef9493b9774900be` |
| Business requirements covered | BR-017, BR-018 |
| Parent validations | VA-09, VA-10 |
| Result ledger | [`docs/p08/P08_ACCEPTANCE_LEDGER.csv`](P08_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | PDF export (recorded as an optional enhancement, P15-GAP-0005). |
| Open decisions | None. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 15 source and documentation paths changed between the predecessor tested commit `6292061` and `c110dc3` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 1
* `docs/p07`: 1
* `scripts/ui/specs`: 1
* `web/app/(app)`: 5
* `web/app/_components`: 1
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `c110dc37cf6efc647f2c3c1bef9493b9774900be` on a fresh database with synthetic data (`docs/evidence/p08/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 48 tests in 8.109 s | `docs/evidence/p08/backend-tests.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p08/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p08/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0009_p08"}` | `docs/evidence/p08/stack-start.txt` |
| Browser journey | **PASS**: 9 of 9 steps | `docs/evidence/p08/ui-journey.txt` |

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
| `p08-weekly-history` | auditor@demo /leadership/reviews | PASS |
| `p08-lead-denied` | lead.identity@demo /leadership/reviews | PASS |
| `p08-other-org` | manager@other /leadership/reviews | PASS |

**Screenshots** (`docs/evidence/p08/screenshots/`, 18 files): `p08-approve-review-desktop.png`, `p08-approve-review-narrow.png`, `p08-author-scenario-desktop.png`, `p08-author-scenario-narrow.png`, `p08-lead-denied-desktop.png`, `p08-lead-denied-narrow.png`, `p08-leader-scenario-desktop.png`, `p08-leader-scenario-narrow.png`, `p08-other-org-desktop.png`, `p08-other-org-narrow.png`, `p08-prepare-review-desktop.png`, `p08-prepare-review-narrow.png`, `p08-scenario-backup-version-desktop.png`, `p08-scenario-backup-version-narrow.png`, `p08-scenarios-desktop.png`, `p08-scenarios-narrow.png`, `p08-weekly-history-desktop.png`, `p08-weekly-history-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p08/repomix-p08-c110dc3.xml` |
| SHA-256 | `30bf6e493a28e02f6ad2485caa0f0c5118c6149f1165bfdf76024217167a42b7` (`repomix-p08-c110dc3.xml.sha256`) |
| Source | Tested commit `c110dc37cf6efc647f2c3c1bef9493b9774900be` |
| Files packed | 223 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P08 at tested commit `c110dc37cf6efc647f2c3c1bef9493b9774900be` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p08-executive-reviews` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* **P15-GAP-0005** · NONBLOCKING_UX_PRODUCT_GAP · OPTIONAL_ENHANCEMENT · OPEN: A formatted PDF of the approved review for distribution.

## CONTINUITY

next is P09 (stacked branch `p09-integration-hub`).
