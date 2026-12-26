# P02 · Operational data management · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P02 · Operational data management |
| Phase post | [Discussion #3](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/3) |
| Status | **Focused corrective update** for P02-FIND-001, P02-FIND-002 and the history-visibility verification (review decision: PROCEED WITH CONDITIONS, [review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/3)). Corrected, re-validated and **submitted for formal P02 closure.** |
| Branch / base | `p02-operational-data` → base `main` (accepted P01) |
| Accepted predecessor | P01 · PASS WITH ACCEPTED LIMITATIONS ([acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/2#discussioncomment-20616156)) · accepted main commit `0d4aaa89a5bfa871e1ec57fe1be855a05a1b6fad` (closure merge `f743511`) · Repomix `docs/evidence/p01/accepted-baseline/repomix-p01-accepted-0d4aaa8.xml` SHA-256 `54d3b07d74a36463de7728fead0cccd3714d468f55c89b6c2cb0740d08ccc08a` |
| **Tested commit** | `98987762ed5cedbebc002ffee08c657ca4d0bc92` (see `docs/evidence/p02/TESTED_COMMIT`). It contains the focused corrections `388adaf` plus the final-review refinement `9898776`, and supersedes the reviewed reconciliation merge `e65b4be` (accepted baseline `f743511` merged into the prepared P02 commit `0190050`) and the pre-acceptance `b7f17a0`. |
| Repomix | `docs/evidence/p02/repomix-p02-9898776.xml` · SHA-256 `22ee9613fa29e6888ada4dfa7f857f994242549302aebe41d59d25a4d5e909b3` (124 files, security check clean). Earlier Repomixes stay in history: `388adaf` (`9f3c3a34…e3e3`) at `c94893c`, `e65b4be` (`141d11f2…642b`) at `6764b12`, `b7f17a0` (`767a669f…0499`). |
| Migration head | `0003_p02` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p02-operational-data` · `98987762ed5cedbebc002ffee08c657ca4d0bc92` (`docs/evidence/p02/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P02_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Focused corrective update (P02 engineering review)

The review accepted the reconciliation and the authorization carry-forward and asked for two bounded corrections plus a history-visibility check. Each issue was **confirmed by execution first**: `tests/test_p02_corrections.py` (7 tests) was run against `e65b4be`, and 6 of them failed or errored (`docs/evidence/p02/corrections/before-e65b4be.txt`). The seventh (`test_find002_stale_worker_cannot_commit_after_reclaim`) already held on `e65b4be` and is kept as a regression guard. All 7 pass on `9898776`.

A final review of the correction itself found that CSV parsing capped the header at 64 columns but still kept every column in each row. Rows now keep only the capped columns, matching XLSX, and `test_find001_columns_capped_consistently` covers both formats (`9898776`). The per-member ratio limit of 200 was checked against valid workbooks with 19,000 rows, which compress at about 16:1, so it does not reject legitimate files.

| Finding | Before (`e65b4be`) | Correction (`388adaf`, refined in `9898776`) | Targeted validation |
|---|---|---|---|
| **P02-FIND-001** Bounded spreadsheet parsing (`backend/app/modules/intake.py`) | The whole worksheet was read into memory before the row limit applied: 401 of 401 rows were consumed with the limit set to 50. A truncated sheet raised an unhandled `ParseError` (server error). | **Archive pre-check before openpyxl opens the file:** declared expanded size at most 50 MB, per-member ratio at most 200, at most 500 members, workbook part required. **Rows counted while reading:** refused at the first row beyond `MAX_ROWS` (blank rows bounded at twice the row limit; only the first 64 columns read and kept); CSV rows and columns likewise. Corrupt workbooks and CSV give controlled 422s. All checks run before any database write. | `test_find001_row_limit_enforced_while_parsing` (at most 52 rows consumed, 413), `test_find001_expansion_bounded_before_parsing` (413, workbook never opened), `test_find001_columns_capped_consistently` (CSV and XLSX keep 64 columns), `test_find001_malformed_spreadsheets_controlled` (non-zip, no workbook part, truncated sheet: 422). Batch, staged-row, record and observation counts are unchanged after every rejection. |
| **P02-FIND-002** Worker denial and fencing (`intake.py`, `backend/app/jobs.py`) | The denial branch reset the batch and job state in a separate, unfenced transaction. After worker A lost its lease to worker B, **A reset the batch to `staged`**. | `jobs.execute` commits the handler's writes and the final job state in **one transaction under the current fence**. Handlers lock their lease first with `jobs.hold`. A non-retryable refusal is returned as `jobs.Rejected` and recorded by a fenced update. A stale owner's transaction rolls back completely. | `test_find002_stale_worker_cannot_reset_batch_or_retry_state`: revocation → A claims → lease expires → B reclaims. A changes nothing (batch, fence, attempts, owner, error and audit untouched); B records the denial (job `failed`, batch `staged`, 1 audit). An authorized steward then commits the batch, and late runs of A or B change nothing. `test_find002_stale_worker_cannot_commit_after_reclaim`: a stale apply rolls back with no rows written. |
| **P02-FIND-003** History visibility across offering scopes (`GET /work-items/{id}/history`) | Access followed the current offering only. A lead of the new offering saw observations recorded while **another offering owned the record**, and the earlier owner lost access to its own period. | Approved rule: restricted viewers see their own offering scope, including the period when they were the historical owner. Each observation is visible by the offering it records, and each lifecycle event by the offering that owned the record at that time. The current projection is shown only for the current offering (`current_visible`); 404 when nothing is in scope. The UI shows a historical-only view. | `test_history_follows_offering_at_each_observation`: the developer lead sees only the developer observation and event; the identity lead sees only the identity observation and event with current fields withheld; an unrelated lead gets 404; the steward sees both. |

All corrections stay within the existing architecture: no new framework, no migration and no new functionality. P02 still adds no manual conflict-resolution workflow and no live connectors.

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P02 branch was based on the pre-acceptance P01 commit `1bf7df3`. P01 then changed during review (P01-FIND-001 and P01-FIND-002), so the accepted baseline **differs** from the base P02 was built on. The difference was reconciled, not ignored: the accepted baseline `f743511` (accepted main `0d4aaa8` plus its closure records) was merged into P02.
* **Merge conflicts resolved.**
  * `docs/gap-analysis/GAP_REGISTER.csv`: kept P15-GAP-0004 (P02) together with the accepted P01 findings and limitations.
  * `web/app/(app)/page.tsx`: kept the P02 shortcuts and the accepted organization-level check for Administration.
* **Accepted limitations carried forward, not passed:** P00-L1 (Docker Compose), P00-L2 (screen reader), P01-L3 (enterprise identity provider), P01-L4 (production CSRF).

## Authorization carry-forward (P01-FIND-001 and P01-FIND-002 applied to P02)

As the P01 acceptance directs, capability-specific authorization is preserved in P02, including aggregate queries and background workers. P02 code was reviewed endpoint by endpoint against the corrected foundation:

| P02 area | Before (prepared P02) | Now |
|---|---|---|
| Intake profiles, batches, preview, rows, commit (`intake.manage`) | Any grant that conferred `intake.manage`, including an offering-scoped one | **Organization-level** `intake.manage` required: a batch can create or change records in every offering |
| Incident and case explorers, work-item history (`records.read`) | Scoped by the union of all grants, so an organization-level grant without `records.read` widened the scope to every offering | Scoped by the `records.read` grants themselves |
| Data quality (`quality.read`) | Batch list, orphan-event count and event coverage were organization-wide for any quality reader | Record aggregates and held conflicts use the `quality.read` scope; organization-wide batch, orphan and coverage aggregates need organization-level `quality.read` (otherwise empty, marked `scope: offering`, and explained in the UI) |
| Background commit worker | Applied the batch once it was queued | Re-checks that the requester **still** holds organization-level `intake.manage` when the job runs. A denial is audited (`intake.batch.commit` · denied), is not retried, and returns the batch to `staged` so an authorized steward can commit it |
| Navigation and home shortcuts | Showed Data intake and Administration for any grant with the capability | Shown only with organization-level grants |

**Confirmed by execution.** The new `tests/test_p02_authz_scope.py` (4 tests) was run against the prepared P02 commit `0190050`: **3 failed and 1 errored** (`docs/evidence/p02/authz-carry-forward/before-prepared-p02-0190050.txt`). All 4 pass on `e65b4be`.

**One shared-code adjustment, disclosed.**
* `Ctx.require_org` (accepted in P01) now returns the ordinary denial message ("Your role does not permit this action.") when the capability is held in **no** scope. The organization-level message is kept for a capability that is held only for an offering.
* The status (403) and the decision are unchanged, and all P01 tests pass unchanged.
* The change keeps the P02 browser check `p02-lead-no-intake` reading the established message.
* `app/jobs.py` now returns the job's `created_by` from `claim`, so the worker can perform the re-check.

## Implementation summary

* **Reusable intake.** Uploads are CSV (UTF-8) or XLSX, at most 5 MB and 20,000 rows.
  * They go through **versioned import profiles**: column mapping plus status and priority maps. A file is **staged and previewed** before anything changes. The preview predicts new, newer, same-version and older rows and lists every rejection reason.
  * A commit needs an `Idempotency-Key` and the current `preview_version`. If the profile changed after staging, the preview is stale and the commit is refused (409).
* **Durable jobs (ADR-05).** A commit enqueues a PostgreSQL job, which the worker claims with `FOR UPDATE SKIP LOCKED`, a lease and a **monotonic fence**. Completion is guarded by the fence, so an expired owner's write rolls back.
* **Canonical ingest (ADR-04).**
  * Identity is `(org, connection namespace, record type, source ID)`, so the same source ID in two organizations is two isolated records.
  * Observations are append-only. The current projection advances **only** on a strictly newer provider version. An older version is kept as history, and an exact replay is ignored.
  * **Equal-version contradictions are preserved and held for steward review without overriding the accepted projection.** No manual resolution workflow was added, per the Product Lead's direction; the next newer source version supersedes the hold.
  * The ingest functions are shared with the P09 connector.
* **Reconciliation.** Every input row gets exactly one disposition: accepted, replayed, historical, conflicting (held) or rejected with a reason code. The batch totals are asserted to equal the row count before the commit completes.
* **Data quality.** The quality view shows missing priority, unmapped and missing resolvers, inferred closure times, orphan events, and **event-coverage windows**. Downstream phases therefore treat measures outside coverage as *unavailable*, not zero.
* **Security.**
  * Organization and instance columns are checked against the session: a foreign row is rejected (`FOREIGN_ORGANIZATION`) and nothing in the other org is touched.
  * XLSX files are read with `data_only=True`, so **formulas are never evaluated**. Formula-like text values (`=…`) are refused.
  * Unsupported or malformed files return 422, and scope-safe 404s apply across organizations.
* **Synthetic data.**
  * The supplied `fixture_records.csv` and `fixture_events.csv` are loaded **unchanged** through the same pipeline. Its `other`-org row is correctly rejected in `demo` and accepted in `other`.
  * A deterministic generator (`app/synthetic_data.py`, fixed seed and anchor) adds 90 days of fictional history in the **same fixture column contract**, without expanding the intake contract: 1,411 work items and 1,696 events.
  * One seeded re-send demonstrates a held conflict.
* **API:**
  * Profiles: `GET|POST /intake/profiles`, `GET /intake/profiles/{id}`, `POST /intake/profiles/{id}/versions`.
  * Batches: `POST /intake/batches` (multipart), `GET /intake/batches[/{id}[/preview|/rows]]`, `POST /intake/batches/{id}/commit` (202 plus a status URL).
  * Quality and explorers: `GET /intake/reconciliation`, `GET /incidents`, `GET /cases` (filters, cursor paging), `GET /work-items/{id}/history`.
* **UI:**
  * **Data intake**: KPI tiles, upload form, recent batches, an outcome-mix chart and profiles.
  * **Batch preview and commit**: a predicted-outcome bar, rejection reasons, a row table with filters, and auto-refresh while the worker commits.
  * **Data quality**: completeness meters, coverage, a held-conflict queue and a reconciliation table.
  * **Incident and Case explorers**: KPIs, an open/closed bar, filters and paging.
  * **Work-item history**: an observation timeline marking the current projection versus held and historical observations, lifecycle events, and the accepted projection.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P02-F01 mixed valid, malformed and duplicate rows reconcile | `test_f01_*`: 8 rows give 2 accepted, 1 replayed and 5 rejected, with 5 distinct reasons; the sum equals the rows; the reconciliation view reports balanced | **PASS** |
| P02-I01 two identical commits run concurrently | `test_i01_*`: two concurrent requests with the same key give one 202 and one replayed 202 sharing a job; one record and one observation; a different key gives 409 | **PASS** |
| P02-I02 older version then equal-version contradiction | `test_i02_*`: older version becomes `historical`, the equal contradiction becomes `conflict_held`, and the projection keeps `in_progress`; a re-send of the conflict is not duplicated | **PASS** |
| P02-S01 wrong-org ID and malformed spreadsheet | `test_s01_*`: foreign-org and formula rows are rejected; the other org's records are byte-identical; a broken XLSX gives 422; an XLSX formula is not evaluated; cross-org access gives 404 | **PASS** |
| P02-U01 steward mapping, preview and commit plus both explorer journeys | `ui-journey.txt`: 11/11 PASS. The browser **uploads** the fixture-format CSV, shows its 3 row errors with readable reasons, **commits**, and auto-refreshes to "Balanced". It also covers the quality view, conflict drill-down, incident search, case filters, the lead's scoped view, the lead denied intake, and the other org isolated | **PASS** |
| Job fence (ADR-05) | `test_job_fence_blocks_stale_owner` | **PASS** |
| P02 authorization carry-forward | `test_p02_authz_scope.py`: offering-scoped steward refused intake (403); leadership + offering lead see only `identity` records and get 404 on another offering's history; offering-scoped quality reader gets scoped aggregates and no organization-wide batches, orphans or coverage; a grant revoked after queueing stops the commit worker (audited, not retried, batch back to `staged`) while an authorized commit still succeeds | **PASS** |
| P02 corrections | `test_p02_corrections.py`: P02-FIND-001 (4), P02-FIND-002 (2), P02-FIND-003 history (1); see the focused corrective update | **PASS** |
| Regression | P00 (2) and accepted P01 (14, including P01-FIND-001/002) suites pass unchanged | **PASS** |

Totals: backend **34/34 tests OK** (P00 2, P01 14, P02 7 + 4 + 7 corrections), web typecheck and production build OK, UI journey **11/11 PASS** at 1440 px and 390 px with no page overflow.

## Outstanding limitations

* **P02-L5** (accepted limitation): upload parsing is synchronous inside the request; only the commit is a durable job. Parsing is now bounded while reading (P02-FIND-001: 5 MB upload, 50 MB expanded, 20,000 rows, 64 columns). Its performance suitability is reviewed during P11.
* XLSX formula cells without cached values import as blank. This is recorded as **P15-GAP-0004**, accepted as a non-blocking formula-cell feedback enhancement.
* **P00-L1** Docker Compose NOT_RUN; **P00-L2** screen-reader validation NOT_RUN; **P01-L3** enterprise identity provider not qualified; **P01-L4** production CSRF qualification outstanding. These are accepted limitations, carried forward OPEN in `GAP_REGISTER.csv` and not represented as passed.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P02 · tested 2026-12-22 (focused corrections; reconciled 2026-12-22; first tested 2026-12-16) |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p02-operational-data` |
| Predecessor commit | `0d4aaa89a5bfa871e1ec57fe1be855a05a1b6fad` (accepted P01 main commit; PASS WITH ACCEPTED LIMITATIONS; closure merge `f743511`) |
| Current tested commit | `98987762ed5cedbebc002ffee08c657ca4d0bc92` |
| Business requirements covered | BR-001, BR-002 |
| Parent validations | VA-01 |
| Result ledger | [`docs/p02/P02_ACCEPTANCE_LEDGER.csv`](P02_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | An additional manual conflict-resolution workflow (Product Lead decision); live source connectors (P09). |
| Open decisions | None. |
| UI and adapter paths | UI in phase (captured). Adapter: file upload intake only; connector paths belong to P09. |

**Changed paths.** 33 source and documentation paths changed between the accepted P01 baseline `f743511` and `9898776` (evidence excluded). The focused corrections changed 4: `backend/app/jobs.py`, `backend/app/modules/intake.py`, `backend/tests/test_p02_corrections.py` (new) and `web/app/(app)/work-items/[id]/page.tsx`. By folder:

* `backend/app`: 5 (`core.py`, `jobs.py`, `seed_demo.py`, `synthetic_data.py`, `worker.py`)
* `backend/app/modules`: 2
* `backend/fixtures`: 3
* `backend/migrations/versions`: 1
* `backend/requirements.lock.txt`: 1
* `backend/requirements.txt`: 1
* `backend/tests`: 3 (`test_p02_intake.py`, `test_p02_authz_scope.py`, `test_p02_corrections.py`)
* `docs/gap-analysis`: 1
* `docs/p02`: 2
* `scripts/ui/fixtures`: 1
* `scripts/ui/specs`: 1
* `web/app/(app)`: 8
* `web/app/_components`: 2
* `web/app/_lib`: 1
* `web/next.config.mjs`: 1

## Actual validation results

These were run against the tested commit `98987762ed5cedbebc002ffee08c657ca4d0bc92` on a fresh database with synthetic data (`docs/evidence/p02/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 34 tests in 2.933 s | `docs/evidence/p02/backend-tests.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p02/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p02/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0003_p02"}` | `docs/evidence/p02/stack-start.txt` |
| Browser journey | **PASS**: 11 of 11 steps | `docs/evidence/p02/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p02-intake` | steward@demo /intake | PASS |
| `p02-u01-upload-preview` | steward@demo /intake | PASS |
| `p02-u01-commit` | steward@demo /intake | PASS |
| `p02-quality` | steward@demo /quality | PASS |
| `p02-conflict-record` | steward@demo /quality | PASS |
| `p02-incidents-all` | manager@demo /incidents | PASS |
| `p02-incidents` | manager@demo /incidents?q=UI-10 | PASS |
| `p02-cases-filter` | manager@demo /cases?offering=erp&state=closed | PASS |
| `p02-lead-scoped` | lead.identity@demo /incidents | PASS |
| `p02-lead-no-intake` | lead.identity@demo /intake | PASS |
| `p02-other-org` | steward@other /incidents | PASS |

**Screenshots** (`docs/evidence/p02/screenshots/`, 22 files): `p02-cases-filter-desktop.png`, `p02-cases-filter-narrow.png`, `p02-conflict-record-desktop.png`, `p02-conflict-record-narrow.png`, `p02-incidents-all-desktop.png`, `p02-incidents-all-narrow.png`, `p02-incidents-desktop.png`, `p02-incidents-narrow.png`, `p02-intake-desktop.png`, `p02-intake-narrow.png`, `p02-lead-no-intake-desktop.png`, `p02-lead-no-intake-narrow.png`, `p02-lead-scoped-desktop.png`, `p02-lead-scoped-narrow.png`, `p02-other-org-desktop.png`, `p02-other-org-narrow.png`, `p02-quality-desktop.png`, `p02-quality-narrow.png`, `p02-u01-commit-desktop.png`, `p02-u01-commit-narrow.png`, `p02-u01-upload-preview-desktop.png`, `p02-u01-upload-preview-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p02/repomix-p02-9898776.xml` |
| SHA-256 | `22ee9613fa29e6888ada4dfa7f857f994242549302aebe41d59d25a4d5e909b3` (`repomix-p02-9898776.xml.sha256`) |
| Source | Tested commit `98987762ed5cedbebc002ffee08c657ca4d0bc92` |
| Files packed | 124 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review the focused corrections and record formal P02 closure at tested commit `98987762ed5cedbebc002ffee08c657ca4d0bc92`.
* **Outstanding limitations:** recorded as directed (P02-L5 added); no further review cycle requested.
* **Merge:** the P02 PR targets `main` (accepted P01). It stays unmerged until P02 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. P02-FIND-001, P02-FIND-002 and P02-FIND-003 are corrected with passing targeted validation; all required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* P15-GAP-0001..0003 retained for final-stage review; P01-FIND-001/002 CLOSED; P00-L1, P00-L2, P01-L3, P01-L4 OPEN (accepted limitations).
* **P02-FIND-001** (bounded parsing), **P02-FIND-002** (worker fencing), **P02-FIND-003** (history visibility): CURRENT_PHASE_ACCEPTANCE_DEFECT, corrected and CLOSED with validation evidence at `9898776`, pending formal P02 closure.
* **P02-L5** synchronous upload parsing: ACCEPTED_LIMITATION, OPEN, reviewed during P11.
* **P15-GAP-0004** · NONBLOCKING_UX_PRODUCT_GAP · accepted non-blocking enhancement · DEFERRED_TO_FINAL_STAGE_REVIEW · OPEN: The steward is told when an optional field was blank because the source cell held an uncached formula.

## CONTINUITY

After formal P02 closure: merge, establish the accepted baseline and Repomix, then reconcile P03. Next is P03 · Portfolio intelligence centre (prepared branch `p03-portfolio-intelligence`). It will be reconciled against the formally accepted P02, with capability-scoped authorization preserved in its aggregates, workers and exports. P10 remains unauthorized; external write-back stays disabled.
