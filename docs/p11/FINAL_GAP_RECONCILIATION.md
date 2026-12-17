# Final-stage gap reconciliation (P11-U01)

This reconciliation is evidence only. Corrections follow later, under separate approval.

## 1. Open blocking acceptance defects

**None.** The P01–P09 and P11 acceptance checks pass at the P11 tested commit:

* 56 backend tests;
* the P11 multi-role walkthrough;
* the P09 and P08 journeys, re-run in their own phase gates.

## 2. Ranked non-blocking proposals

These come from `docs/gap-analysis/GAP_REGISTER.csv`. The ranking is by user impact, then by effort.

| Rank | Gap | Phase | Proposal | Why this rank | Proposed disposition |
|---|---|---|---|---|---|
| 1 | P15-GAP-0003 | P00 | Fail fast to a degraded state, or document the margin between the API database timeout and the web timeout | Visible to every role during an outage (about a 3 s wait) | Accept for a final-stage correction |
| 2 | P15-GAP-0004 | P02 | Warn the steward per cell when an optional XLSX formula cell had no cached value | Data-quality transparency for stewards; optional fields only | Accept for a final-stage correction |
| 3 | P15-GAP-0002 | P00 | Show the last heartbeat time next to the worker state | Operator convenience; the data is already in the API | Accept (presentation only) |
| 4 | P15-GAP-0005 | P08 | PDF export of approved operating reviews | Product Lead: CSV is sufficient, PDF optional | Optional enhancement |
| 5 | P15-GAP-0001 | P00 | Lock file covering every developer platform | Developer environment only | Defer |

## 3. Out of scope by direction (not gaps)

* **P10 external write-back.** Not authorized. The platform remains read-only toward source transactions. P11-S01 shows that no adapter or route can write.
* **Live ServiceNow access.** Subject to separate approval. The deterministic synthetic adapter is the evidence.
* **Reopening cancelled or closed interventions.** Outside the approved scope; terminal-state integrity is preserved (P05).

## 4. Named-data retention note

* **Named workforce data.** Named workforce data (staff references and names in the synthetic roster and skills fixtures) is shown only to roles holding `workforce.named`. Leadership and aggregate views suppress it: small groups are suppressed below `workforce_min_group`, and scenario assumptions are redacted to "a specialist".
* **What is stored in this repository.** All persons, organizations and records here are synthetic. No customer data, enterprise credentials or confidential operational records are stored. Connector credentials are stored only as `env:NAME` references.
* **Exports.** Exports keep allow-listed aggregate columns only and expire after 24 hours.
* **Before any real-data pilot,** the Product Lead and data owner must approve a retention period for staff-level records, audit events and export artifacts. No retention period is invented here.
