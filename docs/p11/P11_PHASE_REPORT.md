# P11 · Enterprise Qualification · Phase report

| Field | Value |
|---|---|
| Status | Qualification evidence recorded offline. **Submitted for review; depends on P00–P09 acceptance** (stacked branch). The owner-signed go/no-go is pending the reviewer. |
| Branch / base | `p11-qualification` → base `p09-integration-hub` (P10 not authorized; no branch) |
| **Tested commit** | `531ffa415153ea7aea18e18c64e701b203b01093` |
| Repomix | `docs/evidence/p11/repomix-p11-531ffa4.xml` · SHA-256 `1024a4dcf88b441ca184f6179d8507c4c45fa3be00f0e0feaae9253804d3110f` (254 files, security check clean) |
| Migration chain | `0001` → `0010_p09`. Unchanged by P11, which adds no application module. |
| Environment | Single Windows host with PostgreSQL 17, FastAPI API, durable worker and Next.js 16 production build. Synthetic data only. |

## Product Lead directions applied

* **P10 is not authorized.** External write-back stays disabled and is shown to be absent (P11-S01).
* **Performance and recovery are recorded as observed baselines.** No targets were approved, so none are asserted.
* P11 adds no application module and no automatic correction. The gap reconciliation is evidence only.

## Deliverables

* **`backend/tests/test_p11_qualification.py`** runs the cross-phase trace, the cross-scope sweep of every resource route, immediate grant revocation, and the write-back absence check.
* **`backend/tools/qualify_performance.py`** runs a concurrent read workload plus a staged concurrent import (connector sync), investigation and review preparation. It records p50 and p95 latency, errors, throughput, dataset size and process memory.
* **`backend/tools/qualify_recovery.py`** runs `pg_dump`, restores into an isolated database and reconciles the result. It then replays the job runner against the restored database.
* **`docs/p11/FINAL_GAP_RECONCILIATION.md`** holds the blocking and non-blocking split, the ranked proposals and the named-data retention note.
* **Evidence:**
  * `docs/evidence/p11/performance-baseline.json`;
  * `recovery-rehearsal.json`;
  * the walkthrough screenshots at 1440 px and 390 px;
  * test and build logs.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P11-I01 upload → investigation → approval → intervention → follow-up | `test_i01_cross_phase_trace` resolves this chain:<ol><li>the approved outcome</li><li>the frozen baseline plan (policy version)</li><li>the improvement</li><li>the intervention</li><li>the decision</li><li>the finding</li><li>the investigation run (cut-off, policy)</li><li>its evidence references</li><li>the source observations</li><li>the committed import batches</li></ol>All evidence is in the same organization and none postdates the run cut-off. Each step is audited, and the chain is reachable through the API: the manager can follow the trace and the auditor can read the finding. | **PASS** |
| P11-S01 cross-scope, revocation, provider failure, safe external disable | `test_s01_cross_scope_sweep_every_resource_route`:<ul><li>enumerates every GET route that takes a resource id (the test fails if a new route is not covered);</li><li>calls 22 of them with demo-organization ids as three foreign-organization roles, which all get 403 or 404 with no id echoed;</li><li>sends an unauthenticated call, which gets 401.</li></ul>`test_s01_revoked_grant_fails_closed_immediately`: ending the leadership grant refuses the export download, reviews and portfolio on the very next request; restoring the grant restores access.<br>`test_s01_external_write_back_disabled`: adapters expose only `describe` and `fetch`; PATCH, write-back and operation configurations are rejected; no write-back route exists.<br>Provider failure is covered by P04-F01, unchanged. Worker and source fail-closed behaviour is covered by P09-S01 and P09-F01. | **PASS** |
| P11-P01 representative concurrency and volume | See **Observed performance baseline** below. Recorded only, because no target is approved. | **RECORDED** |
| P11-R01 backup → isolated restore → replay | See **Observed recovery rehearsal** below. Tool result: **PASS**. | **PASS** |
| P11-U01 multi-role walkthrough and gap reconciliation | Browser walkthrough of 13 steps at 1440 px and 390 px:<ul><li>steward: intake and integrations;</li><li>manager: portfolio, investigations, decisions, improvements and workforce;</li><li>offering lead: interventions;</li><li>leadership: operating reviews;</li><li>auditor: audit trail;</li><li>admin: system status;</li><li>lead denied the integrations page;</li><li>the other organization is isolated.</li></ul>Gaps are reconciled in `FINAL_GAP_RECONCILIATION.md`: **0 open blocking defects**, and 5 ranked non-blocking proposals. | **PASS** |
| Regression | P00–P09 suites | **PASS** |

**Totals:**
* backend **56/56** tests OK;
* web typecheck and production build OK;
* UI walkthrough **13/13 PASS**.

## Observed performance baseline

These values are observations, not targets.

**Dataset:** 1,051 incidents, 360 cases and 6 offerings, with roughly 90 days of synthetic history.

**Read workload** (8 concurrent clients × 15 rounds over 16 role-appropriate paths):

| Measure | Observed |
|---|---|
| Throughput | 19.4 requests/s |
| Errors | 0 non-2xx |
| Latency, all paths | p50 307 ms, p95 1,023 ms |

**Query hot spots:**

| Endpoint | p50 | p95 | Note |
|---|---|---|---|
| `/portfolio/summary` | 821 ms | 1,265 ms | Computes as-of-cut-off metrics on request |
| `/portfolio/signals` | 905 ms | 1,182 ms | Computes as-of-cut-off metrics on request |
| All other paths | — | ≤ 600 ms | |

**Staged concurrent writes, issued alongside reads:**

| Request | Status | Latency |
|---|---|---|
| Connector sync | 202 | 477 ms |
| Review preparation | 201 | 882 ms |
| Investigation request | 202 | 463 ms |

Reads during these writes had a p95 of 1,353 ms. The background sync completed successfully.

**Memory (working set):**

| Process | Memory |
|---|---|
| PostgreSQL | 338 MB |
| Python (API and worker) | 221 MB |
| Next.js | 107 MB |

## Observed recovery rehearsal

These durations are observations, not targets. The tool result is **PASS**.

| Step | Observed |
|---|---|
| Backup | `pg_dump` custom format, 1.11 MB, SHA-256 recorded, 1.3 s |
| Restore | Into a new isolated database, 3.1 s. Migration revision `0010_p09` matches. |
| Replay | Watermark cleared on the restored database, then a full re-read of 1,050 rows: 1,049 replayed onto the restored identities, 1 foreign-organization row rejected, **0 accepted**, no jobs left pending. 5.9 s. |
| **Total** | **About 10.3 s** of observed recovery |

**Reconciliation between the source and the restored database:**
* **Rows:** every table's row count matches.
* **Organization scope:** every org-scoped table's per-organization counts match.
* **Audit trail:** count, maximum id and digest match.
* **Triggers:** the immutability and guard trigger inventory matches.
* **Source database:** it is unchanged by the replay.

## Limitations

* This is a single-host local environment. The figures describe this machine, not a production deployment. A representative pilot environment and approved targets are needed before any go/no-go.
* There is no live source or ServiceNow downtime test. That needs separately approved live access; the synthetic expired-auth and throttling paths are covered in P09.
* There are no CPU utilisation samples, only process memory.

**GAP-ANALYSIS RECORDS:** none new; all five existing rows are reconciled in `docs/p11/FINAL_GAP_RECONCILIATION.md`.

**CONTINUITY:** this completes the authorized phase set (P10 not authorized). Next comes reviewer disposition and the owner-signed go/no-go.
