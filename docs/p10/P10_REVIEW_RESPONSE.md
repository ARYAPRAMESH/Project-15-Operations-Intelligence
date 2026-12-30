# P10 — Response to the engineering review (bounded verification)

| Reference | Value |
|---|---|
| Phase | P10 — Governed Automation (BR-025; VA-15) |
| Reviewed submission | tested commit `103a25dcf1d1a7b4c9315d25b6b6f174b392a7bb`, evidence commit `12a2cd6`, Repomix SHA-256 `eae5dca5…d13f` |
| **Final tested commit** | **`1bf5fb0962279f0a30940e744de1556516c59048`** (branch `p10-governed-automation`, PR #22 → `main`) |
| Final Repomix | `docs/evidence/p10/repomix-p10-1bf5fb0.xml`, SHA-256 `27bb367e1404e9290d77e67f3c33dc2a6275ccf15df882cdc04813515b51a3cf`, 343 files, no suspicious files |
| Gate | `phase-check p10` (flag on for the qualification stack): RESULT tests=0 typecheck=0 stack=0 journey=0 |
| Cumulative backend | **152/152 OK**: P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9, P07 10, P08 12, P09 24, P10 37 (publication 13, bounded verification 24) |
| P10 browser journey | 10/10 PASS (desktop and narrow, keyboard-only approval); disabled-default stack 1/1 |

All results below were executed by the developer. None has been rerun independently by the reviewer.

**Scope.** The work stayed inside P10. Only the synthetic target was used, and no live source was contacted.
* Nothing changed in other phases' business rules or roles, and no new role or job framework was introduced.
* The P10 migration `0011_p10` was **amended in place**, because P10 is not accepted and no environment outside this qualification has applied it. It now:
  * binds the target record and observation;
  * links each attempt to its generic job by `(org_id, job_id)`, with an additive `UNIQUE (org_id, id)` on `job`;
  * stores human attestations as a separate kind of receipt.

**Files changed since the reviewed submission:**
* `backend/app/modules/publication.py`
* `backend/migrations/versions/0011_p10.py`
* `backend/tests/test_p10_findings.py` (new, 24 tests)
* `backend/tests/test_p10_publication.py` (adapted to the two-phase send, the offering-bound targets and the renamed audit action; engine disposed at teardown)
* `backend/app/seed_demo.py` (demo targets in the intervention's offering)
* `scripts/ui/specs/p10.json` (same targets)
* the three P10 web files (attested state, independent attestation form, new codes)

## 1. Engineering findings

**Method.** Every test in `backend/tests/test_p10_findings.py` was written first and run against the **submitted** code (`findings/before-fix-tests.txt`).
* 21 of 24 tests failed, and 1 errored. That error was a server crash, recorded as P10-FIND-006.
* 2 tests passed unchanged: different idempotency keys on the same intent, and the DEV-005 authority checks. Those behaviours were confirmed, not changed.
* After correction, 24/24 pass (`findings/after-fix-tests.txt`).

### P10-FIND-001 — Authorization at the actual dispatch boundary

| Field | Disposition |
|---|---|
| Reproduction | `Find001DispatchBoundary`: after `begin_send` has committed `sending`, but before the target call, (a) revoke the approval, (b) disable the feature, (c) expire the approval, or (d) let the lease expire and another worker reclaim the job. Also: revoke after the effect, and while the result is unknown. |
| Before result | In all four cases **the note was written to the target** (sink row 1). The validation ran in `begin_send`, whose transaction committed before the call, so nothing protected the window between them. In case (d), the stale worker wrote after losing its lease. Revoking a published intent crashed the server (P10-FIND-006). Revoking an unknown intent returned only `status: unknown`, with no explanation. |
| Classification | **Confirmed defect** (unauthorized new effect possible after revocation, disablement, expiry or fence loss). |
| Correction | The send now has two phases. **Phase 1** (`begin_send`) durably records `sending` under the fence. **Phase 2** (`send`) is one transaction that locks the job row (no other worker can claim it), the attempt and the intent (revocation waits). It revalidates everything again, *then* hands the request to the target, and records the outcome. The **dispatch commitment boundary** is the target call inside that transaction. Before it, any revocation, disablement, expiry, authority change or fence change blocks the attempt with nothing sent. After it, the request cannot be recalled. A revocation that arrives during the send waits for the send to finish. If the note is then at the target, revocation is refused (`ALREADY_PUBLISHED`: it "cannot recall a completed publication"). If the result is unknown, the approval is revoked and the response says `send_initiated: true` and that revocation "cannot recall a request the target may already have accepted". |
| Guarantee stated | No **new** effect can start after a revocation, disablement or expiry commits, or after the worker's fence changes. A request already handed to the target is not recalled. For a real source this depends on the adapter's timeout being shorter than the job lease. This is a requirement for any live adapter (S4/S5), not demonstrated here. |
| After result | PASS. (a), (b) and (c) are `blocked` with `APPROVAL_REVOKED`, `PUBLICATION_DISABLED` and `APPROVAL_EXPIRED`, and 0 sink rows. In (d) the stale worker raises `StaleFence` before any call, 0 rows; worker B records `unknown`, and read-back then confirms `absent`. Revocation after the effect returns 409 `ALREADY_PUBLISHED`; during an unknown result it returns 200 with `send_initiated: true`. |
| Evidence | `publication.py` (`begin_send`, `send`, `revoke`); `test_p10_findings.py::Find001DispatchBoundary` (5 tests) |
| Disposition | Proposed **closed**. |

### P10-FIND-002 — Terminal worker loss and publication recovery

| Field | Disposition |
|---|---|
| Reproduction | `Find002TerminalWorkerLoss`, each on the **final** permitted attempt: the worker is lost before sending; the worker is lost after sending; acknowledgement persistence fails; read-back persistence fails; and the retry budget is exhausted by an error before sending. |
| Before result | Attempts stayed `queued` or `sending` and intents stayed `dispatching` **indefinitely**, because the generic queue never reclaims an exhausted job. Dispatch was then refused (`DISPATCH_IN_PROGRESS`) with no path forward. A possibly-executed effect was never shown as unknown. |
| Classification | **Confirmed defect.** |
| Correction | This reuses the established worker lifecycle and the P09 settlement pattern; no new framework. `settle_abandoned` runs on every publication read and action. It settles attempts whose job the queue will not run again: failed, or final lease expired. The settlement rule: **`queued` becomes `blocked`/`WORKER_LOST_BEFORE_SEND`** (confirmed unsent; it can be dispatched again). **`sending` becomes `unknown`/`WORKER_LOST_AFTER_SEND_START`** (protected; reconcile first). The job is fenced, so a late worker cannot act. The handler also settles immediately when its own final attempt raises. A raised error is now safe at any point, because a `sending` attempt is never resent; the next owner makes it `unknown`. Settlement skips locked rows, so it never waits on a live send. There is no background sweeper; settlement happens on the next read or action. |
| After result | PASS. Lost before sending on the final attempt: `blocked`/`WORKER_LOST_BEFORE_SEND`, the intent is `approved`, and redispatch succeeds. Lost after sending: `unknown`, redispatch is refused with `RECONCILIATION_REQUIRED`, and read-back verifies one effect. Acknowledgement and read-back persistence failures: the job is `failed`, the attempt and intent are `unknown`, sink 1. Budget exhausted before sending: `blocked`, sink 0. |
| Evidence | `publication.py` (`_settle`, `settle_abandoned`, `handle_dispatch`); `Find002TerminalWorkerLoss` (5 tests) |
| Disposition | Proposed **closed**. |

### P10-FIND-003 — Manual reconciliation integrity

| Field | Disposition |
|---|---|
| Reproduction | `Find003ManualReconciliation`: a manual "verified" when the target holds nothing; a manual "verified" when the target holds different content; a manual check by the dispatcher (a third manager), by the requester, and without evidence or reference; and an absence conclusion followed by a stale worker's late send. |
| Before result | A manual `verified` outcome moved the publication to `succeeded` with **no observed digest, even when the target held nothing**, and it was displayed exactly like machine verification. Only the requester was excluded, so the dispatcher could attest to their own send. A one-line note was enough evidence. After read-back confirmed absence, a stale worker could still write, contradicting the recorded evidence. |
| Classification | **Confirmed defect.** |
| Correction | **Read-back decides whenever the target can be read back.** A manual declaration is then refused (409 `READ_BACK_AVAILABLE`, audited with the read-back result). **Manual attestation** is accepted only when read-back is unavailable, and only from an approver who is neither the requester nor the dispatcher (`RECONCILER_NOT_INDEPENDENT`). It requires the evidence inspected, an explanation and, for a present note, the target reference observed. **Storage:** an attestation is a separate receipt kind, `method = manual` with outcome `attested_present` or `attested_absent`. Database checks prevent an attestation from carrying an observed digest or omitting the reconciler, evidence or note. **Outcomes kept distinct:** machine-verified (`succeeded`), human attestation (`attested`, shown as "Attested by independent check · not machine-verified"), confirmed absence (machine `absent` or attested absent), conflicting evidence (read-back `mismatch`: stays `unknown` with `CONFLICTING_EVIDENCE`, and redispatch is never allowed), and unknown. An absence conclusion is refused while a worker still holds a live lease. After FIND-001, a stale worker can no longer send. A redispatch after confirmed or attested absence reuses the same effect key, so even a wrong absence conclusion cannot create a second note (relies on S1). |
| After result | PASS. Manual "present" against an empty target: 409 `READ_BACK_AVAILABLE`. Against different content: 409, then read-back gives `mismatch` with `CONFLICTING_EVIDENCE`, and redispatch is refused. With read-back unavailable, the dispatcher gets 403 `RECONCILER_NOT_INDEPENDENT` and the requester gets 403. Missing evidence or reference gives 422. A valid attestation by the independent approver gives `attested`, with a receipt recording the reconciler, target, effect key, evidence, note and reference, and no digest; it is never `succeeded`, and redispatch is refused. After confirmed absence, the stale worker's send raises `StaleFence`, 0 rows. |
| Evidence | `publication.py` (`reconcile`); `0011_p10.py` receipt checks; `Find003ManualReconciliation` (4 tests); publication UI |
| Disposition | Proposed **closed**. |

### P10-FIND-004 — Source freshness and exact target eligibility

| Field | Disposition |
|---|---|
| Reproduction | `Find004FreshnessAndEligibility`: the connection goes stale after approval; the target's source evidence changes after approval; the connection configuration changes between creation and approval; the intervention is cancelled after approval and then requested again through the API; the target exists in the shared namespace (uploads) but is beyond what this connection has read; and the target is in another offering. |
| Before result | All were **accepted**. Dispatch was 202 with a stale source and with changed evidence. Approval silently **adopted** the changed connection version. A cancelled intervention could be dispatched and newly requested. A record present only through uploads, or in another offering, was a valid target. |
| Classification | **Confirmed defect** (eligibility not bound to the reviewed source context). |
| Correction | **Binding.** The intent binds the target record, its current observation and provider version. The approval binds the same observation, and the requester's connection version and credential. Approval refuses a changed connection or credential (409 `CONNECTION_CHANGED` / `CREDENTIAL_CHANGED`: request again) rather than adopting it. **Eligibility** is checked at creation, approval, dispatch and the send boundary. The intervention must not be cancelled; this is the request form's existing rule, now enforced by the API. The target must have been read by this connection: its version is covered by the connection's committed watermark, in the connection's namespace and table. Connector replays store no per-record evidence, so the watermark is the available proof. The target must belong to the intervention's offering, and must be unchanged since review (`SOURCE_CHANGED`). The connection must be healthy (P09 health: not disabled, never-synced, blocked or failed) and have synced successfully within the organization's `freshness_hours` policy (`SOURCE_STALE`). |
| Owner decisions raised (fail-closed meanwhile) | **P10-Q1**: publication freshness applies the existing `freshness_hours` value to the age of the connection's last successful sync. It does not use P09's source-data lag, which measures source activity, not observation recency. **P10-Q2**: the target must belong to the intervention's offering. Both rules are enforced now; the owner may confirm or amend them. |
| After result | PASS. 409 `SOURCE_STALE`; 409 `SOURCE_CHANGED`; 409 `CONNECTION_CHANGED` at approval; 409 `INTERVENTION_INELIGIBLE` at dispatch and 422 at creation; 422 `TARGET_NOT_READ_BY_CONNECTION`; 422 `TARGET_OUTSIDE_INTERVENTION_OFFERING`. |
| Evidence | `publication.py` (`source_problem`, `target_problem`, `eligibility`, `create_intent`, `approve`); `Find004FreshnessAndEligibility` (5 tests) |
| Disposition | Proposed **closed**, with P10-Q1 and P10-Q2 for owner confirmation. |

### P10-FIND-005 — Concurrent idempotency and outcome consistency

| Field | Disposition |
|---|---|
| Reproduction | `Find005ConcurrencyAndOutcome`: genuinely concurrent requests through independent clients and transactions. A barrier releases them together, and the window between the idempotency check and the intent lock is widened to 0.3 s. Cases: same key and same intent; different keys and the same intent; the same key across two intents. Also: an acknowledgement whose read-back disagrees. |
| Before result | **Same key, same intent:** one 202 and one 409 `DISPATCH_IN_PROGRESS` (no deterministic replay). **Same key, two intents:** one 202 and one **503** (unique violation surfaced as a server failure). **Different keys:** correct (one 202, one 409, one attempt). **Acknowledgement plus disagreeing read-back:** the attempt was `unknown`, but the job outcome was `{"outcome": "ack"}` and the audit recorded `publication.dispatch.ack` / `success`. |
| Classification | **Confirmed defect** (non-deterministic replay, an unexplained server failure, inconsistent outcome semantics). |
| Correction | Dispatch takes a transaction-scoped advisory lock on `(organization, idempotency key)` before the replay check, so concurrent same-key requests serialize. The uniqueness constraints and effect key are kept. The job outcome now reports the attempt's final `state` and `code`. The audit action names the final classification: `publication.dispatch.verified` / `.unknown` / `.failed`, with `acknowledged: true/false` as a detail. An acknowledgement alone is never success; read-back that is unavailable gives `unknown`/`READ_BACK_UNAVAILABLE`. |
| After result | PASS. Same key: two 202 responses with the same attempt ID, one marked `replayed`, one attempt. Different keys: 202 and 409, one attempt. Same key across intents: 202 and 409 `IDEMPOTENCY_KEY_REUSED`. Disagreeing read-back: attempt, intent and job are all `unknown`, the audit action is `.unknown`/failure, and the UI shows "Result unknown". |
| Evidence | `publication.py` (`dispatch`, `finish_send`, `handle_dispatch`); `Find005ConcurrencyAndOutcome` (4 tests) |
| Disposition | Proposed **closed**. |

### P10-FIND-006 — Server error on refusal responses (found during reproduction)

| Field | Disposition |
|---|---|
| Reproduction | `test_revocation_after_effect_is_represented_accurately`: revoke a published intent. |
| Before result | **500.** `ApiError(..., status=...)` collided with the error's own HTTP status argument. The same pattern was in the approval `INVALID_STATE` and reconciliation `NOTHING_TO_RECONCILE` refusals. |
| Classification | **Confirmed defect** (additional, current phase). |
| Correction | The detail field is renamed `current_status` in all three places. |
| After result | PASS: 409 with a correct body. |
| Disposition | Proposed **closed**. |

## 2. P10-DEV-005 — authorization conditions

Accepted in principle with retained conditions. The capability-based model is kept, with no new role and no mandatory three-person workflow.

| Condition | Enforcement | Evidence |
|---|---|---|
| Requester cannot approve their own intent | `SELF_APPROVAL` (403) | `test_s01_wrong_account_target_actor_or_content_prevents_dispatch` |
| Approver cannot dispatch what they approved | `APPROVER_CANNOT_DISPATCH` at request and at the boundary; Send hidden in the UI | same; journey `p10-approve-keyboard` |
| Requester and dispatcher may be the same person | allowed | `Dev005AuthorityConditions` |
| Manual reconciliation independent of requester **and dispatcher** | `RECONCILER_NOT_INDEPENDENT` (403) | `test_manual_attestation_is_independent_and_qualified` |
| Current organization-level authority revalidated | approver and dispatcher checked at request, `begin_send` and the send boundary (`principal_holds_org_capability`) | `Dev005AuthorityConditions` |
| Revoked authority cannot be reused | approver's grant ended: `APPROVER_NO_LONGER_AUTHORIZED`; dispatcher's grant ended after queuing: worker blocks with `DISPATCHER_NO_LONGER_AUTHORIZED`, 0 rows | `Dev005AuthorityConditions` |
| Cross-tenant execution prevented | 404 across organizations; composite keys (section 3) | `test_s01_*`; tenant probes |

## 3. Tenant and parent-integrity probes

Each probe writes a mismatched row in its own transaction, which is rolled back (`findings/before-fix-tenant-probes.txt`, `findings/after-fix-tenant-probes.txt`).

| Relationship | Before | After |
|---|---|---|
| Intent → intervention of another organization | rejected (FK) | rejected (FK) |
| Intent → connection of another organization | rejected (FK) | rejected (FK) |
| Approval → intent, with another organization's `org_id` | rejected (FK) | rejected (FK) |
| Attempt → approval of a different intent | rejected (FK) | rejected (FK) |
| Receipt → attempt of a different intent | rejected (FK) | rejected (FK) |
| **Attempt → generic job of another organization** | **accepted** | rejected: `(org_id, job_id) → job(org_id, id)` |
| **Attempt → job that does not exist** | **accepted** | rejected (FK) |
| **Job naming a queued attempt owned by another job** | **the rogue job drove the attempt** | refused: the attempt must name the job; the rogue job ends `failed`/`JOB_DOES_NOT_OWN_ATTEMPT`; attempt untouched |
| Intent → target record (new) | — | `(org_id, target_record_id) → source_record(org_id, id)` |

## 4. Limitations and gaps

* **P10-L22** (synthetic target only) and **P10-L23** (deployment-level switch): accepted limitations, open.
  * The switch is read from each process's environment, by the API and the worker, when a request or job runs; changing it needs a restart of those processes.
  * It is **not** a dynamically synchronized emergency stop, and is not represented as one.
  * The API and worker behave the same way: a stack without the flag refuses all four mutating entry points, and a queued attempt is blocked at the boundary (`disabled-default/`, `test_s02_disabled_*`, FIND-001(b)).
* **P15-GAP-0023:** accepted, non-blocking. No intervention-to-ticket relationship was introduced.
* **P15-GAP-0007** (test cleanup versus runtime leakage). This was examined because the concurrent tests raised the shutdown warning count.
  * The new `psycopg ... deleted while still open` warnings appear only at interpreter exit. They disappear when the tests dispose the engine at class teardown (3, then 0), so they are pooled connections left for garbage collection, not a runtime leak.
  * The P10 test classes now dispose the engine.
  * The remaining warnings are the previously recorded P09 loopback test-source sockets.
* All other retained gaps and production blockers are unchanged.

## 5. Evidence and source equivalence

| Item | Value |
|---|---|
| Before-fix reproduction | `docs/evidence/p10/findings/before-fix-tests.txt` (at `103a25d`); `before-fix-tenant-probes.txt` |
| After-fix | `findings/after-fix-tests.txt` (24/24), `after-fix-full.txt` (152/152), `after-fix-tenant-probes.txt` |
| Gate at the tested commit | `docs/evidence/p10/summary.txt`, `backend-tests.txt`, `ui-journey.txt`, `screenshots/`, `disabled-default/` |
| Evidence commit | documentation and evidence only; runtime source identical to `1bf5fb0962279f0a30940e744de1556516c59048` (verified with `git diff` excluding `docs/`) |
