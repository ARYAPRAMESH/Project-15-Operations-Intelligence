# P08 · Leadership and Planning Centre · Phase report

| Field | Value |
|---|---|
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P07 acceptance** (stacked branch). |
| Branch / base | `p08-executive-reviews` → base `p07-workforce-intelligence` |
| **Tested commit** | `c110dc37cf6efc647f2c3c1bef9493b9774900be` |
| Repomix | `docs/evidence/p08/repomix-p08-c110dc3.xml` · SHA-256 `30bf6e493a28e02f6ad2485caa0f0c5118c6149f1165bfdf76024217167a42b7` (223 files, security check clean) |
| Migration head | `0009_p08` |

## Product Lead decision applied

**CSV export only.** PDF export is recorded below as an optional enhancement and is not implemented.

## Implementation summary

* **Staffing scenarios.** These are bounded, deterministic explorations on the P07 coverage evidence.
  * Each scenario can remove a specialist for a time window, add backup people for that window, and apply a demand multiplier (0.5–2.0).
  * Every **version is immutable** (trigger). It pins the inputs, the assumption source, the frozen baseline, the result and the evidence (workforce source checksums and the method `deterministic-coverage-v1`).
  * Each result includes covered, unserved and unknown shifts, the list of unserved windows, covered hours, demand per covered hour with ±10% sensitivity, and limitations. Unknown shifts are excluded, never assumed to be covered.
  * **Scenarios never write staffing, roster, skill or ticket data.** The test fingerprints those tables to prove it.
  * Pages label every scenario as a "Hypothetical schedule", not a committed plan.
  * Viewers without named access (leadership) see assumptions with staff refs redacted to "a specialist".
* **Operating reviews** (daily 1-day, weekly 7-day or monthly 28-day windows):
  * An operations manager prepares a review, which **freezes the scope, cut-off and scorecard**.
  * The scorecard holds the P03 measures with numerators and denominators. Values below the policy minimum show as unavailable, never zero, and no targets are invented. It also counts interventions at the cut-off and lists any attached scenario versions.
  * Leadership approves with a note and `expected_version`. **Approved reviews are immutable** (trigger).
* **Exports** (rules `export-rules-v1`):
  * Only leadership can export, and only an approved review.
  * Columns are limited to an allow-list. **Injected or restricted columns are removed and recorded.** If nothing allowed remains, the request returns 422.
  * The CSV is stored with its SHA-256, is immutable and expires after 24 hours.
  * **Download re-checks the caller's current grants and the expiry** through the BFF route `/leadership/exports/{id}` (401/403 after revocation, 410 after expiry). Every download is audited.
* **API:** `GET/POST /leadership/scenarios`, `POST /leadership/scenarios/{id}/versions`, `GET /leadership/scenarios/{id}/comparison?a=&b=`, `GET/POST /leadership/reviews`, `GET /leadership/reviews/{id}`, `POST /leadership/reviews/{id}/approve`, `POST /leadership/reviews/{id}/exports`, `GET /leadership/exports/{id}`.
* **UI:**
  * **Staffing scenarios**: list and authoring form.
  * **Scenario comparison**: KPIs with deltas, paired before/after coverage bars, demand sensitivity, unserved windows, version timeline with assumptions, limitations, and a "Try another version" form.
  * **Operating reviews**: history and the prepare form (cadence, scope, attached scenarios).
  * **Review detail**: frozen scorecard with denominators, a bar chart, interventions, attached scenarios, approval, the export form with column choice, and the export list with download.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P08-F01 remove a specialist across two shifts, then backup | `test_f01_*`: removing the person rostered on two consecutive identity shifts makes exactly those two windows unserved (required 1, available 0, gap delta +2); the backup version restores them (delta −2, no unserved windows); sensitivity is bounded; the staffing fingerprint is unchanged; demand ×5 is rejected; leadership cannot author. Browser: `p08-author-scenario`, `p08-scenario-backup-version` | **PASS** |
| P08-F02 assumptions change after approval | `test_f02_*`: after approval, a new scenario version and a change to an ERP skill's validity leave the review's scorecard, attached scenario totals and version-1 comparison unchanged; triggers reject edits to the approved review and to scenario versions | **PASS** |
| P08-S01 revoked role or injected export field | `test_s01_*`: `staff_names`, `assignee_email` and `title` are removed and recorded, and the CSV header holds only the allowed columns; only-restricted columns → 422; the manager cannot export; a draft review gets `NOT_APPROVED`; after the exporter's grant is revoked the download is refused; the other org is refused; an expired export → 410 | **PASS** |
| P08-I01 report vs saved scorecard, calendar and cut-off | `test_i01_*`: a monthly review uses a 28-day window at the frozen cut-off; the downloaded CSV's SHA-256 matches; every offering's opened, closed, backlog, SLA rate and denominator equal the saved scorecard (blank stays blank); totals equal the live P03 summary at the same cut-off and window | **PASS** |
| P08-U01 scenario authoring and leadership review journey | Browser: `p08-scenarios` → `p08-author-scenario` → `p08-scenario-backup-version` → `p08-leader-scenario` (no names) → `p08-prepare-review` → `p08-approve-review` (approve, then create the export) → `p08-weekly-history` (auditor) → `p08-lead-denied` → `p08-other-org` | **PASS** |
| Regression | P00–P07 suites passing | **PASS** |

Totals: backend **48/48 tests OK**, web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Limitations and optional enhancements

* **PDF export** is an optional enhancement (Product Lead decision); CSV is the approved format.
* Scenario demand uses opened work in the synthetic roster week; it is a bounded exploration, not a forecast.

**GAP-ANALYSIS RECORDS:** P15-GAP-0005: PDF export of operating reviews. NONBLOCKING_UX_PRODUCT_GAP, OPTIONAL_ENHANCEMENT per Product Lead.
**CONTINUITY:** next is P09 (stacked branch `p09-integration-hub`).
