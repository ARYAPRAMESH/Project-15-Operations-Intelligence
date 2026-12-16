# P09 · Enterprise Integration Centre · Phase report

| Field | Value |
|---|---|
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P08 acceptance** (stacked branch). |
| Branch / base | `p09-integration-hub` → base `p08-executive-reviews` |
| **Tested commit** | `bff4c8e39d6803849f09d5dd072c248777ac709f` |
| Repomix | `docs/evidence/p09/repomix-p09-bff4c8e.xml` · SHA-256 `d197d765cc640d26a3036399b716dcb997d09b162f1b9b49f38021ee830d6482` (240 files, security check clean) |
| Migration head | `0010_p09` |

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

## Limitations

* The evidence uses the deterministic synthetic adapter only. The live ServiceNow table and field discovery is pending separate approval, as directed.
* The `hourly` and `daily` schedules are stored as configuration. Syncs run on request through the durable job runner; there is no scheduler daemon in this local environment.
* External write-back does not exist (P10 not authorized).

**GAP-ANALYSIS RECORDS:** none new for P09.

**CONTINUITY:** P10 is not authorized; next is P11 qualification (stacked branch `p11-qualification`).
