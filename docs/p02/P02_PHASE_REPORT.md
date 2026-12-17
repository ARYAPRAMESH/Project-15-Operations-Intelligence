# P02 · Operational data management · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P02 · Operational data management |
| Phase post | [Discussion #3](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/3) |
| Status | Implemented and validated. **Submitted for review; depends on P00 and P01 acceptance** (stacked branch). |
| Branch / base | `p02-operational-data` → base `p01-identity-service-management` |
| **Tested commit** | `b7f17a0b834c65213784c9fbb97b035054f5bd41` (see `docs/evidence/p02/TESTED_COMMIT`) |
| Repomix | `docs/evidence/p02/repomix-p02-b7f17a0.xml` · SHA-256 `767a669f44e321cc8d68ffb3d941966ca6f0c390a120d50a659c5c427fd50499` (102 files, security check clean) |
| Migration head | `0003_p02` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p02-operational-data` · `b7f17a0b834c65213784c9fbb97b035054f5bd41` (`docs/evidence/p02/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P02_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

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
| Regression | P00 and P01 suites pass unchanged | **PASS** |

Totals: backend **16/16 tests OK**, web typecheck and production build OK, UI journey **11/11 PASS** at 1440 px and 390 px with no page overflow.

## Outstanding limitations

* Upload parsing is synchronous inside the request, bounded by 5 MB and 20k rows. Only the commit is a durable job, which is sufficient for the synthetic scale. Larger extracts would move staging to a job in P11 if the observed baselines require it.
* XLSX formula cells without cached values import as blank. This is recorded as **P15-GAP-0004** (non-blocking, deferred to final-stage review).
* Docker Compose is still NOT_RUN on this host (P00 L1).


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P02 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p02-operational-data` |
| Predecessor commit | `ed1a3352562cb19fce722cbc078ce48e7b5d0166` (P01 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `b7f17a0b834c65213784c9fbb97b035054f5bd41` |
| Business requirements covered | BR-001, BR-002 |
| Parent validations | VA-01 |
| Result ledger | [`docs/p02/P02_ACCEPTANCE_LEDGER.csv`](P02_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | An additional manual conflict-resolution workflow (Product Lead decision); live source connectors (P09). |
| Open decisions | None. |
| UI and adapter paths | UI in phase (captured). Adapter: file upload intake only; connector paths belong to P09. |

**Changed paths.** 28 source and documentation paths changed between the predecessor tested commit `ed1a335` and `b7f17a0` (evidence excluded):

* `backend/app`: 5
* `backend/app/modules`: 2
* `backend/fixtures`: 3
* `backend/migrations/versions`: 1
* `backend/requirements.lock.txt`: 1
* `backend/requirements.txt`: 1
* `backend/tests`: 1
* `docs/p01`: 1
* `scripts/ui/fixtures`: 1
* `scripts/ui/specs`: 1
* `web/app/(app)`: 7
* `web/app/_components`: 2
* `web/app/_lib`: 1
* `web/next.config.mjs`: 1

## Actual validation results

These were run against the tested commit `b7f17a0b834c65213784c9fbb97b035054f5bd41` on a fresh database with synthetic data (`docs/evidence/p02/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 16 tests in 1.332 s | `docs/evidence/p02/backend-tests.txt` |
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
| File | `docs/evidence/p02/repomix-p02-b7f17a0.xml` |
| SHA-256 | `767a669f44e321cc8d68ffb3d941966ca6f0c390a120d50a659c5c427fd50499` (`repomix-p02-b7f17a0.xml.sha256`) |
| Source | Tested commit `b7f17a0b834c65213784c9fbb97b035054f5bd41` |
| Files packed | 102 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P02 at tested commit `b7f17a0b834c65213784c9fbb97b035054f5bd41` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p02-operational-data` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* **P15-GAP-0004** · NONBLOCKING_UX_PRODUCT_GAP · DEFERRED_TO_FINAL_STAGE_REVIEW · OPEN: The steward is told when an optional field was blank because the source cell held an uncached formula.

## CONTINUITY

next is P03 (stacked branch `p03-portfolio-intelligence`).
