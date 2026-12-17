# P09 · Enterprise Integration Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P09 · Enterprise Integration Centre |
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P08 acceptance** (stacked branch). |
| Branch / base | `p09-integration-hub` → base `p08-executive-reviews` |
| **Tested commit** | `bff4c8e39d6803849f09d5dd072c248777ac709f` |
| Repomix | `docs/evidence/p09/repomix-p09-bff4c8e.xml` · SHA-256 `d197d765cc640d26a3036399b716dcb997d09b162f1b9b49f38021ee830d6482` (240 files, security check clean) |
| Migration head | `0010_p09` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p09-integration-hub` · `bff4c8e39d6803849f09d5dd072c248777ac709f` (`docs/evidence/p09/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P09_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Product Lead decision applied

**Deterministic synthetic adapter evidence only.** Live ServiceNow access needs separate approval and is off by default.

**External write-back is not built** (P10 is not authorized). The platform stays read-only toward authoritative source transactions.

## Implementation summary

* **Adapters can only read.** Each adapter has one operation: a bounded, keyset-paginated GET of an approved table (`incident`, `sn_customerservice_case`).
  * The `scripted` adapter is a deterministic, ServiceNow-shaped table (display values, `sys_id`, `sys_updated_on`) built from the same synthetic history as the uploads.
  * Scripted scenarios simulate late data, throttling (HTTP 429), an expired credential and a worker crash in the middle of a page.
  * The `servicenow_http` adapter only builds GET requests. It refuses to run unless all of these hold:
    * `P15_LIVE_INTEGRATIONS_APPROVED=1`;
    * the endpoint reference is in the deployment allowlist (`INTEGRATION_ENDPOINTS`, HTTPS only);
    * the credential reference resolves.
* **Connection profiles store references, never secrets.**
  * `credential_ref` must look like `env:NAME`; a plaintext value is rejected (422). The secret never appears in the API, UI, audit or exports.
  * The field projection is capped to an allow-list, and the identity fields are required.
  * Configuration is versioned; a stale edit gets 409. Configuring a write method or write-back is rejected.
* **One stable namespace.** A connection binds to an existing source namespace (`synthetic`), so connector records land on the **same identities** as uploads.
* **Canonical ingest shared with P02.** Records go through `map_row` and then `ingest_record`, with the same dispositions as uploads: accepted, replayed, historical, conflict held for steward review, or rejected.
  * Organization and instance mismatches are rejected and recorded as discrepancies.
* **Checkpointing.**
  * The cursor is `(sys_updated_on, sys_id)` with a configurable overlap.
  * Each page's ingest, its `sync_page` record and the `source_watermark` advance commit in **one transaction** under the durable-job fence. A crashed or stale worker therefore cannot advance the checkpoint.
  * Only one sync can be active per connection (409 otherwise).
* **Resilience.**
  * Throttling uses bounded exponential back-off within `max_retries`, then fails as `RATE_LIMITED`.
  * An expired credential **blocks** the sync immediately (`AUTH_EXPIRED`) with no retry.
  * A disabled connection blocks with no source call.
  * Health is one of healthy, syncing, stale (source lag beyond the policy freshness threshold), blocked, failed, disabled or never synced.
* **API:**
  * `GET/POST /integrations/connections`
  * `PUT /integrations/connections/{id}/configuration`
  * `POST /integrations/connections/{id}/test` (bounded metadata only)
  * `POST /integrations/connections/{id}/sync`
  * `GET /integrations/sync-jobs/{id}`
  * `GET /integrations/connections/{id}/reconciliation`
  * `GET /integrations/connections/{id}/health`
* **UI:**
  * **Integration centre** shows a read-only notice, KPIs, connections with status and disposition bars, and the create form for stewards.
  * **Connection detail** shows:
    * error guidance;
    * watermark, lag, last success and canonical records;
    * sync history with a balanced or mismatch check;
    * discrepancies by reason;
    * the credential reference and whether it resolves;
    * Sync now and Test connection;
    * a versioned configuration form.
  * **Sync run** shows the counts, the disposition bar, the checkpointed pages with their attempt numbers, and the discrepancies. It auto-refreshes while a sync is running.
  * Managers and auditors have read-only access. Offering leads get 403.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P09-I01 equivalent upload and connector histories | `test_i01_*`: a full connector read of the incident history accepts 0 rows: every equivalent record replays onto its existing upload identity. The canonical record count and the P03 portfolio summary are unchanged. The foreign-organization row is rejected and recorded. A second sync reads only the tail after the watermark. | **PASS** |
| P09-I02 interrupt mid-page and replay | `test_i02_*`: a worker crash half-way through page 2 leaves exactly page 1 checkpointed and the watermark at page 1's last cursor. No rows from the half-finished page are counted. Attempt 2 resumes and succeeds with contiguous pages that reconcile. A stale fence cannot commit. | **PASS** |
| P09-S01 mismatched org, secret, endpoint, write method | `test_s01_*`: other org gets 404, the lead gets 403 and the manager cannot sync. The following are each rejected (422): <ul><li>a plaintext secret;</li><li>a disallowed field;</li><li>a POST method or write-back;</li><li>an unapproved table;</li><li>an unknown namespace.</li></ul>A stale configuration edit gets 409. A live adapter is blocked as `LIVE_NOT_APPROVED`, and then as `ENDPOINT_NOT_ALLOWED`. Against an allow-listed loopback source, **every request is GET** and the secret appears in no API response or audit record. | **PASS** |
| P09-F01 late data, throttling, expired auth | `test_f01_*`: <ul><li>throttling recovers after 2 retries;</li><li>a low retry budget ends as `RATE_LIMITED`;</li><li>an expired credential is blocked with no retry;</li><li>15 late updates are accepted and the watermark moves past them;</li><li>a concurrent sync gets 409;</li><li>a disabled connection is blocked.</li></ul> | **PASS** |
| P09-U01 connection, job progress, reconciliation | Browser steps:<ol><li>`p09-centre`</li><li>`p09-blocked-auth` (guidance, credential reference only)</li><li>`p09-sync-run` (Sync now, then the run page)</li><li>`p09-manager-readonly`</li><li>`p09-lead-denied`</li><li>`p09-other-org`</li></ol>No secret appears in any screenshot. | **PASS** |
| Regression | P00–P08 suites passing | **PASS** |

**Totals:**
* backend **52/52** tests OK;
* web typecheck and production build OK;
* UI journey **6/6 PASS** at 1440 px and 390 px.

## Outstanding limitations

* The evidence uses the deterministic synthetic adapter only. The live ServiceNow table and field discovery is pending separate approval, as directed.
* The `hourly` and `daily` schedules are stored as configuration. Syncs run on request through the durable job runner; there is no scheduler daemon in this local environment.
* External write-back does not exist (P10 not authorized).


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P09 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p09-integration-hub` |
| Predecessor commit | `c110dc37cf6efc647f2c3c1bef9493b9774900be` (P08 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `bff4c8e39d6803849f09d5dd072c248777ac709f` |
| Business requirements covered | BR-019, BR-020 |
| Parent validations | VA-11, VA-12 |
| Result ledger | [`docs/p09/P09_ACCEPTANCE_LEDGER.csv`](P09_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Live ServiceNow access (separate approval); any external write-back (P10 not authorized). |
| Open decisions | Approval of live ServiceNow access and the actual table and field discovery. |
| UI and adapter paths | UI in phase (captured). Adapter: deterministic synthetic ServiceNow-style adapter (captured); HTTP adapter exercised against a loopback test source only. |

**Changed paths.** 14 source and documentation paths changed between the predecessor tested commit `c110dc3` and `bff4c8e` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 1
* `docs/gap-analysis`: 1
* `docs/p08`: 1
* `scripts/ui/specs`: 1
* `web/app/(app)`: 3
* `web/app/_components`: 1
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `bff4c8e39d6803849f09d5dd072c248777ac709f` on a fresh database with synthetic data (`docs/evidence/p09/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 52 tests in 38.443 s | `docs/evidence/p09/backend-tests.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p09/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p09/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0010_p09"}` | `docs/evidence/p09/stack-start.txt` |
| Browser journey | **PASS**: 6 of 6 steps | `docs/evidence/p09/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p09-centre` | steward@demo /integrations | PASS |
| `p09-blocked-auth` | steward@demo /integrations | PASS |
| `p09-sync-run` | steward@demo /integrations | PASS |
| `p09-manager-readonly` | manager@demo /integrations | PASS |
| `p09-lead-denied` | lead.identity@demo /integrations | PASS |
| `p09-other-org` | steward@other /integrations | PASS |

**Screenshots** (`docs/evidence/p09/screenshots/`, 12 files): `p09-blocked-auth-desktop.png`, `p09-blocked-auth-narrow.png`, `p09-centre-desktop.png`, `p09-centre-narrow.png`, `p09-lead-denied-desktop.png`, `p09-lead-denied-narrow.png`, `p09-manager-readonly-desktop.png`, `p09-manager-readonly-narrow.png`, `p09-other-org-desktop.png`, `p09-other-org-narrow.png`, `p09-sync-run-desktop.png`, `p09-sync-run-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p09/repomix-p09-bff4c8e.xml` |
| SHA-256 | `d197d765cc640d26a3036399b716dcb997d09b162f1b9b49f38021ee830d6482` (`repomix-p09-bff4c8e.xml.sha256`) |
| Source | Tested commit `bff4c8e39d6803849f09d5dd072c248777ac709f` |
| Files packed | 240 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P09 at tested commit `bff4c8e39d6803849f09d5dd072c248777ac709f` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p09-integration-hub` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

NO_NEW_NONBLOCKING_GAPS. No functional, security or data-integrity defects are open for this phase.

## CONTINUITY

P10 is not authorized; next is P11 qualification (stacked branch `p11-qualification`).
