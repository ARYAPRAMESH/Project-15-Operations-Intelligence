# P06 · Continuous Improvement Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P06 · Continuous Improvement Centre |
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P05 acceptance** (stacked branch). |
| Branch / base | `p06-improvement-tracking` → base `p05-management-decisions` |
| **Tested commit** | `977fde03ab6467b39544dd8f9aeddc81a8de3ba2` |
| Repomix | `docs/evidence/p06/repomix-p06-977fde0.xml` · SHA-256 `d2ee9b4c30c24a8228234d7d8a55ad9fac9ad0da11c88cade6da5dfb3ea9776a` (181 files, security check clean) |
| Migration head | `0007_p06` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p06-improvement-tracking` · `977fde03ab6467b39544dd8f9aeddc81a8de3ba2` (`docs/evidence/p06/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P06_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Implementation summary

* **Configurable outcome measurement (Product Lead decision).** The synthetic measurement policy now carries these keys:
  * `outcome_before_days` / `outcome_after_days`: follow-up windows.
  * `outcome_min_sample`.
  * Evidence eligibility: `outcome_eligible_priorities`, `outcome_require_event_coverage` and `outcome_min_coverage_share`.
  * Validity: `outcome_max_mix_shift` and `outcome_min_effect`.
  * Recurrence settings: `recurrence_window_days` and `recurrence_min_members`.
  * They are versioned through the existing P03 policy workflow.
* **Recurring issues.**
  * Records are grouped when their normalized title signature (versioned `title-v1`) repeats within an offering and record type, with at least the minimum number of records in the window.
  * Members are stored with a reason and a weight.
  * Each group has an evidence view with a weekly occurrence chart.
  * Managers can refresh the groups.
* **Improvements** link one P05 intervention (unique) and optionally a recurring issue in the same offering.
  * Creating one **freezes a baseline plan**: metric (reassignment rate or SLA breach rate), policy id and version, a full snapshot of the criteria, the change date and the windows.
  * The plan is immutable (trigger). The comparison always recomputes as of the original follow-up cut-off under the frozen criteria, so later policy versions do not change it. The UI shows whether the current policy still matches.
* **The comparison is observational and never causal.** Both windows show the numerator, the eligible denominator, exclusions by reason, event-coverage share and the priority mix.
  * **Inconclusive** is reported, with reasons, when any of these hold:
    * the follow-up window is incomplete;
    * a sample is below the minimum;
    * event coverage is below the threshold;
    * the priority mix shifted beyond the limit.
  * Otherwise the result is improved, no material change or worsened, using the minimum-effect threshold.
  * A fixed causality disclaimer is shown and stored with every outcome.
* **Outcomes.** `POST /interventions/{id}/outcomes`:
  * is allowed only after the intervention is **completed**, which keeps execution separate from effect;
  * is idempotent through `Idempotency-Key`;
  * a correction (`corrects_revision`, with a note) supersedes the previous revision;
  * a partial unique index guarantees **one effective result** per plan;
  * a trigger makes outcome content immutable.
* **Publication** requires `outcomes.approve` (operations managers) through `POST /improvements/{id}/outcomes/{rev}/approve`, and applies only to the current submitted revision.
* **Knowledge gaps** record an observed failure and an owner team, linked to the improvement and its recurring issue.
* **UI:**
  * **Recurring issues**: KPIs, a ranked bar list and a table.
  * **Recurring issue detail**: weekly chart, member evidence, knowledge gaps and linked improvements.
  * **Improvement register**: separate *Work* and *Measured effect* columns, plus the track-an-intervention form.
  * **Improvement detail**: "1 · Work done?" next to "2 · Did the measure change?", the causality notice, a before/after bar chart, denominators, priority-mix bars, limitations, the frozen plan, outcome revisions with correction and approval, and knowledge gaps.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P06-F01 4/10 vs 2/10 transfers | `test_f01_*`: 4/10 = 0.40 and 2/10 = 0.20 reconcile, with delta −0.20 → improved and the causality text present. Seeded demo: 16/39 (41.0%) → 16/46 (34.8%), rendered and checked in `p06-measured` | **PASS** |
| P06-F02 removed after-window coverage or shifted severity mix | `test_f02_*`: 5 after-window records without coverage are excluded and counted → `incomplete_event_coverage` → inconclusive; a 50-point priority-mix shift → `case_mix_shift` → inconclusive; samples below the minimum and incomplete follow-up are also inconclusive. Browser: `p06-inconclusive` | **PASS** |
| P06-I01 retry and later correction | `test_i01_*`: an outcome before completion → `NOT_COMPLETED`; a retry with the same key replays revision 1; a second submission without a correction → `OUTCOME_EXISTS`; a correction creates r2 superseding r1; a stale correction → `STALE_REVISION`; exactly one effective row; database triggers block edits to the outcome content and the plan. Browser: `p06-correct-outcome` | **PASS** |
| P06-S01 approval without authority | `test_s01_*`: an in-scope lead can read but gets 403 on approve and correct; another org gets 404; an out-of-scope lead gets 404 on the detail and the comparison and sees nothing in the list; outcomes are unchanged afterwards; an authorized manager then approves | **PASS** |
| P06-U01 completion and effect are separate | `test_u01_*` and browser `p06-register` / `p06-measured` / `p06-inconclusive`: Completed + Improved (approved) and In progress + Not measured (inconclusive preview) appear as distinct states. Frozen comparison: after a new policy version (min sample 500), the comparison is identical and flagged "current version differs" | **PASS** |
| Regression | P00–P05 suites passing | **PASS** |

Totals: backend **38/38 tests OK**, web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Outstanding limitations

* The recurrence signature uses normalized titles only (`title-v1`). Semantic clustering is a future signature version.
* The seeded measured improvement uses a retrospective change date (cut-off − 28 days) so the synthetic data covers a complete follow-up window. This is stated in the seed.
* Knowledge-gap status changes (open → addressed) are not yet exposed in the UI.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P06 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p06-improvement-tracking` |
| Predecessor commit | `d16aa0d5f93651eed32240117e796fd40f1c3291` (P05 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `977fde03ab6467b39544dd8f9aeddc81a8de3ba2` |
| Business requirements covered | BR-015, BR-016 |
| Parent validations | VA-08 |
| Result ledger | [`docs/p06/P06_ACCEPTANCE_LEDGER.csv`](P06_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | No defaults presented as approved production thresholds; windows, sample sizes and eligibility are policy configuration. |
| Open decisions | Approved production measurement thresholds. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 14 source and documentation paths changed between the predecessor tested commit `d16aa0d` and `977fde0` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 1
* `docs/p05`: 1
* `scripts/ui/specs`: 1
* `web/app/(app)`: 4
* `web/app/_components`: 1
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `977fde03ab6467b39544dd8f9aeddc81a8de3ba2` on a fresh database with synthetic data (`docs/evidence/p06/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 38 tests in 6.933 s | `docs/evidence/p06/backend-tests.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p06/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p06/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0007_p06"}` | `docs/evidence/p06/stack-start.txt` |
| Browser journey | **PASS**: 9 of 9 steps | `docs/evidence/p06/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p06-recurrences` | manager@demo /improvement | PASS |
| `p06-recurrence-evidence` | manager@demo /improvement | PASS |
| `p06-register` | manager@demo /improvements | PASS |
| `p06-measured` | manager@demo /improvements | PASS |
| `p06-inconclusive` | manager@demo /improvements | PASS |
| `p06-correct-outcome` | manager@demo /improvements | PASS |
| `p06-approve` | manager2@demo /improvements | PASS |
| `p06-lead-readonly` | lead.identity@demo /improvements | PASS |
| `p06-other-org` | manager@other /improvement | PASS |

**Screenshots** (`docs/evidence/p06/screenshots/`, 18 files): `p06-approve-desktop.png`, `p06-approve-narrow.png`, `p06-correct-outcome-desktop.png`, `p06-correct-outcome-narrow.png`, `p06-inconclusive-desktop.png`, `p06-inconclusive-narrow.png`, `p06-lead-readonly-desktop.png`, `p06-lead-readonly-narrow.png`, `p06-measured-desktop.png`, `p06-measured-narrow.png`, `p06-other-org-desktop.png`, `p06-other-org-narrow.png`, `p06-recurrence-evidence-desktop.png`, `p06-recurrence-evidence-narrow.png`, `p06-recurrences-desktop.png`, `p06-recurrences-narrow.png`, `p06-register-desktop.png`, `p06-register-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p06/repomix-p06-977fde0.xml` |
| SHA-256 | `d2ee9b4c30c24a8228234d7d8a55ad9fac9ad0da11c88cade6da5dfb3ea9776a` (`repomix-p06-977fde0.xml.sha256`) |
| Source | Tested commit `977fde03ab6467b39544dd8f9aeddc81a8de3ba2` |
| Files packed | 181 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P06 at tested commit `977fde03ab6467b39544dd8f9aeddc81a8de3ba2` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p06-improvement-tracking` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

NO_NEW_NONBLOCKING_GAPS. No functional, security or data-integrity defects are open for this phase.

## CONTINUITY

next is P07 (stacked branch `p07-workforce-intelligence`).
