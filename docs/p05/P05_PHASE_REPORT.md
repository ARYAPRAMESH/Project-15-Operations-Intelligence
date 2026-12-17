# P05 · Management Decision Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P05 · Management Decision Centre |
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P04 acceptance** (stacked branch). |
| Branch / base | `p05-management-decisions` → base `p04-agentic-investigation` |
| **Tested commit** | `d16aa0d5f93651eed32240117e796fd40f1c3291` |
| Repomix | `docs/evidence/p05/repomix-p05-d16aa0d.xml` · SHA-256 `a59233c258087939218348ee959bafaa2f9ef9c6d88dddb901eb73954bc0f185` (164 files, security check clean) |
| Migration head | `0006_p05` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p05-management-decisions` · `d16aa0d5f93651eed32240117e796fd40f1c3291` (`docs/evidence/p05/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P05_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Implementation summary

* **Decisions bind to an exact finding revision.**
  * Managers dispose of *accepted* findings by approving, revising, rejecting, delegating or deferring.
  * `decision` stores `(finding_id, finding_revision)` through a composite FK to `finding_revision`.
  * Each request needs `expected_revision`, a reason and an `Idempotency-Key`; a replay returns the original decision.
  * The decision, its resulting work, the finding's decision state and the audit event commit in one transaction under a row lock.
* **A stale approval cannot advance a revised finding.** "Revise" sends the finding back to `needs_evidence`. Re-acceptance creates a new revision and returns the finding to the inbox, and an approval against the old revision gets `409 STALE_REVISION`.
* **Approval creates exactly one intervention.** `intervention.decision_id` is UNIQUE. Each intervention has a responsible team, an optional named owner, a due date, an outcome review date (≥ due), a status and a version.
* **Recipients must be valid.**
  * A delegate must be an active member of the same organization whose *current* grants include `decisions.make` and cover the offering.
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
  * **Finding decision panel**: the reviewed content and its revision, an "Approve and assign" form, other decisions with eligible delegates only, and decision history by revision.
  * **Interventions**: KPIs, a stacked status-distribution bar and status tabs.
  * **Intervention detail**: lifecycle stepper graphic, ownership and dates, append-only history, role-aware status actions, reassignment, a terminal read-only banner, and a **stale-update prompt** that shows that the change was not applied, alongside the refreshed state.
  * **Escalations and blockers** view.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P05-F01 approve and assign a valid owner and review date | `test_f01_*`: exactly one intervention and one `decision.approve` audit, linked to revision 2; an idempotent replay returns the same intervention; access is scoped (lead of another offering and other org get 404). Browser: `p05-approve` | **PASS** |
| P05-I01 simultaneous approvals from the same version | `test_i01_*`: two managers approve concurrently, giving one 201 and one 409, with exactly one decision and one intervention | **PASS** |
| P05-S01 out-of-scope delegation and expired authority | `test_s01_*`: delegation to an out-of-scope lead, another org's manager, an unknown subject or oneself → `422 INVALID_RECIPIENT`; an out-of-scope owner → 422; a lead deciding → 403; the other org → 404; another manager deciding a delegated finding → 409; a delegate whose grant is revoked is denied. Finding state and decision count are unchanged in every case | **PASS** |
| P05-F02 block, escalate and cancel with a reason; terminal stays immutable | `test_f02_*`: a reason is required; illegal transitions → 409; a lead cannot escalate (403); a stale version → 409; after cancellation, transitions and reassignment → `TERMINAL_STATE`; direct SQL updates and deletes are rejected by triggers; the full trail is visible to the auditor. Browser: `p05-escalate`, `p05-cancel-terminal` | **PASS** |
| P05-U01 stale concurrent update in the browser | `p05-stale-concurrent`: while the manager's page is open, a second manager blocks the intervention through the API. The manager's escalation is refused with a "Your change was not applied" prompt, and the page shows the current state (Blocked, v3, Taylor Brooks's reason) | **PASS** |
| Regression | P00–P04 suites passing | **PASS** |

Totals: backend **32/32 tests OK**, web typecheck and production build OK, UI journey **10/10 PASS** at 1440 px and 390 px.

## Outstanding limitations

* An intervention's measurement plan (`measure_plan_id`) is filled in P06.
* Deferred findings reappear as actionable in the inbox after their date; there is no notification channel.
* Synthetic personas `manager2@demo` and `lead.developer@demo` were added for delegation and ownership scenarios.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P05 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p05-management-decisions` |
| Predecessor commit | `08c10f414267040e5d456f1d94d9d6e75cd3453b` (P04 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `d16aa0d5f93651eed32240117e796fd40f1c3291` |
| Business requirements covered | BR-013, BR-014 |
| Parent validations | VA-07 |
| Result ledger | [`docs/p05/P05_ACCEPTANCE_LEDGER.csv`](P05_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Reopening cancelled or closed interventions (out of approved scope); terminal-state integrity preserved. |
| Open decisions | None. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 19 source and documentation paths changed between the predecessor tested commit `08c10f4` and `d16aa0d` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 3
* `backend/migrations/versions`: 1
* `backend/tests`: 1
* `docs/p04`: 1
* `scripts/ui`: 1
* `scripts/ui/specs`: 1
* `web/app/(app)`: 5
* `web/app/_components`: 3
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `d16aa0d5f93651eed32240117e796fd40f1c3291` on a fresh database with synthetic data (`docs/evidence/p05/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 32 tests in 6.181 s | `docs/evidence/p05/backend-tests.txt` |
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
| File | `docs/evidence/p05/repomix-p05-d16aa0d.xml` |
| SHA-256 | `a59233c258087939218348ee959bafaa2f9ef9c6d88dddb901eb73954bc0f185` (`repomix-p05-d16aa0d.xml.sha256`) |
| Source | Tested commit `d16aa0d5f93651eed32240117e796fd40f1c3291` |
| Files packed | 164 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P05 at tested commit `d16aa0d5f93651eed32240117e796fd40f1c3291` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p05-management-decisions` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

NO_NEW_NONBLOCKING_GAPS. No functional, security or data-integrity defects are open for this phase.

## CONTINUITY

next is P06 (stacked branch `p06-improvement-tracking`).
