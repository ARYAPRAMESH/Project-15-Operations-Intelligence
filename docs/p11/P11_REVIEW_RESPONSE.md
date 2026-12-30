# P11 — Mandatory evidence reconciliation (response to the final engineering review)

| Reference | Value |
|---|---|
| Review | P11 Final Engineering Review: PASS WITH ACCEPTED LIMITATIONS — SYNTHETIC QUALIFICATION ONLY; baseline closure authorized subject to mandatory evidence reconciliation (sections 3.1, 3.2) |
| Reviewed submission | tested `bd6b1dd19b6a54103b3d9ea01531b67a2a437550`, evidence `ba227c6`, Repomix `9cb3aba7…d3d9` (357 files) |
| **New exact tested commit** | **`aaea9e377743dcdb6e73fb06f36b09e361ddbf47`** (branch `p11-enterprise-qualification`, PR #24) |
| New Repomix | `docs/evidence/p11/repomix-p11-aaea9e3.xml`, SHA-256 `e122b89ce7be52babc80b341ba8c6b6014749004feed2b7b409ed98f09eeaffb`, 371 files |
| Changed since the reviewed commit | `backend/tests/test_p11_qualification.py` only (qualification source). **No application code, migration, route, screen, role or business rule changed.** |
| Gate | `phase-check p11`, publication flag unset: `RESULT tests=0 typecheck=0 stack=0 journey=0` · **158/158** · journey 19/19 |

All results are developer-executed. Following the review, the new head is submitted for review **before merge**. The baseline closure (merge, accepted-baseline Repomix, final records) follows on the reviewed head.

## 3.1 Cross-organization write qualification

**Reproduction first** (`docs/evidence/p11/reconciliation/write-sweep-statuses-empty-body.txt`, reviewed sweep code, empty bodies):
* For **10 of 21** write routes, the foreign role that holds the capability received **422** (payload validation), not an organization-scope refusal. The handlers validate the payload before looking up the resource.
  * The affected routes: grants, decisions, finding review, knowledge gaps, intervention assignment, intervention transitions, publication reconcile (all three roles), publication revoke and support-request transitions.
  * The 422 carries no resource data, so it is not a leak. It does show that the sweep had not exercised the authorization boundary on these routes.
* For leadership review approve and export, all three foreign personas lacked the leadership capability (403), so the **organization** boundary for a capability holder was never exercised.
* Classification: confirmed qualification-evidence limitation. **No application authorization defect was found** (see the results below).

**Reconciliation against the existing phase tests:**
* Each route also appears in its own phase's authorization tests (P01, P02, P04–P10 `*_authz_scope.py` and finding tests). Their payload validity and cross-organization scope vary by phase, so they do not establish one uniform valid-payload boundary across all 21 routes.
* Rather than infer coverage file by file, the P11-S01 write sweep now establishes it directly for every route.

**Correction (qualification source only):** `test_s01_cross_scope_sweep_every_write_route` now works as follows for each of the 21 state-changing ID routes:
1. **Valid request payload:** built from the current demo-organization record (current version or revision, an existing team, required reason or note, and an `Idempotency-Key`).
2. **Explicit cross-organization rejection:** the identical payload is sent by **four** foreign roles. The leadership persona was added through the admin API, so the leadership routes are covered. Every response must be 403 or 404, **never 422**, with no ID echoed. At least one capability holder must receive **404 from the organization-scope lookup**.
3. **Protected records and business effects unchanged:** a content digest of **every org-scoped table** for the demo organization, plus the synthetic publication target's row count, is identical before and after the foreign requests.
4. **Authorized same-organization positive control:** the same request by the authorized demo role must pass authorization and validation: 2xx, or 409 for a business-state precondition evaluated **after** the scope lookup.

**After result** (`reconciliation/write-sweep-valid-payload.json`): 21/21 routes PASS.
* Foreign requests: 84 of 84 refused (403/404, 0 × 422). On every route, a capability holder received 404.
* Records: unchanged.
* Controls: **13 × 2xx** (effect produced) and **8 × 409**, each a business state reached after the boundary:
  * `FINDING_CLOSED`, `NOT_PENDING`, `BATCH_ALREADY_COMMITTED`, `OUTCOME_EXISTS`;
  * `ALREADY_APPROVED`, `INVALID_STATE`, and `ALREADY_PUBLISHED` (twice).

**Retained for separately authorized production qualification:**
* 2xx positive controls for the 8 state-precondition routes, using freshly prepared states;
* valid-payload coverage of the `{key}` offering-administration routes, which are excluded because offering keys repeat across organizations;
* the same sweep against a production identity provider.

Recorded as **P11-REV-001**.

## 3.2 Integrated business journey (P11-I01)

**Reconciliation of each journey step against accepted evidence:**

| Journey step | Accepted phase evidence (executed fresh in that phase) | Executed fresh in one chained P11 journey before this response? |
|---|---|---|
| Upload and commit | P02-F01/I01 (`test_p02_intake`) | No |
| Investigation that cites the uploaded data | P04-F01 (`test_p04_investigation`) | No |
| Review and decision → intervention | P05-F01 (`test_p05_decisions`) | No |
| Intervention to completion | P05-F02 / P06 (`make_completed`, `finish`) | No |
| Measured outcome, submitted and approved | P06-I01/S01 (`test_p06_improvement`) | No |
| Trace back to source and cut-off | P11 `test_i01_cross_phase_trace` (seeded outcome) | Trace only |

Each step was verified in its own phase, but the chain from intake to measured outcome had not been executed as one fresh journey. **Completed the necessary check:** `test_i01_fresh_business_journey`, through the delivered API in one run:
1. The steward uploads 3 new synthetic records and commits them; the batch is `committed`.
2. The manager investigates the offering, and the run's evidence **cites the freshly committed batch**.
3. The finding is reviewed and accepted, then approved into an intervention.
4. The improvement is tracked, and the intervention moves `in_progress` → `completed`.
5. The outcome is submitted and approved by a second manager.
6. The approved outcome traces back through plan, improvement, intervention, finding, run, evidence and observation to **the same batch uploaded in step 1**. All traced batches are committed, and at least 5 distinct audited actions cover the journey's resources.

Result: **PASS**. The seeded-outcome trace (`test_i01_cross_phase_trace`) is retained. Recorded as **P11-REV-002**.

**Observation raised during the journey (not a P11 defect): P15-GAP-0025.**
* The manager who submitted an outcome could also approve it (`reconciliation/outcome-self-approval-observation.txt`).
* The approved P06 contract (P06-S01) requires outcome-approval **authority** for the offering, not a different person from the submitter, so the accepted behaviour matches its contract.
* The fresh journey uses a second manager. No change was made.
* This is recorded for an owner decision on separation of duties for outcome approval.

## 3.3 Recovery qualification

Accepted within the demonstrated local synthetic scope. The following are retained for separately authorized production qualification:
* business-record **content** reconciliation (beyond counts, scopes, audit and triggers);
* recovery isolation;
* a representative recovery environment.

The observed ~11 s is **not** a production RTO. Recorded as **P11-L25** (accepted limitation, open).

## 3.4 Resource lifecycle

Shutdown-time socket and connection warnings are still present in the backend log. **P15-GAP-0007** is retained with its earlier investigation (test cleanup, not runtime leakage); it is SAFE_TO_DEFER.

## Owner decisions, limitations and readiness

* **P11-Q1:** OPEN owner decision. The observed values are baselines only, and no targets are imposed retrospectively.
* **P11-L24:** ACCEPTED LIMITATION — OPEN: single host, no CPU sampling, no multi-host and no live-source downtime run.
* **Owner readiness disposition**, recorded against the accepted baseline:
  * continued synthetic demonstration: **GO**;
  * real-data read-only pilot: **NO-GO**;
  * production deployment: **NO-GO**;
  * live AI provider activation: **NOT AUTHORIZED**;
  * live external publication: **NOT AUTHORIZED**.

  P10 remains disabled by default. This is not production certification, commercial release readiness or authorization to process customer data.

**Environment note.** The full backend suite took 510 s in this run, against 93 s in the reviewed run. The host was under memory pressure during this session. This is an observation about the developer machine, not a qualification figure.

## Gap register records (authoritative register; no parallel register)

| ID | Classification | Owner | Dependency | Stage | Closure criteria | Status |
|---|---|---|---|---|---|---|
| P11-REV-001 | Security qualification evidence limitation | Arya | P11-S01 | Corrected in P11 qualification source; production items retained | 21/21 valid-payload sweep with controls (met). Retained: 2xx controls for state-precondition routes, `{key}` routes, production identity provider. | OPEN (P11 part met; production part retained) |
| P11-REV-002 | Mandatory evidence reconciliation | Arya | P11-I01 | P11 | Fresh chained journey PASS | CLOSED |
| P11-L25 | Production qualification limitation (recovery) | Arya | Production qualification | Separately authorized | Content reconciliation, isolated recovery and representative environment demonstrated | OPEN |
| P15-GAP-0025 | Governance observation (owner decision) | Product owner | Outcome approval rule (P06) | Final product or governance review | Owner decides whether the outcome approver must differ from the submitter | OPEN |
| P15-GAP-0007 | Resource lifecycle (reused) | Arya | Resource-lifecycle qualification | Separately authorized | No shutdown warnings, or shown to be test-only | OPEN, SAFE_TO_DEFER |

**Consolidation** (recorded; nothing marked corrected):
* P15-GAP-0011 → surviving records 0017 and 0021.
* P15-GAP-0005 and 0006 → surviving record 0021.
* The original IDs, evidence and history are preserved, and the closed findings are not reopened.
