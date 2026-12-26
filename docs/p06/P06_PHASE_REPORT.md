# P06 · Continuous Improvement Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P06 · Continuous Improvement Centre |
| Phase post | [Discussion #7](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/7) |
| Authorization | P06 **AUTHORIZED** in the [P05 acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/6#discussioncomment-20623732), following P05 baseline closure (completed: [`P05_BASELINE_CLOSURE.md`](../p05/P05_BASELINE_CLOSURE.md)) |
| Status | Reconciled against the accepted P05 baseline, implemented and validated offline. **Submitted for review.** |
| Branch / base | `p06-improvement-tracking` → base `main` (accepted P05 baseline `4734c03`) |
| **Tested commit** | `e52ab620dd69420cc3824ebb85e8c636ea1ec9f3` (see `docs/evidence/p06/TESTED_COMMIT`): the reconciliation merge with the authorization and historical-attribution carry-forward (`240950f`) followed by a display fix that shows an empty window's priority mix as missing, not zero. It supersedes the prepared commit `977fde0`. |
| Repomix | `docs/evidence/p06/repomix-p06-e52ab62.xml` · SHA-256 `2c44750f3413426be1af0196cd5b26765f6d67e32de79eb93b2b051d08d43732` (223 files, security check clean) |
| Migration head | `0007_p06` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p06-improvement-tracking` · `e52ab620dd69420cc3824ebb85e8c636ea1ec9f3` (`docs/evidence/p06/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P06_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P06 branch was based on the pre-acceptance P05 commit `d16aa0d`. P05 then changed during reconciliation (authorization carry-forward and the decision-page evidence context), so the accepted baseline **differs** from the base P06 was built on.
  * The submitted P05 Repomix was first verified: regenerated from `6d279f6` with the identical SHA-256 `7da11474…9711`.
  * PR #6 was merged as `9b7c8e3`, and the closure record was merged as `4734c03` ([`P05_BASELINE_CLOSURE.md`](../p05/P05_BASELINE_CLOSURE.md)).
* **Merge.** The accepted baseline `4734c03` was merged into P06. Git merged it without conflicts. The P06 code depends on accepted P03 functions (`load_facts`, `load_policy`, `clock`, `covered`), which keep their accepted as-of-cut-off attribution.
* **Accepted controls carried forward:**
  * capability-and-scope authorization (P01-FIND-001/002 through P05-AUTHZ);
  * bounded parsing and fenced worker denial (P02-FIND-001/002);
  * historical attribution at the cut-off (P02-FIND-003, P03-FIND-001, P04-FIND-001);
  * the read-only agentic layer (P04);
  * decision accountability and intervention lifecycle integrity (P05).
  * P06 adds no background job.
* **Accepted limitations carried forward, not passed:** P00-L1 through P05-L11.

## Authorization and historical-attribution carry-forward

`backend/app/modules/improvement.py` was reviewed endpoint by endpoint:

| P06 area | Before (prepared P06 on the accepted baseline) | Now |
|---|---|---|
| Recurrences, recurrence evidence, improvements, detail, comparison | `improvement.read` held anywhere, with visibility from the union of all grants. An organization-level grant without improvement capabilities plus `improvement.read` on one offering exposed every offering's improvements and recurring issues | Only offerings where the caller holds `improvement.read` |
| Tracking an intervention, knowledge gaps, outcome submission and correction | `improvement.manage` held anywhere | `improvement.manage` **for the offering** (404 otherwise). The intervention candidates list follows the same scope. An outcome `Idempotency-Key` replays only for the same intervention (409 otherwise) |
| Outcome approval (P06-S01) | `outcomes.approve` held anywhere | `outcomes.approve` **for the improvement's offering**. `can_manage` and `can_approve` in the detail follow the same rule |
| Recurrence refresh | Any `improvement.manage` grant, including an offering-scoped one, recomputed recurring issues for **every** offering | **Organization-level** `improvement.manage` (403 otherwise), like `policy.manage` (P03 authorization) |
| Recurrence membership: historical attribution | Grouped by each record's **current** offering, so a record that moved after the recurrence cut-off was counted in its later offering | Grouped by the offering in the record's **as-of observation** (P03-FIND-001 principle) |

**Confirmed by execution.** The new `tests/test_p06_authz_scope.py` (3 tests) was run on the merged code before the carry-forward, and **all 3 failed** (`docs/evidence/p06/authz-carry-forward/before-uncorrected-merge.txt`). For example, a developer improvement appeared to an identity-scoped reader, and a moved record dropped out of its original recurring issue. All 3 pass on `240950f` and on the tested commit `e52ab62`. The existing P06 tests (F01, F02, I01, S01, U01, recurrences) pass unchanged.

**No change** to API fields, the comparison or outcome rules, the schema, metrics or any write path. Comparisons remain observational and never assert causation, and completion is never treated as improvement.

## Data-model alignment: `intervention.measure_plan_id`

As the P05 acceptance asked, the column was checked against the approved design. It is part of the approved P05 intervention entity (Set 02 v2.0.0 `phase-feeders/P05_IMPLEMENTATION_FEEDER.md`). The approved P06 model (`phase-feeders/P06_IMPLEMENTATION_FEEDER.md`) defines `improvement linked to intervention` and `baseline_plan(...)`.

**Disclosed deviation, for your disposition (P06-DEV-001).** The prepared P06 links each plan through `improvement.intervention_id` (UNIQUE) and `baseline_plan.improvement_id` (UNIQUE): one plan per intervention, reachable both ways. It does **not** fill `intervention.measure_plan_id`. Filling it would require updating the intervention row. The accepted P05 terminal-state trigger forbids any update to a completed or cancelled intervention, and improvements are usually created after completion. I did not weaken an accepted integrity control, and I did not add a schema change. The options are:

* (a) accept the 1:1 link through `improvement` as the implementation of the approved relationship, with `measure_plan_id` left unused; or
* (b) authorize either a narrowly scoped trigger exception that permits setting `measure_plan_id` once on any intervention, or a later migration that drops the column.

No further speculative schema change is introduced.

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
  * Managers with organization-level `improvement.manage` can refresh the groups.
  * Membership is attributed to each record's offering as of the recurrence cut-off.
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
* **Publication** requires `outcomes.approve` for the improvement's offering (operations managers) through `POST /improvements/{id}/outcomes/{rev}/approve`, and applies only to the current submitted revision.
* **Knowledge gaps** record an observed failure and an owner team (default: the offering's own team), linked to the improvement and its recurring issue.
* **Bounded presentation refinements** (no API, rule or permission change): the trail above reads existing endpoints; priority-mix legends show percentages; limitation messages show readable dates instead of raw timestamps; a window without eligible records says so instead of showing a 0% priority mix (missing, not zero).
* **UI:**
  * **Recurring issues**: KPIs, a ranked bar list and a table.
  * **Recurring issue detail**: weekly chart, member evidence, knowledge gaps and linked improvements.
  * **Improvement register**: separate *Work* and *Measured effect* columns, plus the track-an-intervention form.
  * **Improvement detail**: a four-step trail (reviewed finding with its revision → management decision with its maker and date → intervention and its work status → outcome and its review state); "1 · Work done?" next to "2 · Did the measure change?", the causality notice, a before/after bar chart, denominators, priority-mix bars, limitations, the frozen plan, outcome revisions with correction and approval, and knowledge gaps.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P06-F01 4/10 vs 2/10 transfers | `test_f01_*`: 4/10 = 0.40 and 2/10 = 0.20 reconcile, with delta −0.20 → improved and the causality text present. Seeded demo: 16/39 (41.0%) → 16/46 (34.8%), rendered and checked in `p06-measured` | **PASS** |
| P06-F02 removed after-window coverage or shifted severity mix | `test_f02_*`: 5 after-window records without coverage are excluded and counted → `incomplete_event_coverage` → inconclusive; a 50-point priority-mix shift → `case_mix_shift` → inconclusive; samples below the minimum and incomplete follow-up are also inconclusive. Browser: `p06-inconclusive` | **PASS** |
| P06-I01 retry and later correction | `test_i01_*`: an outcome before completion → `NOT_COMPLETED`; a retry with the same key replays revision 1; a second submission without a correction → `OUTCOME_EXISTS`; a correction creates r2 superseding r1; a stale correction → `STALE_REVISION`; exactly one effective row; database triggers block edits to the outcome content and the plan. Browser: `p06-correct-outcome` | **PASS** |
| P06-S01 approval without authority | `test_s01_*`: an in-scope lead can read but gets 403 on approve and correct; another org gets 404; an out-of-scope lead gets 404 on the detail and the comparison and sees nothing in the list; outcomes are unchanged afterwards; an authorized manager then approves | **PASS** |
| P06-U01 completion and effect are separate | `test_u01_*` and browser `p06-register` / `p06-measured` / `p06-inconclusive`: Completed + Improved (approved) and In progress + Not measured (inconclusive preview) appear as distinct states. Frozen comparison: after a new policy version (min sample 500), the comparison is identical and flagged "current version differs" | **PASS** |
| P06-AUTHZ capability-scoped reads, changes, approval and refresh; as-of recurrence attribution | `test_reads_follow_improvement_read_scope`, `test_changes_follow_manage_and_approve_scope`, `test_recurrence_membership_follows_the_as_of_offering`: out-of-scope improvement and recurrences not listed, 404 for detail, comparison and evidence; 404 to track, submit an outcome, approve and add a knowledge gap (nothing changed); 403 to refresh; a moved record stays in its original offering's recurring issue | **PASS** |
| Regression | P00–P05 suites passing unchanged on the merged code | **PASS** |

Totals: backend **69/69 tests OK** (P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9: improvement 6 + carry-forward 3), web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Outstanding limitations

Proposed for reviewer disposition (recorded OPEN in the gap register; not represented as accepted):

* **P06-L12** · The recurrence signature uses normalized titles only (`title-v1`). Semantic clustering would be a future signature version and is not implemented.
* **P06-L13** · The seeded measured improvement uses a retrospective change date (cut-off − 28 days) so the synthetic data covers a complete follow-up window. This is stated in the seed and is synthetic demonstration data only.
* **P06-L14** · Knowledge-gap status changes (open → addressed) are not exposed in the UI or API.
* **P06-DEV-001** · `intervention.measure_plan_id` is not filled (see *Data-model alignment*); awaiting your disposition.

Thresholds are synthetic: the outcome criteria are labelled synthetic policy values, not approved production measurement thresholds.

Carried forward and still open: P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7, P04-L8, P04-L9, P05-L10, P05-L11.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P06 · tested 2026-12-24 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p06-improvement-tracking` |
| Predecessor commit | `4734c0310149735593f046c1a3eafbaa0ae7fcfd` (accepted P05 main `9b7c8e3` plus its closure record) |
| Current tested commit | `e52ab620dd69420cc3824ebb85e8c636ea1ec9f3` |
| Business requirements covered | BR-015, BR-016 |
| Parent validations | VA-08 |
| Result ledger | [`docs/p06/P06_ACCEPTANCE_LEDGER.csv`](P06_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | No defaults presented as approved production thresholds; windows, sample sizes and eligibility are policy configuration. |
| Open decisions | Approved production measurement thresholds; disposition of P06-L12..L14 and P06-DEV-001. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 20 source and documentation paths changed between the accepted baseline `4734c03` and `e52ab62` (evidence excluded):

* `backend/app`: 2
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 2
* `docs/gap-analysis`: 1
* `docs/p06`: 2
* `docs/tracker`: 1
* `scripts/ui/specs`: 1
* `web/app`: 1
* `web/app/(app)`: 4
* `web/app/_components`: 2
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `e52ab620dd69420cc3824ebb85e8c636ea1ec9f3` on a fresh database with synthetic data (`docs/evidence/p06/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`). They are developer-executed and not independently verified.

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 69 tests in 32.116 s | `docs/evidence/p06/backend-tests.txt` |
| Carry-forward reproduction before correction | 3 of 3 failed on the merged, uncorrected code | `docs/evidence/p06/authz-carry-forward/before-uncorrected-merge.txt` |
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
| File | `docs/evidence/p06/repomix-p06-e52ab62.xml` |
| SHA-256 | `2c44750f3413426be1af0196cd5b26765f6d67e32de79eb93b2b051d08d43732` (`repomix-p06-e52ab62.xml.sha256`) |
| Source | Tested commit `e52ab620dd69420cc3824ebb85e8c636ea1ec9f3` (clean worktree) |
| Files packed | 223 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

The prepared Repomix `repomix-p06-977fde0.xml` (`d2ee9b4c…776a`) and the intermediate `repomix-p06-240950f.xml` (`ea18bc86…9072`) stay in history.

## Requested reviewer disposition

* **Phase acceptance:** please review P06 at tested commit `e52ab620dd69420cc3824ebb85e8c636ea1ec9f3` and record a formal accept or reject at the phase acceptance gate.
* **P06-DEV-001:** please choose option (a) or (b) under *Data-model alignment*.
* **Outstanding limitations:** please confirm whether P06-L12, P06-L13 and P06-L14 are acceptable as recorded (non-blocking).
* **Merge:** the PR for `p06-improvement-tracking` targets `main` and stays unmerged until P06 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* No new current-phase defect. The authorization and attribution carry-forward is recorded as P06-AUTHZ in the ledger, reproduced before correction and validated.
* **P06-DEV-001** · Data-model deviation (`intervention.measure_plan_id` not filled), awaiting change-control disposition.
* **P06-L12**, **P06-L13**, **P06-L14** · Proposed limitations, OPEN, awaiting reviewer disposition.
* Retained: P15-GAP-0001..0006 (final-stage review); P00-L1 through P05-L11 (OPEN).

## CONTINUITY

Next is P07 · Workforce Intelligence, after formal P06 acceptance. P10 and live AI provider execution remain unauthorized, and external write-back stays disabled.
