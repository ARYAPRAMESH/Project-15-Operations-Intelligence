# P05 · Management Decision Centre · Phase report

| Field | Value |
|---|---|
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P04 acceptance** (stacked branch). |
| Branch / base | `p05-management-decisions` → base `p04-agentic-investigation` |
| **Tested commit** | `d16aa0d5f93651eed32240117e796fd40f1c3291` |
| Repomix | `docs/evidence/p05/repomix-p05-d16aa0d.xml` · SHA-256 `a59233c258087939218348ee959bafaa2f9ef9c6d88dddb901eb73954bc0f185` (164 files, security check clean) |
| Migration head | `0006_p05` |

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

## Limitations

* An intervention's measurement plan (`measure_plan_id`) is filled in P06.
* Deferred findings reappear as actionable in the inbox after their date; there is no notification channel.
* Synthetic personas `manager2@demo` and `lead.developer@demo` were added for delegation and ownership scenarios.

**GAP-ANALYSIS RECORDS:** NO_NEW_NONBLOCKING_GAPS.
**CONTINUITY:** next is P06 (stacked branch `p06-improvement-tracking`).
