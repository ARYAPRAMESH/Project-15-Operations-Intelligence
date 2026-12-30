# P10 · Governed Automation · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P10 · Governed Automation (optional authorization) · BR-025 · VA-15 |
| Phase post | [Discussion #11](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/11) |
| Authorization | P10 **AUTHORIZED FOLLOWING SUCCESSFUL P09 BASELINE CLOSURE** ([P09 final acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/10)). Closure completed: [`../p09/P09_BASELINE_CLOSURE.md`](../p09/P09_BASELINE_CLOSURE.md), accepted main `983860b`, closure record merged as `78fb335`. |
| Scope interpretation | The published P10 instructions only, with no expansion from the product research. One governed publication flow, **disabled by default**, exercised only against a **synthetic in-process target**. No live adapter, connection, credential or external write. The exact outbound scenario is submitted for maintainer acceptance: [`P10_OUTBOUND_SCENARIO.md`](P10_OUTBOUND_SCENARIO.md). |
| Status | Reviewed: FUNCTIONAL DELIVERY SUBSTANTIALLY MET, BOUNDED VERIFICATION REQUIRED ([review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/11)). **Resubmitted with the bounded verification:** [`P10_REVIEW_RESPONSE.md`](P10_REVIEW_RESPONSE.md) (FIND-001..006 reproduced and corrected; tenant probes; DEV-005 conditions). The synthetic `add_work_note` scenario is accepted for bounded synthetic qualification only. |
| **Final tested commit** | `1bf5fb0962279f0a30940e744de1556516c59048` · Repomix `docs/evidence/p10/repomix-p10-1bf5fb0.xml`, SHA-256 `27bb367e1404e9290d77e67f3c33dc2a6275ccf15df882cdc04813515b51a3cf` (343 files) · cumulative 152/152 · journey 10/10. The rows below describe the original submission at `103a25d`; its Repomix is retained. |
| Branch / base | `p10-governed-automation` → base `main` `78fb335` |
| **Tested commit (original submission)** | `103a25dcf1d1a7b4c9315d25b6b6f174b392a7bb` |
| Repomix | `docs/evidence/p10/repomix-p10-103a25d.xml` · SHA-256 `eae5dca5b514d124c71d8e89f740b4699b16a265fc355f483b60a0dcc79fd13f` (328 files) |
| Migration head | `0011_p10` |

## Submission checklist

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above |
| 2 | Phase and implementation status | Table above |
| 3 | Branch and exact tested commit | `p10-governed-automation` · `103a25dcf1d1a7b4c9315d25b6b6f174b392a7bb` |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | Yes. No customer information, credentials or confidential records. |
| — | Result ledger | [`P10_ACCEPTANCE_LEDGER.csv`](P10_ACCEPTANCE_LEDGER.csv) |

## Entry gate

* P09 was accepted, PASS WITH ACCEPTED LIMITATIONS. The baseline closure was merged; it verified the submitted Repomix, regenerated it identically, merged PR #10 at the evidence head, confirmed runtime equivalence and produced the accepted-baseline Repomix `d294c579…101d`.
* The P10 branch starts from that main (`78fb335`). No earlier phase file was changed, apart from these wiring points:
  * the router list (`modules/__init__.py`);
  * three `publication.*` capabilities in `ROLE_CAPS`;
  * the expected schema revision;
  * one navigation entry;
  * a demo seed step that runs only when the flag is on;
  * two journey actions (`focus`, `press`) for keyboard checks.
* Accepted controls carried forward unchanged:
  * capability and scope authorization;
  * fenced durable jobs;
  * read-only integrations;
  * workforce privacy;
  * no live AI;
  * no external write-back to real systems.
* Accepted limitations carried forward, not passed: P00-L1 to P09-L21 (P07-L16 production blocker), P15-GAP-0007, 0008, 0009 (production blocker), 0010 to 0016, and 0017 to 0022.

## Implementation summary

**Data (migration `0011_p10`).** These are the feeder entities. Each child row carries `org_id` and a composite foreign key to its parent, so no row can point into another organization or intent (the P15-GAP-0016 lesson, applied from the start).

| Table | Feeder fields | Added for the controls |
|---|---|---|
| `publication_intent` | org_id, intervention_id, connection_id, target_id, canonical_payload_hash, status, version | action (only `add_work_note`), payload, credential_ref, connection_version, requested_by |
| `publication_approval` | intent_version, approved_by, expires_at, policy_version | payload_hash, target_id, credential_ref, connection_version (the binding); revoked_at/by/reason. One live approval per intent. |
| `dispatch_attempt` | intent_id, fence, stable_effect_key, state | approval_id (composite FK to the same intent), job_id, error_code, idempotency_key (unique per organization). Unique indexes allow at most one open attempt and one succeeded attempt per intent. |
| `reconciliation_receipt` | source_id, observed_digest, verified_at | attempt_id, method (acknowledgement, read_back, manual), outcome (verified, absent, mismatch), expected_digest, note, verified_by |
| `synthetic_publication_sink` | — | The synthetic target's store, keyed by effect key (idempotent by design) |

**API (`modules/publication.py`).** Exactly the feeder endpoints, plus a detail read:

* `GET`/`POST /publication/intents`
* `GET /publication/intents/{id}`
* `POST …/approvals`
* `POST …/revoke`
* `POST …/dispatch` (requires an `Idempotency-Key`)
* `GET …/attempts`
* `POST …/reconcile`

The controls:

* **Off by default.** `P15_PUBLICATION_ENABLED=1` is required. Every mutating entry point checks it, and so does the worker immediately before the write. Revocation stays available while disabled, because revoking can only stop a send.
* **Synthetic only.** A connection whose provider is not `scripted` is refused at creation, approval and dispatch (`LIVE_WRITE_NOT_AUTHORIZED`). The target must be a record already read through that connection.
* **Approval binding.** The approval is bound to:
  * the intent version;
  * the canonical payload hash and the target;
  * the credential identity and the connection version;
  * policy `publication-v1`;
  * an expiry of 1 to 72 hours.
* **Separation of duty.** The requester cannot approve, the approver cannot dispatch, and a manual reconciliation must come from an approver other than the requester.
* **Revalidation.** Every binding, plus the approver's and dispatcher's *current* authority, is checked at the request and again in the worker under the job fence, after `sending` is committed and before any external call.
* **Effect key.** `sha256(org, intent, payload hash)`. The target stores it, so a resend cannot create a second effect, and read-back proves what the target holds.
* **Outcomes are classified separately:**
  * an acknowledgement followed by a matching read-back is **succeeded**;
  * a refusal is a confirmed **failure** (nothing written);
  * a lost acknowledgement, a timeout, or a lease lost after `sending` is **unknown**.
* **Unknown is never retried.** The handler never raises after a send, so the job runner cannot replay it. Dispatch returns `RECONCILIATION_REQUIRED` until a read-back, or a recorded manual check, settles the result.
* **Fencing.** A worker whose fence is stale cannot finalize (`StaleFence`).
* **Audit.** Request, approval, revocation, each dispatch step and each reconciliation are audited with actor or job and outcome.

**Roles.** Operations managers hold `publication.read`, `publication.request` and `publication.approve`; auditors hold `publication.read`. All three are organization-level. Offering leads and leadership have no access. See P10-DEV-005 for the "distinct approver role" wording.

**UI.** Integration centre → Governed publications (`/publications`, `/publications/[id]`):

* the exact payload, with its hash, target, credential and effect key;
* approval status, expiry, revocations and their reasons;
* the execution log, including fences and reconciliation receipts;
* an unknown result shown as "Result unknown. This is not a success", in a red alert.

There is no generic source editor, and nothing is started from AI output. Forms are shown only to users who may use them.

## Acceptance coverage

| Check | Feeder expectation | Result |
|---|---|---|
| P10-S01 | Wrong account, target, actor or changed content: dispatch prevented | **PASS**: `test_s01_*` (2 tests) |
| P10-I01 | Acknowledgement dropped after the source accepts: unknown result, then read-back; no resend before authorized reconciliation | **PASS**: `test_i01_*` (3 tests) |
| P10-I02 | Race dispatchers and lose the lease: one authorized effective action; the stale worker cannot finalize | **PASS**: `test_i02_*` (2 tests) |
| P10-S02 | Approval revoked or feature disabled before send: durable attempt blocked without an external write | **PASS**: `test_s02_*` (3 tests) and `test_disabled_by_default_every_entry_point` |
| P10-U01 | Review approvals, attempt status and evidence with the synthetic adapter | **PASS**: journey 10/10, desktop and narrow, including a keyboard-only approval |

Details are in [`P10_ACCEPTANCE_LEDGER.csv`](P10_ACCEPTANCE_LEDGER.csv).

## Actual validation results

These are developer-executed results on synthetic data, not independent verification. They were run at the tested commit on a fresh database (`docs/evidence/p10/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`, with the flag on for the qualification stack).

| Check | Result | Evidence |
|---|---|---|
| Backend suite (cumulative) | **PASS**: 128/128 (P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9, P07 10, P08 12, P09 24, P10 13) | `backend-tests.txt` |
| Same suite with the flag set in the test environment (demo seed creates publications) | **PASS**: 128/128 | Re-run during development; the suite result is unchanged |
| Web typecheck / production build | **PASS** | `web-typecheck.txt`, `web-build.txt` |
| Fresh stack | **PASS**: `schema_revision 0011_p10` | `stack-start.txt` |
| Browser journey | **PASS**: 10 of 10 steps | `ui-journey.txt`, `screenshots/` (20 PNG) |
| Default (flag unset) stack | **PASS**: create, approve, dispatch and reconcile return 409 `PUBLICATION_DISABLED`; `enabled=false`; 0 intents and 0 sink rows; UI shows the disabled notice | `disabled-default/` |

The test log contains 4 `ResourceWarning: unclosed socket` occurrences. They come from the P09 loopback test sources and interpreter shutdown, and are already tracked under P15-GAP-0007. No P10 code opens sockets.

## Runtime and UI evidence

| Step | Persona and path | Result |
|---|---|---|
| `p10-list` | manager@demo /publications | PASS |
| `p10-request` | manager@demo: request; approve and send hidden for the requester | PASS |
| `p10-approve-keyboard` | manager2@demo: keyboard-only approval; send hidden for the approver | PASS |
| `p10-send-verified` | manager@demo: send, worker, read-back digest match | PASS |
| `p10-unknown` | manager@demo: lost acknowledgement shown as unknown, not success | PASS |
| `p10-reconcile` | manager@demo: read-back reconciliation, verified | PASS |
| `p10-auditor-readonly` | auditor@demo | PASS |
| `p10-lead-denied` / `p10-leadership-denied` | lead.identity@demo / leader@demo | PASS |
| `p10-other-org` | manager@other: sees no demo publications | PASS |
| `p10-disabled-list` (default stack) | manager@demo: disabled notice, no request form | PASS |

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p10/repomix-p10-103a25d.xml` |
| SHA-256 | `eae5dca5b514d124c71d8e89f740b4699b16a265fc355f483b60a0dcc79fd13f` |
| Source | Tested commit `103a25dcf1d1a7b4c9315d25b6b6f174b392a7bb` |
| Files packed | 328 · security scan clean |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Outstanding limitations

* **P10-L22 · synthetic target only.** No live adapter exists. A live adapter needs the outbound scenario accepted, and source capabilities S1 to S5 confirmed ([`P10_OUTBOUND_SCENARIO.md`](P10_OUTBOUND_SCENARIO.md)). Live external integration, write-back and protected actions remain unauthorized.
* **P10-L23 · deployment-level switch.** Enabling is an environment setting (`P15_PUBLICATION_ENABLED`), with no in-app control. The demo stack and tests set it explicitly; the default is off.
* **P10-DEV-005 · approver "distinct role".** The feeder says the approver "is a distinct role". No new role was added, because the approved role model is fixed and P15-GAP-0022 says no new role. Separation is enforced per person instead: requester ≠ approver ≠ dispatcher, the approver's authority is re-checked at send, and manual reconciliation is independent. Owner decision: accept, or authorize a dedicated approver role or capability grant.

## Requested reviewer disposition

1. Review P10 at tested commit `103a25dcf1d1a7b4c9315d25b6b6f174b392a7bb`.
2. Decide on the outbound scenario (action, target, content) and source semantics S1 to S5. Until then P10 stays disabled outside the synthetic qualification.
3. Disposition P10-DEV-005, P10-L22 and P10-L23.
4. The non-blocking UI/UX refinement proposal ([`P10_UX_REFINEMENT_PROPOSAL.md`](P10_UX_REFINEMENT_PROPOSAL.md)) needs a separate implementation approval. It is not part of P10 scope.
5. Merge: the PR for `p10-governed-automation` targets `main` and stays unmerged until P10 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All five feeder checks and the disabled-default check pass (developer-executed).
* **Phase gate:** awaiting the Product Lead's formal acceptance, and maintainer acceptance of the outbound scenario before anything is enabled. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* **P10-DEV-005**, **P10-L22**, **P10-L23**: disposition requested.
* **UI/UX gap firewall.** One new non-blocking gap, **P15-GAP-0023**: the target work item is typed as a number. Interventions have no stored link to source work items, so the UI cannot offer "the tickets behind this intervention". Recorded, not built.
* P15-GAP-0007 to 0022 are carried forward with their recorded dispositions.

## CONTINUITY

* After P10 is accepted and its baseline closed, the next phase is P11 · Enterprise Qualification, and only with explicit authorization.
* The prepared `p11-qualification` branch predates P10, and will be reconciled against the accepted P10 baseline before any submission.
* Live AI execution, live external integration, external write-back and protected external actions remain unauthorized.
