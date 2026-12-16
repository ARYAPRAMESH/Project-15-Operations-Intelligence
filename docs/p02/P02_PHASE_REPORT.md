# P02 · Operational data management · Phase report

| Field | Value |
|---|---|
| Phase post | [Discussion #3](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/3) |
| Status | Implemented and validated. **Submitted for review; depends on P00 and P01 acceptance** (stacked branch). |
| Branch / base | `p02-operational-data` → base `p01-identity-service-management` |
| **Tested commit** | `b7f17a0b834c65213784c9fbb97b035054f5bd41` (see `docs/evidence/p02/TESTED_COMMIT`) |
| Repomix | `docs/evidence/p02/repomix-p02-b7f17a0.xml` · SHA-256 `767a669f44e321cc8d68ffb3d941966ca6f0c390a120d50a659c5c427fd50499` (102 files, security check clean) |
| Migration head | `0003_p02` |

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

## Limitations and disposition requests

* Upload parsing is synchronous inside the request, bounded by 5 MB and 20k rows. Only the commit is a durable job, which is sufficient for the synthetic scale. Larger extracts would move staging to a job in P11 if the observed baselines require it.
* XLSX formula cells without cached values import as blank. This is recorded as **P15-GAP-0004** (non-blocking, deferred to final-stage review).
* Docker Compose is still NOT_RUN on this host (P00 L1).

**GAP-ANALYSIS RECORDS:** P15-GAP-0004 added.
**CONTINUITY:** next is P03 (stacked branch `p03-portfolio-intelligence`).
