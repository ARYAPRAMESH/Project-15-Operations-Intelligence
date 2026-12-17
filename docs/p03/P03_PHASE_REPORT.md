# P03 · Portfolio Intelligence Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P03 · Portfolio Intelligence Centre |
| Phase post | [Discussion #4](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/4) |
| Status | Implemented and validated. **Submitted for review; depends on P00–P02 acceptance** (stacked branch). |
| Branch / base | `p03-portfolio-intelligence` → base `p02-operational-data` |
| **Tested commit** | `d2a27dfd5271493adb12df23a396279e77624419` |
| Repomix | `docs/evidence/p03/repomix-p03-d2a27df.xml` · SHA-256 `75af59cb455aae351bd22ecd7f4268998b17e98c6df70e130ecc0922b538cafe` (123 files, security check clean) |
| Migration head | `0004_p03` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p03-portfolio-intelligence` · `d2a27dfd5271493adb12df23a396279e77624419` (`docs/evidence/p03/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P03_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Implementation summary

* **Synthetic, versioned measurement policy** (Product Lead decision for P03). `measurement_policy` holds the following:
  * SLA targets by record type and priority.
  * The pause rule (`on_hold`), the clock (elapsed 24×7 in UTC minus paused time) and the minimum denominator.
  * Freshness and signal thresholds.
  * Each version is marked `provenance = synthetic`. The UI shows a **"Synthetic SLA policy vN"** chip and a notice everywhere a target is used, so it cannot be read as an approved production policy.
  * Changing the policy appends a version, with optimistic concurrency and an audit entry. Policy management is limited to operations managers and administrators.
* **Deterministic measures** (`metrics-v1`). Every figure comes from the **as-of-cutoff projection**: the latest accepted observation with a provider version at or before the cut-off.
  * Measures: opened, closed, backlog and age buckets, aged backlog, SLA compliance (overall and by priority), open items past target, median resolution, and reassignment rate.
  * The pause-adjusted clock needs event coverage across the record's lifetime. Without it the record is **excluded with a reason**, never counted as met or as zero.
  * Measures below the minimum sample are **unavailable**, while their numerator and denominator are still disclosed.
* **Rule-based signals** (`signals-v1`): demand increase, SLA deterioration, aged backlog and high reassignment.
  * Each compares the window with the preceding window **under the same policy**.
  * A signal is `raised` (high or medium), `suppressed_low_sample` or `unavailable`. Non-raised rules are listed separately so that silence is not mistaken for health.
  * Signals are not diagnoses, and no AI is involved.
* **Snapshots and briefs.**
  * `metric_snapshot` is keyed by offering, cut-off, window, policy and definition version, and backs the evidence drill-down.
  * `review_brief` freezes the full summary with its policy and cut-off pinned. A trigger rejects UPDATE and DELETE.
* **Evidence drill-down.** `GET /portfolio/metrics/{snapshot}/evidence?measure=` lists the exact contributing records in a stable order (opened time, then source ID). It is a **restricted projection** (identifiers, times and clock figures only; no free text) and is scope-checked: out-of-scope or other-org access returns 404.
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
* **Synthetic data realism.** The generator now emits on-hold and resume status events, and the seed delivers an "opened" extract before the current-state extract, so the as-of reconstruction of past weeks is faithful.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P03-F01 fixed fixture with closed, open and paused items | `test_f01_*`: six hand-built incidents at a fixed cut-off reproduce the reference values: opened 6, closed 4, backlog 2, past target 1, SLA 2 met of 3 measured, 1 excluded for missing priority. The paused item's clock is **22 h = 36 h − 14 h paused**. An earlier cut-off sees only what was delivered by then | **PASS** |
| P03-F02 missing events and tiny cohort | `test_f02_*`: items outside event coverage are excluded as `no_event_coverage`; compliance and reassignment are *unavailable* (not 0); the demand rule is `suppressed_low_sample`; nothing is raised | **PASS** |
| P03-I01 policy change after a stored brief | `test_i01_*`: the brief is byte-identical after the policy changes to v2 and keeps v1; the live summary uses v2 and shows different compliance; a stale version gives 409 and a lead gets 403 | **PASS** |
| P03-S01 cross-scope drill-down and totals | `test_s01_*`: the lead's summary holds only Identity and its totals equal Identity's; the developer snapshot's evidence returns 404 to the lead and to the other org; an org-wide brief is hidden from the lead; a future cut-off gives 422 | **PASS** |
| P03-U01 dashboard trend, stale state and scoped evidence route | `ui-journey.txt`: 11/11 PASS. **Rendered counts match the API**: the runner fetches the same summary and offering metrics as the same persona and asserts each figure appears. Also covered: evidence navigation, brief saved then policy changed with the brief still on v1, the lead's scoped view and a forbidden offering, leadership read-only, and the other org's **stale-data banner** | **PASS** |
| Regression | P00–P02 suites unchanged and passing | **PASS** |

Totals: backend **20/20 tests OK**, web typecheck and production build OK, UI journey **11/11 PASS** at 1440 px and 390 px.

## Outstanding limitations

* The clock is elapsed 24×7 time in UTC. A business-hours calendar and holidays are modelled in the policy (`timezone`, `clock`) but only `elapsed_24x7` is enabled, pending an approved calendar.
* Snapshots are computed on read and cached by key. At the synthetic volume (about 2,900 records) the summary takes about 0.1 s and the 12-week trend about 0.3 s. Observed baselines will be recorded in P11.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P03 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p03-portfolio-intelligence` |
| Predecessor commit | `b7f17a0b834c65213784c9fbb97b035054f5bd41` (P02 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `d2a27dfd5271493adb12df23a396279e77624419` |
| Business requirements covered | BR-004, BR-005, BR-006 |
| Parent validations | VA-03 |
| Result ledger | [`docs/p03/P03_ACCEPTANCE_LEDGER.csv`](P03_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Approved production SLA policies; only versioned synthetic policies, clearly labelled, are used. |
| Open decisions | Approved production SLA policy and priority targets. |
| UI and adapter paths | UI in phase (captured). No adapter path in this phase. |

**Changed paths.** 24 source and documentation paths changed between the predecessor tested commit `b7f17a0` and `d2a27df` (evidence excluded):

* `backend/app`: 3
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 1
* `docs/gap-analysis`: 1
* `docs/p02`: 1
* `scripts/ui`: 1
* `scripts/ui/specs`: 1
* `web/app`: 1
* `web/app/(app)`: 8
* `web/app/_components`: 3
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `d2a27dfd5271493adb12df23a396279e77624419` on a fresh database with synthetic data (`docs/evidence/p03/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 20 tests in 1.993 s | `docs/evidence/p03/backend-tests.txt` |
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
| File | `docs/evidence/p03/repomix-p03-d2a27df.xml` |
| SHA-256 | `75af59cb455aae351bd22ecd7f4268998b17e98c6df70e130ecc0922b538cafe` (`repomix-p03-d2a27df.xml.sha256`) |
| Source | Tested commit `d2a27dfd5271493adb12df23a396279e77624419` |
| Files packed | 123 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P03 at tested commit `d2a27dfd5271493adb12df23a396279e77624419` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p03-portfolio-intelligence` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

NO_NEW_NONBLOCKING_GAPS. No functional, security or data-integrity defects are open for this phase.

## CONTINUITY

next is P04 (stacked branch `p04-agentic-investigation`).
