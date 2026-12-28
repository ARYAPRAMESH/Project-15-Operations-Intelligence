# P09 · Enterprise Integration Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P09 · Enterprise Integration Centre |
| Phase post | [Discussion #10](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/10) |
| Authorization | P09 **AUTHORIZED** in the [P08 acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/9), following P08 baseline closure (completed: [`P08_BASELINE_CLOSURE.md`](../p08/P08_BASELINE_CLOSURE.md)) |
| Status | Reconciled against the accepted P08 baseline, implemented and validated offline. Submitted, then reviewed: FUNCTIONAL DELIVERY SUBSTANTIALLY MET, BOUNDED VERIFICATION REQUIRED ([review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/10#discussioncomment-20769302)). **Resubmitted with the bounded verification:** [`P09_REVIEW_RESPONSE.md`](P09_REVIEW_RESPONSE.md) and [`P09_PRODUCT_EXPERIENCE_ASSESSMENT.md`](P09_PRODUCT_EXPERIENCE_ASSESSMENT.md). |
| **Final tested commit** | `3b011453b49bba2edc7f4b1e3ab16cdc452b2679` (FIND-001..004 corrections). Repomix `docs/evidence/p09/repomix-p09-3b01145.xml`, SHA-256 `0bbb02803d6bc4ba17228c289ad1e377e8784b9a9856fd2bf061f141846d2964` (305 files). Cumulative 115/115. The rows below describe the original submission at `e9115d4`; its Repomix is retained. |
| Branch / base | `p09-integration-hub` → base `main` (accepted P08 baseline `c02288d`) |
| **Tested commit** | `e9115d440401c19de85e7a3c5fa58fbd77961b16` (see `docs/evidence/p09/TESTED_COMMIT`): a merge of the accepted baseline into P09 together with the integration control carry-forward and the P08 closure containment. It supersedes the prepared commit `bff4c8e`. |
| Repomix | `docs/evidence/p09/repomix-p09-e9115d4.xml` · SHA-256 `41831512ab13ed66f43e56746b477b6e718883dddb0128ca636cf2d8bcb4e265` (302 files, security check clean) |
| Migration head | `0010_p09` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p09-integration-hub` · `e9115d440401c19de85e7a3c5fa58fbd77961b16` (`docs/evidence/p09/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P09_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P09 branch was based on the pre-acceptance P08 documents commit `e4a487b`. P08 then changed during reconciliation (organization-level scenarios, review-scope authorization, as-of scorecard and demand, aggregate disclosure), so the accepted baseline **differs** from the base P09 was built on.
  * The submitted P08 Repomix was first verified: regenerated from `2a4bdda` with the identical SHA-256 `a0bd84d2…acd6`.
  * PR #9 was merged as `8a65538`, and the closure record was merged as `c02288d` ([`P08_BASELINE_CLOSURE.md`](../p08/P08_BASELINE_CLOSURE.md)).
* **Merge.** The accepted baseline `c02288d` was merged into P09.
  * One textual conflict, in the navigation: P02 reconciliation made *Data intake* organization-level. Main's entry was kept and the P09 entry added beside it.
  * After the merge, `docs/p00`–`docs/p08`, the gap register and the tracker are identical to the accepted baseline.
  * **The unchanged merge ran 94 of 95 tests.** `test_f01_*` expected a late-data connection to be `healthy`. Its newest synthetic update is 16 Dec 2026, so on the test date (26 Dec) the source lag exceeds the 48-hour freshness threshold and health correctly reports `stale`. The assertion now follows the source lag against the threshold. This is the behaviour you asked for: a stale source is never shown as fresh.
* **Accepted controls carried forward:**
  * capability-and-scope authorization (P01-FIND-001/002 through P08-AUTHZ);
  * bounded parsing and fenced worker denial (P02-FIND-001/002);
  * historical attribution and idempotent replay (P02-FIND-003, P03-FIND-001; P09 reuses the P02 canonical ingest);
  * the read-only agentic layer (P04); decision accountability and intervention lifecycle (P05);
  * governed outcome measurement (P06); workforce privacy and aggregate disclosure (P07, P08);
  * no external write-back.
* **Accepted limitations carried forward, not passed:** P00-L1 through P08-L19 (P07-L16 production blocker), P15-GAP-0007, P15-GAP-0009 (production blocker) and P15-GAP-0010/0011.

## P08 closure carry-in: P15-GAP-0008 residual path contained

At P08 closure the remediation was verified on coverage filters, overlapping windows, API/UI/CSV and mixed grants. One residual path was found in leadership scenario comparisons (`docs/evidence/p08/accepted-baseline/closure-probes.txt`, section G):
* scenario results carried `required_hours` per offering, which gives the required staffing per shift; and
* each removed specialist appeared as one redacted "a specialist" entry.

Together with the gap delta, removing one specialist told an aggregate viewer that exactly one person had been available on that shift.

**Contained here**, for viewers without organization-level `workforce.read`:
* scenario results omit `required_hours`;
* removals are shown as the affected windows ("Specialist availability reduced"), with no entry per person.

Organization-wide detail holders see the scenario unchanged. The accepted P08 test `test_u01_*` asserted the old redacted-entry form, so that one assertion was updated to the contained form, and the P08 browser journey was rerun on this code: **11/11 PASS** (`docs/evidence/p09/p08-affected-rerun/`).

**Escalated, not changed:** offering-level rostered hours (an approved P07 aggregate measure) imply an *average* staffing level per shift for each offering. Whether aggregate viewers should see them where staffing is small is a disclosure-policy decision for the owner.

## Integration control carry-forward

`backend/app/modules/integrations.py` was reviewed endpoint by endpoint against the accepted controls and your P09 principles:

| P09 area | Before (prepared P09 on the accepted baseline) | Now |
|---|---|---|
| Read: connections, sync jobs, reconciliation, health | `integrations.read` held **anywhere**. An operations manager scoped to one offering read every connection's results, which span all offerings (counts, discrepancy source ids, canonical totals) | **Organization-level** `integrations.read` or `integrations.manage`, as data intake has needed since P02 (403 otherwise) |
| Manage: create, configure, test, sync | `integrations.manage` held anywhere | Organization-level `integrations.manage` (403 otherwise; nothing written) |
| Sync job outcome (P02-FIND-002) | Page commits were fenced, but the job's start, retry count and final state were written **without** the fence. A worker that had lost its lease could mark the run blocked, failed or succeeded over the current worker | Every change to the sync job is made under the job fence; a stale worker raises `StaleFence` and changes nothing |
| Credential references | `env:NAME` could name **any** environment variable of the deployment. With live access approved, the adapter sent, for example, the database password as the bearer token, and the connection list revealed whether arbitrary variables existed | Only names in the deployment credential allow-list (`INTEGRATION_CREDENTIAL_REFS`) resolve; anything else is `CREDENTIAL_NOT_ALLOWED` with no source call, and `configured` is reported only for allow-listed names |
| Redirects | The HTTP adapter followed redirects, so an allow-listed source answering 302 caused the credential to be sent to another host | Redirects are refused (`REDIRECT_REFUSED`); the credential goes only to the allow-listed endpoint |
| Schedules | `hourly`/`daily` were shown as plain labels, although nothing runs them in this environment | Shown as "hourly (stored; not run automatically here)", and the form says so |

**Confirmed by execution.** The new `tests/test_p09_authz_scope.py` (5 tests) was run on the merged code, and **all 5 failed**. A direct reproduction showed the database password sent as the bearer token to the allow-listed loopback source and, after its redirect, to a second host (`docs/evidence/p09/authz-carry-forward/before-uncorrected-merge.txt`; tokens truncated). All 5 pass on `e9115d4`, and the prepared P09 tests pass, with the credential allow-list set in `test_s01_*` and the date-independent freshness assertion in `test_f01_*`.

**No change** to the schema, the canonical ingest, the checkpoint transaction or the reconciliation rules.

## Data-model alignment (P09-DEV-004, for your disposition)

Compared with the approved P09 entities (Set 02 v2.0.0 `phase-feeders/P09_IMPLEMENTATION_FEEDER.md`, *Domain entities*):

| Approved entity | Prepared implementation |
|---|---|
| `connection_profile(org_id, namespace, provider, endpoint_ref, credential_ref, profile_version, policy, enabled)` | `integration_connection`: the namespace through a composite foreign key to the existing `source_connection` (one stable namespace for uploads and API records); `version` as the profile version; the policy as typed columns (fields, page size, overlap, retries); a database check that `credential_ref` is a reference |
| `sync_schedule` | A `schedule` column on the connection (`manual`, `hourly`, `daily`); **no scheduler runs it** in this environment (P09-L21) |
| `sync_job` and `sync_page` checkpoint | As approved; one active job per connection (partial unique index); pages record cursors, counts and attempt |
| `source_watermark(connection_id, time, stable_tiebreaker)` | As approved (`updated_at`, `tiebreaker`), plus `version` and the advancing job |
| `reconciliation_result(batch, counts, disputes, freshness)` | **Derived on read** from the sync job's counts, `integration_discrepancy` rows and the health calculation; not stored |

`source_watermark`, `sync_page` and `integration_discrepancy` reference their parent by id with an `org_id` column, rather than a composite `(org_id, …)` key. They are written only by the fenced sync, using the connection's organization.

I did not add speculative schema. The options are:
* (a) accept the column-based schedule and policy and the derived-on-read reconciliation as the bounded implementation for P09; or
* (b) direct a specific schema change.

## Customer perspective: data administration (first assessment)

Following your guidance of 24 Dec, this assesses the onboarding and data-administration journey that P09 belongs to. It was exercised in the synthetic environment through the UI where one exists; nothing was added. Classes: AVAILABLE, PARTIAL, DEVELOPER_DEPENDENT, NOT_AVAILABLE, NOT_RUN.

| Customer activity (role) | Observation | Class | Gap |
|---|---|---|---|
| Create a new organization (Customer Administrator) | No API or screen; organizations exist only through the seed script | DEVELOPER_DEPENDENT | P15-GAP-0012 |
| Configure teams, offerings, ownership and resolver relations (Customer Administrator, Service Delivery Manager) | Administration and Service portfolio screens create teams and offerings and set ownership | AVAILABLE | — |
| Configure users and responsibilities (Customer Administrator) | Administration screen adds members and scoped role grants; sign-in uses the synthetic identity adapter, and enterprise SSO is not connected | PARTIAL | Existing identity scope (P01) |
| Supply historical incidents and cases (Data steward) | Data intake uploads CSV/XLSX through a versioned profile with staging, preview and commit | AVAILABLE | — |
| Map and validate incoming fields (Data steward) | Rows are validated and exceptions shown per reason. **Creating or changing a mapping profile is API-only**; the connector projection is a fixed approved field list | PARTIAL | P15-GAP-0014 |
| Configure and monitor recurring refreshes (Data steward) | Connections, Sync now, health, lag, reconciliation and errors with guidance are in the UI. Schedules are stored but not executed. A live connection needs deployment settings (approval flag, endpoint and credential allow-lists) | PARTIAL / DEVELOPER_DEPENDENT | P15-GAP-0013 |
| Configure SLA policies (Operations Manager) | Measurement policy screen publishes a new policy version | AVAILABLE | — |
| Supply workforce, skills, roster and coverage (Workforce Manager) | Only the fixture loader run by the seed; no upload, mapping or connector | DEVELOPER_DEPENDENT | P15-GAP-0015 |
| Identify incomplete, outdated or invalid evidence (Data steward, Operations Manager) | Data quality screen, portfolio freshness banner, intake exceptions, integration health (stale, blocked, failed) and discrepancies | AVAILABLE | — |
| End-to-end journey from onboarding to leadership review | Not exercised as one customer journey | NOT_RUN | Final-stage assessment |

**Business-policy questions recorded for the owner** (tracker, *Decisions and risks*):
* who in a customer organization approves a live connection and maintains the credential allow-list;
* the expected refresh cadence and the tolerated source lag per offering.

## Product Lead decision applied

**Deterministic synthetic adapter evidence only.** Live ServiceNow access needs separate approval and is off by default.

**External write-back is not built** (P10 is not authorized). The platform stays read-only toward authoritative source transactions.

## Implementation summary

* **Adapters can only read.** Each adapter has one operation: a bounded, keyset-paginated GET of an approved table (`incident`, `sn_customerservice_case`).
  * The `scripted` adapter is a deterministic, ServiceNow-shaped table (display values, `sys_id`, `sys_updated_on`) built from the same synthetic history as the uploads.
  * Scripted scenarios simulate late data, throttling (HTTP 429), an expired credential and a worker crash in the middle of a page.
  * The `servicenow_http` adapter only builds GET requests and **never follows redirects**. It refuses to run unless all of these hold:
    * `P15_LIVE_INTEGRATIONS_APPROVED=1`;
    * the endpoint reference is in the deployment allowlist (`INTEGRATION_ENDPOINTS`, HTTPS only);
    * the credential reference is in the deployment credential allow-list (`INTEGRATION_CREDENTIAL_REFS`) and resolves.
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
  * Organization-level managers and auditors have read-only access. Offering-scoped grants and offering leads get 403.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P09-I01 equivalent upload and connector histories | `test_i01_*`: a full connector read of the incident history accepts 0 rows: every equivalent record replays onto its existing upload identity. The canonical record count and the P03 portfolio summary are unchanged. The foreign-organization row is rejected and recorded. A second sync reads only the tail after the watermark. | **PASS** |
| P09-I02 interrupt mid-page and replay | `test_i02_*`: a worker crash half-way through page 2 leaves exactly page 1 checkpointed and the watermark at page 1's last cursor. No rows from the half-finished page are counted. Attempt 2 resumes and succeeds with contiguous pages that reconcile. A stale fence cannot commit. | **PASS** |
| P09-S01 mismatched org, secret, endpoint, write method | `test_s01_*`: other org gets 404, the lead gets 403 and the manager cannot sync. The following are each rejected (422): <ul><li>a plaintext secret;</li><li>a disallowed field;</li><li>a POST method or write-back;</li><li>an unapproved table;</li><li>an unknown namespace.</li></ul>A stale configuration edit gets 409. A live adapter is blocked as `LIVE_NOT_APPROVED`, and then as `ENDPOINT_NOT_ALLOWED`. Against an allow-listed loopback source, **every request is GET** and the secret appears in no API response or audit record. | **PASS** |
| P09-F01 late data, throttling, expired auth | `test_f01_*`: <ul><li>throttling recovers after 2 retries;</li><li>a low retry budget ends as `RATE_LIMITED`;</li><li>an expired credential is blocked with no retry;</li><li>15 late updates are accepted and the watermark moves past them;</li><li>a concurrent sync gets 409;</li><li>a disabled connection is blocked.</li></ul> | **PASS** |
| P09-U01 connection, job progress, reconciliation | Browser steps:<ol><li>`p09-centre`</li><li>`p09-blocked-auth` (guidance, credential reference only)</li><li>`p09-sync-run` (Sync now, then the run page)</li><li>`p09-manager-readonly`</li><li>`p09-lead-denied`</li><li>`p09-other-org`</li></ol>No secret appears in any screenshot. | **PASS** |
| P09-AUTHZ carry-forward | `tests/test_p09_authz_scope.py`, 5 tests: integrations need organization-level grants; a stale worker cannot change the sync job; credential references must be allow-listed; redirects are not followed; scenario views withhold required hours and removal counts. 5/5 failed before the carry-forward | **PASS** |
| P08 affected validation | P08 browser journey rerun on `e9115d4` after the containment: 11/11 (`docs/evidence/p09/p08-affected-rerun/`) | **PASS** |
| Regression | P00–P08 suites passing on the merged accepted baseline | **PASS** |

**Totals:**
* backend **100/100** tests OK (P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9, P07 10, P08 12, P09 9);
* web typecheck and production build OK;
* UI journey **6/6 PASS** at 1440 px and 390 px; P08 journey rerun 11/11.

## Outstanding limitations

Proposed for your disposition:

* **P09-L20.** The evidence uses the deterministic synthetic adapter only; the HTTP adapter was exercised against loopback test sources. The live ServiceNow table and field discovery is pending separate approval, as directed.
* **P09-L21.** The `hourly` and `daily` schedules are stored configuration and are labelled as not run automatically. Syncs run on request through the durable job runner; there is no scheduler in this environment.
* **P09-DEV-004.** Data-model alignment above.
* External write-back does not exist (P10 not authorized).


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P09 · tested 2026-12-26 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p09-integration-hub` |
| Predecessor commit | `c02288d3169100522b6be238152778193686ab75` (accepted P08 baseline on `main`, including the P08 closure record) |
| Current tested commit | `e9115d440401c19de85e7a3c5fa58fbd77961b16` |
| Business requirements covered | BR-019, BR-020 |
| Parent validations | VA-11, VA-12 |
| Result ledger | [`docs/p09/P09_ACCEPTANCE_LEDGER.csv`](P09_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Live ServiceNow access (separate approval); any external write-back (P10 not authorized). |
| Open decisions | P09-DEV-004, P09-L20, P09-L21; approval of live ServiceNow access and discovery; P15-GAP-0008 rostered-hours policy question; customer-perspective policy questions. |
| UI and adapter paths | UI in phase (captured). Adapter: deterministic synthetic ServiceNow-style adapter (captured); HTTP adapter exercised against a loopback test source only. |

**Changed paths.** 19 source and documentation paths changed between the accepted baseline `c02288d` and `e9115d4` (evidence excluded):

* `backend/app`: 2 (`core.py` expected revision, `seed_demo.py`) · `backend/app/modules`: 3 (`integrations.py` new; `__init__.py` router; `leadership.py` P15-GAP-0008 containment)
* `backend/migrations/versions`: 1 · `backend/tests`: 3 (`test_p09_integrations.py`, `test_p09_authz_scope.py`, one assertion in `test_p08_leadership.py`)
* `docs/p09`: 2 · `scripts/ui/specs`: 2 (`p09.json`; `p08.json` leader step)
* `web/app/(app)/integrations`: 3 · `web/app/(app)/leadership/scenarios/[id]` · `web/app/_components/integrations.tsx` · `web/app/_lib/navigation.ts`

## Actual validation results

These were run against the tested commit `e9115d440401c19de85e7a3c5fa58fbd77961b16` on a fresh database with synthetic data (`docs/evidence/p09/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 100 tests in 17.095 s | `docs/evidence/p09/backend-tests.txt` |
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
| File | `docs/evidence/p09/repomix-p09-e9115d4.xml` |
| SHA-256 | `41831512ab13ed66f43e56746b477b6e718883dddb0128ca636cf2d8bcb4e265` (`repomix-p09-e9115d4.xml.sha256`) |
| Source | Tested commit `e9115d440401c19de85e7a3c5fa58fbd77961b16` |
| Files packed | 302 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P09 at tested commit `e9115d440401c19de85e7a3c5fa58fbd77961b16` and record a formal accept or reject at the phase acceptance gate.
* **Data model:** P09-DEV-004, option (a) or (b).
* **Outstanding limitations:** please confirm P09-L20 and P09-L21 as recorded (non-blocking).
* **P15-GAP-0008:** please confirm the scenario containment, and decide the rostered-hours disclosure question.
* **Merge:** the PR for `p09-integration-hub` now targets `main` and stays unmerged until P09 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass. These are developer-executed results on synthetic data, not independent verification.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* No current-phase defect is left open. The carry-forward is recorded as P09-AUTHZ: reproduced before correction and validated.
* **P09-DEV-004**, **P09-L20**, **P09-L21** · disposition requested.
* **P15-GAP-0008** · residual scenario path contained; OPEN pending confirmation.
* **New, customer perspective (non-blocking):**
  * **P15-GAP-0012**: new-organization onboarding is seed-only (DEVELOPER_DEPENDENT).
  * **P15-GAP-0013**: recurring refresh is partial; schedules are not executed, and live connections need deployment settings.
  * **P15-GAP-0014**: mapping profiles cannot be created or changed in the UI.
  * **P15-GAP-0015**: workforce, skills, roster and coverage can be supplied only through the fixture loader.

## CONTINUITY

P10 is not authorized. After P09 is accepted and its baseline closed, the next authorized phase is P11 · Enterprise Qualification (prepared branch `p11-qualification`), only with explicit authorization. Live AI execution and external write-back remain disabled.
