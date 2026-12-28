# P09 — Response to the consolidated engineering review (bounded verification)

| Reference | Value |
|---|---|
| Phase | P09 — Enterprise Integration Centre (BR-019, BR-020; VA-11, VA-12) |
| Reviewed submission | tested commit `e9115d440401c19de85e7a3c5fa58fbd77961b16`, evidence commit `40ffa0d`, Repomix SHA-256 `41831512…e265` |
| **Final tested commit** | **`3b011453b49bba2edc7f4b1e3ab16cdc452b2679`** (branch `p09-integration-hub`, PR #10 → `main`) |
| Commits since the reviewed submission | `19b7ef9` (FIND-001..004 corrections), `3b01145` (FIND-002 list health); both runtime, then one evidence-only commit |
| Final Repomix | `docs/evidence/p09/repomix-p09-3b01145.xml`, SHA-256 `0bbb02803d6bc4ba17228c289ad1e377e8784b9a9856fd2bf061f141846d2964`, 305 files, no suspicious files |
| Gate | `phase-check p09`: RESULT tests=0 typecheck=0 stack=0 journey=0 |
| Cumulative backend | **115/115 OK**: P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9, P07 10, P08 12, P09 24 (integrations 4, carry-forward 5, review findings 15) |
| P09 browser journey | 6/6 PASS. The centre step now also requires the stale state to be visible. |

All results below were executed by the developer. None has been rerun independently by the reviewer.

The work stayed inside P09. Nothing changed in the schema, roles, permissions, business rules or other phases. No live source was contacted: every source was a loopback server or the scripted synthetic adapter, and every credential was a synthetic test value.

Source changed in 5 files since the reviewed submission, all P09:
- `backend/app/modules/integrations.py`
- `backend/tests/test_p09_findings.py` (new)
- `web/app/_components/integrations.tsx` (help text only)
- `web/app/(app)/integrations/page.tsx`
- `scripts/ui/specs/p09.json` (one added expectation)

## 1. Engineering findings

Every test in `backend/tests/test_p09_findings.py` was written first and run against the unchanged code:
- 13 of the 14 tests failed (`docs/evidence/p09/findings/before-fix-tests.txt`).
- The rejected-credential test already passed, so that behaviour was confirmed, not changed.
- A 15th test, list-versus-health, was added later. It failed first too (`findings/before-fix-list-health.txt`).

The loopback source follows the documented ServiceNow encoded-query rules:
- `^OR` binds more tightly than `^` (AND).
- `^NQ` joins whole queries.

Its rows belong to another organization, so every row is rejected on ingest. The checks therefore exercise cursors, retries and states without changing the seeded evidence.

### P09-FIND-001 — Connection configuration version consistency

| Field | Disposition |
|---|---|
| Reproduction | `test_find001_configuration_change_after_queueing`: queue a sync at version N; change the table to version N+1; run the original job. Then try to change the table, or the source identity, of a connection that already has a checkpoint. |
| Before result | The job recorded `connection_version` N but ran with the N+1 configuration: it read the other table and reported `succeeded`, with provenance that did not match. A configuration change could also move the table or endpoint of a connection that already had a checkpoint, so the old watermark would be reused for another table or source. A `provider` change was silently ignored, yet still raised the version. |
| Classification | **Confirmed defect** (synchronization provenance and checkpoint reuse). |
| Correction | **Execution:** `run_sync` compares the connection's current version with the version the sync recorded. If they differ, the sync ends `blocked` with `CONFIGURATION_CHANGED` and nothing is read; the user requests a new sync. **Configuration:** `configure` refuses a different `provider` (422 `PROVIDER_IMMUTABLE`). It also refuses to move `table_name` or `endpoint_ref` once a watermark exists (409 `CHECKPOINT_BOUND`): another table or source needs a new connection. Credential rotation and the other settings stay editable. No new configuration infrastructure was added. |
| After result | PASS. The queued job is `blocked`/`CONFIGURATION_CHANGED` with 0 pages; a new request records version N+1 and succeeds; both changes to a checkpointed connection are refused and its version stays the same. |
| Evidence | `backend/app/modules/integrations.py` (`run_sync`, `configure`); `backend/tests/test_p09_findings.py`; `docs/evidence/p09/backend-tests.txt` at `3b01145` |
| Regression | P09 24/24; cumulative 115/115; journey 6/6 |
| Disposition | Proposed **closed**. |

### P09-FIND-002 — Terminal failure and synchronization recovery

| Field | Disposition |
|---|---|
| Reproduction | `test_find002_unexpected_failure_exhausts_retries`: page 1 commits, then every later read raises an unexpected exception whose message contains the credential, until the worker's 2 attempts are used up. `test_find002_worker_lost_on_final_attempt`: a worker stops on its final attempt (lease expired, attempts exhausted). `test_find002_connection_list_reports_the_same_health_as_the_health_view`. |
| Before result | **After retries ran out:** the generic job ended `failed`, but the sync record stayed `running` indefinitely. **After the worker was lost:** the job was never claimed again, health showed `syncing` indefinitely, and the unique active-sync index refused every later sync (`SYNC_IN_PROGRESS`), so recovery was impossible. **On the list page:** the "Healthy" figure counted the last run's success, so a connection whose health view said `stale` (source data 299 h old against a 48 h policy) was counted as healthy. |
| Classification | **Confirmed defect**: inaccurate terminal state, blocked recovery, and a success state shown for stale data. |
| Correction | **Unexpected exception:** on the final attempt, the sync handler marks the sync `failed`/`WORKER_ERROR` under the existing fence, then re-raises so the generic job is failed as before. The stored detail names only the exception type, never its message. **Lost worker:** a sync whose job failed, or whose lease expired with attempts exhausted, is settled as `failed`/`WORKER_LOST` when the next sync is requested; health reports it as `failed` meanwhile. **List page:** the list and the health view now share one server-side health definition (`_health`), and the list shows `Stale` with the source age and policy. The fencing invariant is unchanged: every write still checks the fence. |
| After result | PASS. **Retries exhausted:** `failed`/`WORKER_ERROR`; the token is not in the sync record; health is not `syncing`. Page 1 and its checkpoint (00:09) are kept, and the next authorized sync resumes from the checkpoint and succeeds (16 rows, including the replayed watermark row). **Lost worker:** health shows `failed`, a new sync is accepted (202), and the lost sync becomes `failed`/`WORKER_LOST`. **List:** list and health agree for every connection. |
| Evidence | `integrations.py` (`handle_sync`, `_settle_abandoned`, `_health`, `start_sync`); `web/app/(app)/integrations/page.tsx`; `docs/evidence/p09/ux-walkthrough/screens/p09-integration-centre.png` |
| Regression | as above |
| Disposition | Proposed **closed**. |

### P09-FIND-003 — Pagination progression and watermark integrity

| Field | Disposition |
|---|---|
| Reproduction | Loopback fixtures (`test_find003_*`):<br>• repeated full pages<br>• an unordered page<br>• 15 rows sharing one timestamp, then 15 later rows with smaller `sys_id` values, at page size 10<br>• an overlap rescan of earlier cursors<br>• a missing `sys_updated_on`, a malformed `sys_updated_on`, and a missing `sys_id` |
| Before result | **Repeated pages:** the sync looped until the fixture's safety stop and reported `succeeded`. **Unordered page:** accepted. **Equal timestamps:** the live adapter's query `ts>X^ORts=X^sys_id>Y` means (ts>X OR ts=X) AND sys_id>Y, so after a page boundary inside equal timestamps it **skipped 15 of 30 rows** and reported `succeeded`. **Overlap rescan:** read **0 rows**. The resume cursor printed the database session's local time (Asia/Calcutta here) with a UTC `Z` suffix, shifting the resume point 5½ hours forward, so source changes in that gap would be lost. **Malformed records:** a row without a cursor field was accepted (and a missing field on the last row would have crashed the run as an unexpected error). |
| Classification | **Confirmed defects**: unbounded execution, skipped rows, and a time-zone-dependent cursor, each reported as a successful refresh. |
| Correction | **Before commit:** each page is validated before anything is committed (`_page_problem`). Every row needs a parseable `sys_updated_on` and a `sys_id`. Rows must be strictly ordered by (`sys_updated_on`, `sys_id`). The first row must come after the cursor. Otherwise the sync ends `failed` with `MALFORMED_SOURCE_RECORD`, `UNORDERED_PAGE` or `NON_PROGRESSING_SOURCE`; earlier committed pages and the checkpoint are kept. **Query:** the live query uses `^NQ` for "(ts > X) OR (ts = X AND sys_id > Y)". **Cursor:** the resume cursor is converted to UTC. **Watermark:** it advances by the (timestamp, tiebreaker) pair and never moves back. |
| After result | PASS. **Repeated pages:** `NON_PROGRESSING_SOURCE` after 2 requests. **Unordered page:** `UNORDERED_PAGE` with 0 pages. **Equal timestamps:** all 30 rows read; the watermark ends at (00:01, a014). **Overlap rescan:** revisits all 12 rows, and the watermark stays at (00:11, d011). **Malformed records:** each of the three cases ends `MALFORMED_SOURCE_RECORD` with 0 pages. Canonical records are not duplicated: rescanned rows replay onto their existing identities (P09-I01). |
| Evidence | `integrations.py` (`HttpTableAdapter.fetch`, `_page_problem`, `run_sync`); `findings/before-fix-tests.txt` |
| Regression | as above |
| Disposition | Proposed **closed**. The query is validated against the documented encoded-query rules, not a live instance (P09-L20). |

### P09-FIND-004 — Transient failure classification and retry

| Field | Disposition |
|---|---|
| Reproduction | Loopback responses (`test_find004_*`): a single HTTP 503; a persistent 503 with `max_retries` 2; a connection closed without an answer; a request timeout; a malformed (non-JSON) body; a rejected credential (401). |
| Before result | **HTTP 503:** permanent `SOURCE_ERROR` with no retry. **Timeout:** permanent `SOURCE_UNREACHABLE` with no retry. **Interrupted connection:** surfaced as an unexpected exception, so it was "retried" only by consuming a whole worker attempt. **Malformed body:** the same unexpected exception, so the sync record stayed `running` (attempts 2). **Rejected credential:** already `blocked`/`AUTH_EXPIRED` with no retry; this was confirmed and left unchanged. |
| Classification | **Confirmed defect** (transient failures not retried; malformed response left the run non-terminal). |
| Correction | **Transient failures:** HTTP 500, 502, 503 and 504, network interruptions and timeouts are now one `Transient` class. They get the same bounded exponential back-off as throttling (HTTP 429), counted in `retries` against `max_retries`. When the budget is spent, the sync ends `failed` with `SOURCE_UNAVAILABLE`, `SOURCE_UNREACHABLE` or `RATE_LIMITED`. **Permanent failures** are not retried: a malformed body or a response with no record list ends `MALFORMED_RESPONSE`; other HTTP 4xx responses end `SOURCE_ERROR`; 401 and 403 end `AUTH_EXPIRED`. **Settings:** timeout and back-off are module settings (`HTTP_TIMEOUT` 15 s, `BACKOFF_SECONDS` 1 s). **UI:** the Integration Centre explains each new outcome code. |
| After result | PASS. **Single 503:** succeeds after 1 retry. **Persistent 503:** `failed`/`SOURCE_UNAVAILABLE` after 3 counted retries, in 1 worker attempt. **Interruption and timeout:** each succeeds after 1 retry. **Malformed body:** `failed`/`MALFORMED_RESPONSE` with 0 retries. **Rejected credential:** `blocked`/`AUTH_EXPIRED` with 0 retries and a single request. |
| Evidence | `integrations.py` (`Transient`, `HttpTableAdapter._get`, retry loop); `web/app/_components/integrations.tsx` |
| Regression | as above; the accepted P09-F01 throttling checks still pass with the same codes. |
| Disposition | Proposed **closed**. |

## 2. P09-DEV-004 — tenant-integrity verification

The database probes and the audit of real rows are in `docs/evidence/p09/findings/tenant-integrity-probes.txt`, together with the probe script. The probes ran inside a transaction that was rolled back.

| Question | Actual result |
|---|---|
| Can inconsistent organization and parent relationships be persisted? | **Yes, for two tables.** `sync_job` is protected: a sync job for org B on a connection of org A fails with a foreign-key violation, because of the composite foreign key. `source_watermark` and `integration_discrepancy` are not protected: an `org_id` that differs from the parent's is **accepted**. |
| Can a watermark reference a sync job of another connection or organization? | **Yes.** `source_watermark.sync_job_id` references `sync_job(id)` only, so the probe that pointed connection A2's watermark at connection A's job was **accepted**. |
| Can discrepancy ownership conflict with its sync job? | **Yes.** The probe that gave a discrepancy org B on a sync job of org A was **accepted**. |
| `sync_page` | It has no `org_id`. It belongs to its sync job through a foreign key; a page for a missing job is rejected. It is only ever read through an organization-checked sync job. |
| Do the API, worker and reconciliation paths preserve the invariant? | **Yes.** The audit after the full suite (33 sync jobs, 50 pages, 16 watermarks, 105 discrepancies) found **0** inconsistent rows on each of the four relationships. Every writer takes `org_id` and `connection_id` from the fenced, organization-checked sync job. Every reader reaches watermarks, pages and discrepancies through a connection or sync job that has already been checked against the caller's organization. |

**Assessment.** No API or worker path can create or expose an inconsistent row today. The gap is defense in depth: the database does not yet enforce what the code guarantees. This is recorded as **P15-GAP-0016** and has **not been implemented**. It is not a P09 functional defect.

**Minimum proposed schema change, submitted for approval.** One additive migration (`0011`), with no data migration because the audit found no violating rows:

```sql
ALTER TABLE sync_job ADD CONSTRAINT sync_job_connection_id_key UNIQUE (connection_id, id);
ALTER TABLE source_watermark
  ADD CONSTRAINT source_watermark_org_connection_fk FOREIGN KEY (org_id, connection_id) REFERENCES integration_connection(org_id, id),
  ADD CONSTRAINT source_watermark_connection_job_fk FOREIGN KEY (connection_id, sync_job_id) REFERENCES sync_job(connection_id, id);
ALTER TABLE integration_discrepancy
  ADD CONSTRAINT integration_discrepancy_org_job_fk FOREIGN KEY (org_id, sync_job_id) REFERENCES sync_job(org_id, id);
```

`sync_page` is unchanged; adding an `org_id` column would be duplicate persistence.

**Disposition requested.** Accept the representation; approve or defer the proposed `0011` constraint migration.

## 3. Limitations

**P09-L20** (synthetic adapter validation): ACCEPTED LIMITATION — OPEN, as directed.
- The FIND-003 and FIND-004 checks used loopback sources only.
- The adapter is not represented as qualified for live production.

**P09-L21** (schedule execution): ACCEPTED LIMITATION — OPEN.
- The UI still separates the stored schedule from operational recurring refresh: "hourly (stored; not run automatically here)".

**P15-GAP-0007** (resource lifecycle) is retained.
- The backend log still shows the same three `ResourceWarning`s (6 lines) as at submission.
- All three come from earlier tests.
- The new tests add none, and their loopback servers are shut down.

## 4. Gap-analysis records

### P15-GAP-0008 — workforce disclosure: containment verified; gap stays OPEN

The scenario results, version comparisons and API responses were checked against the aggregate boundary on the running synthetic stack at `3b01145` (`findings/gap0008-scenario-disclosure-probe.txt`):
- **Leadership (aggregate):** the scenario list, the baseline comparison and the version-1-versus-latest comparison contain none of these:
  - `required`, `available` or `required_hours`;
  - removal entries (`remove`) or `staff_ref` values;
  - staff display names.
- **Managers** hold organization-level `workforce.read` and `workforce.named`, so they correctly receive full detail.
- **Every other demo persona** gets 403.

UI behaviour was verified by the P08 browser journey rerun recorded at submission (11/11, `docs/evidence/p09/p08-affected-rerun/`). The leadership and scenario code has not changed since.

**Bounded policy assessment.** This lists where approved aggregate measures could still reveal restricted information. Nothing has been changed, and any change needs separate approval.

| Measure (approved in) | Shown to | How it could reveal restricted information | Current control |
|---|---|---|---|
| `rostered_hours` per offering (P07 workload) | aggregate and named | Rostered hours divided by the window length is the average number of specialists on duty. For an offering staffed by one or two people, rostered hours *are* that person's working hours. `items_per_rostered_hour` then becomes an individual productivity figure, which contradicts the stated principle that individuals are never scored. | **None for small groups.** The workload response does not apply `workforce_min_group` (default 3). |
| Coverage covered/gap/unknown counts per offering and window (P07) | aggregate | With one person per shift, a gap appearing exactly while a known person is away identifies that person's absence. | Small-group suppression applies to skill counts. Shift `required` and `available` are withheld from aggregate viewers (P08 remediation). |
| Scenario `delta` totals with reduced-availability windows (P08) | aggregate | A change in gap hours over a disclosed window shows whether the removed availability was the only cover. Repeated scenarios over overlapping windows can narrow this further. | Removal counts, `required_hours` and names are withheld (P09 containment). The totals remain. |
| Overlapping or adjacent query windows (coverage filters) | aggregate | Differencing two filtered aggregates isolates a small group. | Filters were closed for aggregate viewers in P08 (`compute_coverage` aggregate level). |

**Owner question (P15-GAP-0008-Q, unchanged):** should `workforce_min_group` apply to the per-offering workload measures (rostered hours and items per rostered hour) and to scenario totals for aggregate viewers?

Until that is decided:
- no threshold is introduced;
- no approved measure is changed;
- real workforce deployment remains subject to privacy qualification.

### P15-GAP-0009 — workforce evidence duplication

Unchanged: OPEN and a production-qualification blocker. Q1–Q4 remain owner decisions. No workforce correction was made.

### Retained gaps

The following keep their existing dispositions:
- P15-GAP-0001 to 0007, 0010 and 0011;
- P07-L16 and every other accepted limitation;
- P15-GAP-0012 to 0015 (non-blocking adoption gaps), with CUST-Q1 and CUST-Q2 kept separate.

### New gap records

| Gap | Summary |
|---|---|
| P15-GAP-0016 | The tenant composite-key proposal described above. |
| P15-GAP-0017 to 0022 | Consolidated product and UI/UX observations. All are non-blocking, and nothing was implemented. See `docs/p09/P09_PRODUCT_EXPERIENCE_ASSESSMENT.md`. |

## 5. Evidence and source equivalence

**Tested source** (`docs/evidence/p09/`):
- `TESTED_COMMIT` (`3b01145`)
- `backend-tests.txt` (115/115)
- `ui-journey.txt` and `screenshots/`
- `web-typecheck.txt`, `web-build.txt`, `stack-start.txt` and `summary.txt`
- `repomix-p09-3b01145.xml` with its `.sha256`

**Findings** (`findings/`):
- before-fix test runs
- tenant-integrity probes
- GAP-0008 disclosure probe

**Product assessment** (`ux-walkthrough/`): 54 screenshots, 3 journey recordings (WebM), `walkthrough.json` metrics and the capture script.

**Retained from the reviewed submission:**
- `repomix-p09-e9115d4.xml`
- `authz-carry-forward/`
- `p08-affected-rerun/`

**Source equivalence.**
- The evidence commit after `3b01145` changes only `docs/`.
- `git diff --stat 3b01145 <evidence commit> -- . ':!docs'` is empty.
- The Repomix was generated from a clean worktree of `3b01145` and excludes the evidence Repomix files.

P10, live AI provider execution, live external integration and external write-back remain unauthorized and were not used.
