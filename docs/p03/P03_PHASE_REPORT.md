# P03 · Portfolio Intelligence Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P03 · Portfolio Intelligence Centre |
| Phase post | [Discussion #4](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/4) |
| Authorization | P03 **AUTHORIZED** in the [P02 final acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/3#discussioncomment-20618813), subject to P02 baseline closure (completed: [`P02_BASELINE_CLOSURE.md`](../p02/P02_BASELINE_CLOSURE.md)) |
| Status | Reconciled against the accepted P02 baseline, implemented and validated. **Submitted for review.** |
| Branch / base | `p03-portfolio-intelligence` → base `main` (accepted P02 baseline `27254de`) |
| **Tested commit** | `068e98aba0485572c47cd3f3ada5c7aff747735d` (see `docs/evidence/p03/TESTED_COMMIT`): a merge of the accepted baseline into P03 together with the authorization and historical-attribution carry-forward. It supersedes the prepared commit `d2a27df`. |
| Repomix | `docs/evidence/p03/repomix-p03-068e98a.xml` · SHA-256 `4aa17c6bfb46bb243d098faf222c14f086c65424cc4185e494d4a44ee9d7c2b3` (149 files, security check clean) |
| Migration head | `0004_p03` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p03-portfolio-intelligence` · `068e98aba0485572c47cd3f3ada5c7aff747735d` (`docs/evidence/p03/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P03_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P03 branch was based on the pre-acceptance P02 commit `0190050`. P02 then changed during review (reconciliation with accepted P01, P02-FIND-001, P02-FIND-002 and P02-FIND-003), so the accepted baseline **differs** from the base P03 was built on. The submitted P02 Repomix was first verified (regenerated from `9898776` with the identical SHA-256 `22ee9613…09b3`), PR #3 was merged as `fb2645d`, and the closure record was merged as `27254de` ([`P02_BASELINE_CLOSURE.md`](../p02/P02_BASELINE_CLOSURE.md)).
* **Merge.** The accepted baseline `27254de` was merged into P03. Git merged it without conflicts: `core.py` keeps the accepted P01 authorization foundation with the P03 migration head and `policy.manage`; navigation and home keep the P03 entries with the accepted organization-level checks.
* **Accepted controls carried forward:** capability-and-scope authorization (P01-FIND-001/002), organization-level intake and bounded parsing (P02-FIND-001), fenced worker denial (P02-FIND-002) and historical offering-scope visibility (P02-FIND-003). All earlier tests run unchanged in the cumulative suite.
* **Accepted limitations carried forward, not passed:** P00-L1 (Docker Compose), P00-L2 (screen reader), P01-L3 (enterprise identity provider), P01-L4 (production CSRF), P02-L5 (synchronous upload parsing).

## Authorization and historical-attribution carry-forward

As the P02 acceptance directs, capability-scoped authorization is applied to portfolio aggregates and drill-downs, and historical and temporal correctness is preserved. The P03 module (`backend/app/modules/portfolio.py`) was reviewed endpoint by endpoint against the accepted foundation:

| P03 area | Before (prepared P03 on the accepted baseline) | Now |
|---|---|---|
| Measures at a cut-off: summary, offering health, trend, signals, briefs, evidence (**P03-FIND-001**) | Each record was attributed to its **current** offering. A record that moved after a review cut-off was counted, and shown in drill-down, under its later offering for that historical cut-off; freshness used the record's current offering too | Each record is attributed to the offering recorded in its **as-of observation** (the latest accepted observation at or before the cut-off). The scope filter applies after the as-of observation is chosen. Freshness follows the same attribution |
| Measurement policy (`policy.manage`) | Any grant conferring `policy.manage`, including an offering-scoped operations manager, could publish a new organization-wide policy version | **Organization-level** `policy.manage` required (403 with `scope: organization` otherwise); `can_manage` reports organization-level authority |
| Review briefs (`briefs.manage`) | A brief covered every offering in the author's `portfolio.read` scope, so combining an organization-wide reader grant with an offering-scoped `briefs.manage` grant produced an organization-wide brief | A brief covers only offerings where the author holds **both** `portfolio.read` and `briefs.manage`, and is labelled organization-wide only when both are organization-level |
| Offering visibility, evidence drill-down, brief visibility (`portfolio.read`) | Scoped by the union of all grants (`offering_scope`) | Scoped by the `portfolio.read` grants themselves. Every current role includes `portfolio.read`, so this changes no result today; it keeps the rule correct if roles change |

**Confirmed by execution.** The new `tests/test_p03_authz_scope.py` (3 tests) was run on the merged code before the carry-forward: **all 3 failed** (`docs/evidence/p03/authz-carry-forward/before-uncorrected-merge.txt`). In that run, the offering-scoped manager was offered policy management, the brief covered other offerings, and at the historical cut-off the record counted under its later offering (`(0, 1)` instead of `(1, 0)`). All 3 pass on `068e98a`. The existing P03 tests (F01, F02, I01, S01) pass unchanged.

No shared code was changed: `core.py`, `jobs.py` and `intake.py` are exactly as accepted, apart from the P03 migration head and the `policy.manage` role capability that the prepared P03 already introduced.

## Implementation summary

* **Synthetic, versioned measurement policy** (Product Lead decision for P03). `measurement_policy` holds the following:
  * SLA targets by record type and priority.
  * The pause rule (`on_hold`), the clock (elapsed 24×7 in UTC minus paused time) and the minimum denominator.
  * Freshness and signal thresholds.
  * Each version is marked `provenance = synthetic`. The UI shows a **"Synthetic SLA policy vN"** chip and a notice everywhere a target is used, so it cannot be read as an approved production policy.
  * Changing the policy appends a version, with optimistic concurrency and an audit entry. Policy management needs **organization-level** `policy.manage` (operations managers and administrators with organization-wide grants).
* **Deterministic measures** (`metrics-v1`). Every figure comes from the **as-of-cutoff projection**: the latest accepted observation with a provider version at or before the cut-off, attributed to the offering recorded in that observation.
  * Measures: opened, closed, backlog and age buckets, aged backlog, SLA compliance (overall and by priority), open items past target, median resolution, and reassignment rate.
  * The pause-adjusted clock needs event coverage across the record's lifetime. Without it the record is **excluded with a reason**, never counted as met or as zero.
  * Measures below the minimum sample are **unavailable**, while their numerator and denominator are still disclosed. A genuine zero (for example no backlog) is shown as 0.
* **Rule-based signals** (`signals-v1`): demand increase, SLA deterioration, aged backlog and high reassignment.
  * Each compares the window with the preceding window **under the same policy**.
  * A signal is `raised` (high or medium), `suppressed_low_sample` or `unavailable`. Non-raised rules are listed separately so that silence is not mistaken for health.
  * Signals are not diagnoses, and no AI is involved.
* **Snapshots and briefs.**
  * `metric_snapshot` is keyed by offering, cut-off, window, policy and definition version, and backs the evidence drill-down.
  * `review_brief` freezes the full summary with its policy and cut-off pinned. A trigger rejects UPDATE and DELETE.
* **Evidence drill-down.** `GET /portfolio/metrics/{snapshot}/evidence?measure=` lists the exact contributing records in a stable order (opened time, then source ID). It is a **restricted projection** (identifiers, times and clock figures only; no free text) and is checked against the reader's `portfolio.read` scope: out-of-scope or other-org access returns 404.
* **API:** `GET /portfolio/summary`, `/portfolio/signals`, `/portfolio/trends`, `/portfolio/offerings/{key}/metrics`, `/portfolio/metrics/{id}/evidence`, `GET|POST /portfolio/policies`, and `GET|POST /review-briefs`, `GET /review-briefs/{id}`.
* **UI:**
  * **Executive dashboard**:
    * KPI tiles with sparklines and deltas versus the prior window;
    * a 12-week demand and throughput chart;
    * a ranked signals panel;
    * an offering health table with compliance bars;
    * an SLA-by-offering chart and a backlog-age bar;
    * a save-brief form;
    * a freshness badge and stale banner.
  * **Offering health**: a weekly trend, a compliance donut, SLA by priority, backlog age, handoffs and rule evaluation. Every count links to its evidence.
  * **Signals**, **Evidence**, **Measurement policy** (targets table, rules, publish form, version history) and **Review briefs** (list and frozen detail).
  * **Presentation refinements in this submission** (no API, rule, metric or permission change; accepted P01/P02 screens unchanged):
    * Offering health shows rule names as on the dashboard ("SLA compliance deterioration", not `sla deterioration`) and pre-fills the cut-off date in use.
    * Portfolio cards keep their own height instead of stretching to the tallest card, removing large empty areas under the trend charts.
    * Review briefs list each brief's scope (organization-wide or the number of offerings).
* **Synthetic data realism.** The generator emits on-hold and resume status events, and the seed delivers an "opened" extract before the current-state extract, so the as-of reconstruction of past weeks is faithful.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P03-F01 fixed fixture with closed, open and paused items | `test_f01_*`: six hand-built incidents at a fixed cut-off reproduce the reference values: opened 6, closed 4, backlog 2, past target 1, SLA 2 met of 3 measured, 1 excluded for missing priority. The paused item's clock is **22 h = 36 h − 14 h paused**. An earlier cut-off sees only what was delivered by then | **PASS** |
| P03-F02 missing events and tiny cohort | `test_f02_*`: items outside event coverage are excluded as `no_event_coverage`; compliance and reassignment are *unavailable* (not 0); the demand rule is `suppressed_low_sample`; nothing is raised | **PASS** |
| P03-I01 policy change after a stored brief | `test_i01_*`: the brief is byte-identical after the policy changes to v2 and keeps v1; the live summary uses v2 and shows different compliance; a stale version gives 409 and a lead gets 403 | **PASS** |
| P03-S01 cross-scope drill-down and totals | `test_s01_*`: the lead's summary holds only Identity and its totals equal Identity's; the developer snapshot's evidence returns 404 to the lead and to the other org; an org-wide brief is hidden from the lead; a future cut-off gives 422 | **PASS** |
| P03-AUTHZ capability-scoped policy and briefs | `test_policy_change_requires_organization_level_policy_manage`, `test_brief_covers_only_the_briefs_manage_scope` | **PASS** |
| P03-FIND-001 historical attribution at a cut-off | `test_historical_cutoff_uses_offering_at_that_cutoff`: a record moved between offerings counts under its earlier offering at the earlier cut-off and under the later one afterwards; freshness, drill-down evidence and the later owner's summary follow the same attribution | **PASS** |
| P03-U01 dashboard trend, stale state and scoped evidence route | `ui-journey.txt`: 11/11 PASS. **Rendered counts match the API**: the runner fetches the same summary and offering metrics as the same persona and asserts each figure appears. Also covered: evidence navigation, brief saved then policy changed with the brief still on v1, the lead's scoped view and a forbidden offering, leadership read-only, and the other org's **stale-data banner** | **PASS** |
| Regression | P00–P02 suites unchanged and passing on the merged code | **PASS** |

Totals: backend **41/41 tests OK** (P00 2, P01 14, P02 18, P03 7: portfolio 4 + carry-forward 3), web typecheck and production build OK, UI journey **11/11 PASS** at 1440 px and 390 px.

## Outstanding limitations

Proposed for reviewer disposition (recorded OPEN in the gap register; not represented as accepted):

* **P03-L6** · The clock is elapsed 24×7 time in UTC. A business-hours calendar and holidays are modelled in the policy (`timezone`, `clock`) but only `elapsed_24x7` is enabled, pending an approved calendar.
* **P03-L7** · Snapshots are computed on read and cached by key. At the synthetic volume (about 2,900 records) the summary takes about 0.1 s and the 12-week trend about 0.3 s. Observed baselines will be recorded in P11.

Carried forward and still open: P00-L1, P00-L2, P01-L3, P01-L4, P02-L5. Production identity, deployment security and container readiness remain unqualified.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P03 · tested 2026-12-22 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p03-portfolio-intelligence` |
| Predecessor commit | `27254de8b66e93d1949b94da1fce42867ccb576e` (accepted P02 main `fb2645d` plus its closure record) |
| Current tested commit | `068e98aba0485572c47cd3f3ada5c7aff747735d` |
| Business requirements covered | BR-004, BR-005, BR-006 |
| Parent validations | VA-03 |
| Result ledger | [`docs/p03/P03_ACCEPTANCE_LEDGER.csv`](P03_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Approved production SLA policies; only versioned synthetic policies, clearly labelled, are used. |
| Open decisions | Approved production SLA policy, priority targets and business-hours calendar. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 25 source and documentation paths changed between the accepted baseline `27254de` and `068e98a` (evidence excluded):

* `backend/app`: 3
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 2
* `docs/p03`: 2
* `scripts/ui`: 1
* `scripts/ui/specs`: 1
* `web/app`: 1
* `web/app/(app)`: 8
* `web/app/_components`: 3
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `068e98aba0485572c47cd3f3ada5c7aff747735d` on a fresh database with synthetic data (`docs/evidence/p03/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`). They are developer-executed.

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 41 tests in 7.529 s | `docs/evidence/p03/backend-tests.txt` |
| Carry-forward reproduction before correction | 3 of 3 failed on the merged, uncorrected code | `docs/evidence/p03/authz-carry-forward/before-uncorrected-merge.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p03/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p03/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0004_p03"}` | `docs/evidence/p03/stack-start.txt` |
| Browser journey | **PASS**: 11 of 11 steps | `docs/evidence/p03/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p03-dashboard` | manager@demo /portfolio | PASS |
| `p03-offering-developer` | manager@demo /portfolio/developer | PASS |
| `p03-evidence` | manager@demo /portfolio/developer | PASS |
| `p03-signals` | manager@demo /portfolio/signals | PASS |
| `p03-save-brief` | manager@demo /portfolio | PASS |
| `p03-policy-change` | manager@demo /portfolio/policy | PASS |
| `p03-brief-pinned` | manager@demo /briefs | PASS |
| `p03-lead-scoped` | lead.identity@demo /portfolio | PASS |
| `p03-lead-forbidden-offering` | lead.identity@demo /portfolio/developer | PASS |
| `p03-leadership` | leader@demo /portfolio | PASS |
| `p03-other-stale` | manager@other /portfolio?date=2026-12-14&window=28 | PASS |

**Screenshots** (`docs/evidence/p03/screenshots/`, 22 files): `p03-brief-pinned-desktop.png`, `p03-brief-pinned-narrow.png`, `p03-dashboard-desktop.png`, `p03-dashboard-narrow.png`, `p03-evidence-desktop.png`, `p03-evidence-narrow.png`, `p03-lead-forbidden-offering-desktop.png`, `p03-lead-forbidden-offering-narrow.png`, `p03-lead-scoped-desktop.png`, `p03-lead-scoped-narrow.png`, `p03-leadership-desktop.png`, `p03-leadership-narrow.png`, `p03-offering-developer-desktop.png`, `p03-offering-developer-narrow.png`, `p03-other-stale-desktop.png`, `p03-other-stale-narrow.png`, `p03-policy-change-desktop.png`, `p03-policy-change-narrow.png`, `p03-save-brief-desktop.png`, `p03-save-brief-narrow.png`, `p03-signals-desktop.png`, `p03-signals-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p03/repomix-p03-068e98a.xml` |
| SHA-256 | `4aa17c6bfb46bb243d098faf222c14f086c65424cc4185e494d4a44ee9d7c2b3` (`repomix-p03-068e98a.xml.sha256`) |
| Source | Tested commit `068e98aba0485572c47cd3f3ada5c7aff747735d` (clean worktree) |
| Files packed | 149 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

The prepared Repomix `repomix-p03-d2a27df.xml` (`75af59cb…cafe`) stays in history.

## Requested reviewer disposition

* **Phase acceptance:** please review P03 at tested commit `068e98aba0485572c47cd3f3ada5c7aff747735d` and record a formal accept or reject at the phase acceptance gate.
* **P03-FIND-001:** please confirm the correction of historical attribution at a cut-off (found and corrected during reconciliation).
* **Outstanding limitations:** please confirm whether P03-L6 and P03-L7 are acceptable as recorded (non-blocking).
* **Merge:** the PR for `p03-portfolio-intelligence` targets `main` and stays unmerged until P03 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* **P03-FIND-001** · Historical attribution at a cut-off: CURRENT_PHASE_ACCEPTANCE_DEFECT, found during reconciliation and corrected in this phase (CLOSED with validation evidence at `068e98a`, pending formal P03 acceptance).
* **P03-L6**, **P03-L7** · Proposed limitations, OPEN, awaiting reviewer disposition.
* **P15-GAP-0005** (new, non-blocking) · In the SLA-by-offering chart, offering names are shortened under narrow bars; full names and values are in the Offering health table. Deferred to the final-stage review.
* Retained: P15-GAP-0001..0004 (final-stage review); P00-L1, P00-L2, P01-L3, P01-L4, P02-L5 (OPEN).

## CONTINUITY

Next is P04 · Agentic Investigation Centre, after formal P03 acceptance. P10 remains unauthorized and external write-back stays disabled.
