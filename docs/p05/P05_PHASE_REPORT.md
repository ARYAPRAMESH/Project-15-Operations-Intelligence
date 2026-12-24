# P05 · Management Decision Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P05 · Management Decision Centre |
| Phase post | [Discussion #6](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/6) |
| Authorization | P05 **AUTHORIZED** in the [P04 acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5#discussioncomment-20622724), following P04 baseline closure (completed: [`P04_BASELINE_CLOSURE.md`](../p04/P04_BASELINE_CLOSURE.md)) |
| Status | Reconciled against the accepted P04 baseline, implemented and validated offline. **Submitted for review.** |
| Branch / base | `p05-management-decisions` → base `main` (accepted P04 baseline `eb2e59f`) |
| **Tested commit** | `6d279f6fd6557c8987eebf4668b9c571389ca055` (see `docs/evidence/p05/TESTED_COMMIT`): the reconciliation merge of the accepted baseline (`50c42c2`, with the authorization carry-forward) followed by the decision-page evidence context. It supersedes the prepared commit `d16aa0d`. |
| Repomix | `docs/evidence/p05/repomix-p05-6d279f6.xml` · SHA-256 `7da11474fa9640c1e09dbc045c9ad7f629539d900760cdf77c23083882479711` (201 files, security check clean) |
| Migration head | `0006_p05` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p05-management-decisions` · `6d279f6fd6557c8987eebf4668b9c571389ca055` (`docs/evidence/p05/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P05_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P05 branch was based on the pre-acceptance P04 commit `e7f6887`. P04 then changed during reconciliation (authorization, historical-attribution and fencing carry-forward, P04-FIND-001), so the accepted baseline **differs** from the base P05 was built on. The submitted P04 Repomix was first verified (regenerated from `9ef06a6` with the identical SHA-256 `36423f1d…472e`), PR #5 was merged as `3ab38ef`, and the closure record was merged as `eb2e59f` ([`P04_BASELINE_CLOSURE.md`](../p04/P04_BASELINE_CLOSURE.md)).
* **Merge.** The accepted baseline `eb2e59f` was merged into P05. Two conflicts were resolved by keeping both sides:
  * `investigation.py`: P05 moved finding review into `apply_review` so that acceptance places the finding in the decision inbox. That function keeps P04's `findings.review` check for the finding's offering.
  * `navigation.ts`: the P05 entries are kept, and the AI provider status entry keeps P04's organization-level flag.
* **Accepted controls carried forward:**
  * capability-and-scope authorization (P01-FIND-001/002);
  * bounded parsing and fenced worker denial (P02-FIND-001/002);
  * historical attribution at the cut-off (P02-FIND-003, P03-FIND-001, P04-FIND-001);
  * the capability-scoped, read-only investigation layer (P04).
  * All earlier tests run unchanged in the cumulative suite. P05 adds no background job, so no new fencing surface.
* **Accepted limitations carried forward, not passed:** P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7, P04-L8, P04-L9.

## Authorization carry-forward to decisions and interventions

As the P04 acceptance directs, capability-specific authorization applies to decision visibility and management actions. `backend/app/modules/decisions.py` was reviewed endpoint by endpoint:

| P05 area | Before (prepared P05 on the accepted baseline) | Now |
|---|---|---|
| Decision inbox, decision context, recent decisions | Any `decisions.make` grant, with visibility from the union of all grants. An organization-level grant without decision capabilities plus `decisions.make` on one offering exposed every offering's findings for decision | Only findings of offerings where the caller holds `decisions.make` |
| Recording a decision | Any `decisions.make` grant, for any visible finding | `decisions.make` **for the finding's offering** (404 otherwise; the finding's decision state is unchanged) |
| Delegates and intervention owners | Required the capability anywhere plus visibility of the offering through any grant | Must hold `decisions.make` (delegate) or `interventions.read` (owner) **for the offering**. The eligible lists in the decision context follow the same rule |
| Intervention list, escalations and detail | Scoped by the union of all grants | Scoped by the offerings where the caller holds `interventions.read` or `interventions.manage` |
| Status changes and reassignment | `interventions.update` or `interventions.manage` held anywhere | `interventions.update` / `interventions.manage` **for the intervention's offering**, and reassignment needs `interventions.manage` for it. The allowed transitions and `can_assign` shown in the detail follow the same rule |

**Confirmed by execution.** The new `tests/test_p05_authz_scope.py` (3 tests) was run on the merged code before the carry-forward, and **all 3 failed** (`docs/evidence/p05/authz-carry-forward/before-uncorrected-merge.txt`). For example, an out-of-scope finding appeared in the inbox, a delegate holding `decisions.make` only for another offering was listed as eligible, and an out-of-scope intervention was listed. All 3 pass on `50c42c2` and on the tested commit `6d279f6`. The existing P05 tests (F01, I01, S01, F02, stale revision, revise) pass unchanged.

**No change** to API fields, the decision or intervention rules, the schema, metrics or any write path. AI findings still become decisions only through an explicit, accountable human decision on an accepted finding revision.

## Product Lead P04 directions applied

The P04 acceptance ([review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5#discussioncomment-20622724)) gave directions for P05. Each one is mapped below to where it is handled:

| Direction | Where it is handled |
|---|---|
| Verified facts, AI findings and human decisions stay distinct | The decision page shows three separate steps (AI-drafted finding, human finding review, management decision). An **Evidence context** card shows the verified, deterministic metrics, labelled as such, separately from the AI-drafted text |
| Traceability between decisions and supporting investigation evidence | Each decision binds to `(finding_id, finding_revision)`. The decision page links to the full finding and its evidence and to the investigation run. Each intervention links to its decision and finding revision |
| Preserve finding revision, policy version and historical context | Decision history names the revision each decision applied to. The Evidence context card shows the investigation's data cut-off and measurement policy version, and the metrics as of that cut-off. A stale approval gets `409 STALE_REVISION` |
| Capability-specific authorization for decision visibility and management actions | [Authorization carry-forward](#authorization-carry-forward-to-decisions-and-interventions): `decisions.make` and the intervention capabilities apply per offering (P05-AUTHZ) |
| Human accountability, decision history and audit | Every decision needs a reason and is recorded with its actor. Decision, work and audit commit in one transaction. The intervention trail is append-only (trigger), and terminal states are immutable |
| AI findings never become approved decisions automatically | Only a human-accepted finding reaches the inbox, and only an explicit manager decision creates work (P05-F01, P05-I01) |
| AI recommendations are not authorization for external action; read-only toward source systems; no write-back | Approval creates an **internal** intervention only. No P05 code calls an external system |
| Fixture validation is not live model reasoning quality (P04-L9) | Where a decision rests on an offline-fixture investigation, the decision page says so: "offline fixture: shows the guardrails and evidence contract, not live model reasoning" |
| `start_offerings` documented and covered; no broader API change | Compatibility confirmed in [`P04_BASELINE_CLOSURE.md`](../p04/P04_BASELINE_CLOSURE.md). P05 adds no API field. The Evidence context reads the existing investigation endpoint |
| Progressive UI/UX: findings vs decisions, status and ownership, uncertainty, empty and error states, responsiveness | Provenance strip, Evidence context, state badges with owner and delegate, uncertainty shown with the finding. Inbox, interventions and escalations have empty states and a stale-update prompt. Pages are captured at 1440 px and 390 px |

## Implementation summary

* **Decisions bind to an exact finding revision.**
  * Managers dispose of *accepted* findings by approving, revising, rejecting, delegating or deferring.
  * `decision` stores `(finding_id, finding_revision)` through a composite FK to `finding_revision`.
  * Each request needs `expected_revision`, a reason and an `Idempotency-Key`; a replay returns the original decision.
  * The decision, its resulting work, the finding's decision state and the audit event commit in one transaction under a row lock.
* **A stale approval cannot advance a revised finding.** "Revise" sends the finding back to `needs_evidence`. Re-acceptance creates a new revision and returns the finding to the inbox, and an approval against the old revision gets `409 STALE_REVISION`.
* **Approval creates exactly one intervention.** `intervention.decision_id` is UNIQUE. Each intervention has a responsible team, an optional named owner, a due date, an outcome review date (≥ due), a status and a version.
* **Recipients must be valid.**
  * A delegate must be an active member of the same organization whose *current* grants confer `decisions.make` **for the offering**.
  * An owner must have `interventions.read` for the offering.
  * A delegated decision can only be made by the delegate.
* **Intervention state machine:** planned → in_progress → completed. Blocked, escalated and cancelled are side states.
  * Every change needs a reason and `expected_version`.
  * A blocker text is kept while the intervention is blocked.
  * Offering leads can start, block and complete work. Only managers escalate, cancel or reassign.
* **Terminal-state integrity (Product Lead decision).** Completed and cancelled are terminal: the API returns `409 TERMINAL_STATE`, and a database trigger rejects any update to a terminal intervention. `intervention_transition` is append-only (trigger). There is no reopen path.
* **No outbound action.** Nothing writes to source systems; P10 stays disabled.
* **API:**
  * Decisions: `GET /decisions/inbox`, `GET /findings/{id}/decision-context`, `POST /findings/{id}/decisions`.
  * Interventions: `GET /interventions`, `GET /interventions/escalations`, `GET /interventions/{id}`, `POST /interventions/{id}/transitions`, `POST /interventions/{id}/assignment`.
* **UI:**
  * **Decision inbox**: KPIs, findings to decide and a timeline of recent decisions.
  * **Finding decision panel**: an **Evidence context** card (data cut-off, policy version, verified deterministic SLA compliance and reassignment rate with insufficient samples shown as n/a, the investigation link, and the offline-fixture disclaimer); a three-step provenance strip that separates the AI-drafted finding, the human finding review (accepted at revision *n*) and the accountable management decision; the reviewed content and its revision, an "Approve and assign" form, other decisions with eligible delegates only, and decision history by revision.
  * **Interventions**: KPIs, a stacked status-distribution bar and status tabs.
  * **Intervention detail**: lifecycle stepper graphic, ownership and dates, append-only history, role-aware status actions, reassignment, a terminal read-only banner, and a **stale-update prompt** that shows that the change was not applied, alongside the refreshed state.
  * **Escalations and blockers** view.
  * **Bounded presentation refinement** (no API, rule or permission change): the intervention page's outcome card states only the recorded outcome review date. It no longer refers to a future-phase (P06) measurement plan.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P05-F01 approve and assign a valid owner and review date | `test_f01_*`: exactly one intervention and one `decision.approve` audit, linked to revision 2; an idempotent replay returns the same intervention; access is scoped (lead of another offering and other org get 404). Browser: `p05-approve` | **PASS** |
| P05-I01 simultaneous approvals from the same version | `test_i01_*`: two managers approve concurrently, giving one 201 and one 409, with exactly one decision and one intervention | **PASS** |
| P05-S01 out-of-scope delegation and expired authority | `test_s01_*`: delegation to an out-of-scope lead, another org's manager, an unknown subject or oneself → `422 INVALID_RECIPIENT`; an out-of-scope owner → 422; a lead deciding → 403; the other org → 404; another manager deciding a delegated finding → 409; a delegate whose grant is revoked is denied. Finding state and decision count are unchanged in every case | **PASS** |
| P05-F02 block, escalate and cancel with a reason; terminal stays immutable | `test_f02_*`: a reason is required; illegal transitions → 409; a lead cannot escalate (403); a stale version → 409; after cancellation, transitions and reassignment → `TERMINAL_STATE`; direct SQL updates and deletes are rejected by triggers; the full trail is visible to the auditor. Browser: `p05-escalate`, `p05-cancel-terminal` | **PASS** |
| P05-U01 stale concurrent update in the browser | `p05-stale-concurrent`: while the manager's page is open, a second manager blocks the intervention through the API. The manager's escalation is refused with a "Your change was not applied" prompt, and the page shows the current state (Blocked, v3, Taylor Brooks's reason) | **PASS** |
| P05-AUTHZ capability-scoped decisions, recipients and interventions | `test_inbox_context_and_decision_follow_decisions_make_scope`, `test_delegates_and_owners_need_the_capability_for_the_offering`, `test_interventions_follow_capability_scope`: 404 outside `decisions.make` scope for the inbox, context and decision (state unchanged); delegate and owner with the capability only on another offering → 422 and not listed; out-of-scope intervention not listed, 404 for detail, transition and reassignment (status, version and owner unchanged) | **PASS** |
| Regression | P00–P04 suites passing unchanged on the merged code | **PASS** |

Totals: backend **60/60 tests OK** (P00 2, P01 14, P02 18, P03 7, P04 10, P05 9: decisions 6 + carry-forward 3), web typecheck and production build OK, UI journey **10/10 PASS** at 1440 px and 390 px.

## Outstanding limitations

Proposed for reviewer disposition (recorded OPEN in the gap register; not represented as accepted):

* **P05-L10** · Deferred findings reappear as actionable in the inbox after their date; there is no notification channel.
* **P05-L11** · A finding delegated to a manager who later loses `decisions.make` for its offering stays delegated. The former delegate is denied, and other managers get `409 DELEGATED_ELSEWHERE`, so no one can decide it until authority is restored. No re-delegation or recall rule is in the approved P05 scope, so none was invented.

Disclosed, not limitations:

* The `intervention.measure_plan_id` column (nullable, unused in P05) was prepared in the P05 migration for the later improvement module. No P05 code reads or writes it, and no P06 behaviour is implemented.
* Synthetic personas `manager2@demo` and `lead.developer@demo` were added for delegation and ownership scenarios.

Carried forward and still open: P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7, P04-L8, P04-L9.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P05 · tested 2026-12-22 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p05-management-decisions` |
| Predecessor commit | `eb2e59f435ce09bfee1b50ed876000bd4761d562` (accepted P04 main `3ab38ef` plus its closure record) |
| Current tested commit | `6d279f6fd6557c8987eebf4668b9c571389ca055` |
| Business requirements covered | BR-013, BR-014 |
| Parent validations | VA-07 |
| Result ledger | [`docs/p05/P05_ACCEPTANCE_LEDGER.csv`](P05_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Reopening cancelled or closed interventions (out of approved scope); terminal-state integrity preserved. |
| Open decisions | Disposition of P05-L10 and P05-L11. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 24 source and documentation paths changed between the accepted baseline `eb2e59f` and `6d279f6` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 3
* `backend/migrations/versions`: 1
* `backend/tests`: 2
* `docs/gap-analysis`: 1
* `docs/p05`: 2
* `docs/tracker`: 1
* `scripts/ui`: 1
* `scripts/ui/specs`: 1
* `web/app`: 1
* `web/app/(app)`: 5
* `web/app/_components`: 3
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `6d279f6fd6557c8987eebf4668b9c571389ca055` on a fresh database with synthetic data (`docs/evidence/p05/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`). They are developer-executed.

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 60 tests in 8.326 s | `docs/evidence/p05/backend-tests.txt` |
| Carry-forward reproduction before correction | 3 of 3 failed on the merged, uncorrected code | `docs/evidence/p05/authz-carry-forward/before-uncorrected-merge.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p05/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p05/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0006_p05"}` | `docs/evidence/p05/stack-start.txt` |
| Browser journey | **PASS**: 10 of 10 steps | `docs/evidence/p05/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p05-inbox` | manager@demo /decisions | PASS |
| `p05-approve` | manager@demo /decisions | PASS |
| `p05-start-work-as-lead` | lead.developer@demo /interventions?status=planned | PASS |
| `p05-stale-concurrent` | manager@demo /interventions?status=in_progress | PASS |
| `p05-escalate` | manager@demo /interventions/escalations | PASS |
| `p05-cancel-terminal` | manager@demo /interventions?status=escalated | PASS |
| `p05-delegate` | manager@demo /decisions | PASS |
| `p05-interventions` | manager@demo /interventions | PASS |
| `p05-auditor` | auditor@demo /interventions | PASS |
| `p05-other-org` | manager@other /interventions | PASS |

**Screenshots** (`docs/evidence/p05/screenshots/`, 20 files): `p05-approve-desktop.png`, `p05-approve-narrow.png`, `p05-auditor-desktop.png`, `p05-auditor-narrow.png`, `p05-cancel-terminal-desktop.png`, `p05-cancel-terminal-narrow.png`, `p05-delegate-desktop.png`, `p05-delegate-narrow.png`, `p05-escalate-desktop.png`, `p05-escalate-narrow.png`, `p05-inbox-desktop.png`, `p05-inbox-narrow.png`, `p05-interventions-desktop.png`, `p05-interventions-narrow.png`, `p05-other-org-desktop.png`, `p05-other-org-narrow.png`, `p05-stale-concurrent-desktop.png`, `p05-stale-concurrent-narrow.png`, `p05-start-work-as-lead-desktop.png`, `p05-start-work-as-lead-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p05/repomix-p05-6d279f6.xml` |
| SHA-256 | `7da11474fa9640c1e09dbc045c9ad7f629539d900760cdf77c23083882479711` (`repomix-p05-6d279f6.xml.sha256`) |
| Source | Tested commit `6d279f6fd6557c8987eebf4668b9c571389ca055` (clean worktree) |
| Files packed | 201 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

The prepared Repomix `repomix-p05-d16aa0d.xml` (`a59233c2…f185`) stays in history.

## Requested reviewer disposition

* **Phase acceptance:** please review P05 at tested commit `6d279f6fd6557c8987eebf4668b9c571389ca055` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm whether P05-L10 and P05-L11 are acceptable as recorded (non-blocking), or whether a re-delegation/recall rule for P05-L11 should be authorized.
* **Merge:** the PR for `p05-management-decisions` targets `main` and stays unmerged until P05 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* No new current-phase defect. The authorization carry-forward is an accepted-control application recorded as P05-AUTHZ in the ledger (the same class as P01-FIND-001), reproduced before correction and validated.
* **P05-L10**, **P05-L11** · Proposed limitations, OPEN, awaiting reviewer disposition.
* Retained: P15-GAP-0001..0006 (final-stage review); P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7, P04-L8, P04-L9 (OPEN).

## CONTINUITY

Next is P06 · Continuous Improvement Centre, after formal P05 acceptance. P10 remains unauthorized, live AI provider execution remains unauthorized, and external write-back stays disabled.
