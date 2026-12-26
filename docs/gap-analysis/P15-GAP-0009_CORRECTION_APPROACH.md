# P15-GAP-0009 · Workforce evidence duplication · Minimum correction approach

| Field | Value |
|---|---|
| Gap | P15-GAP-0009 · TECHNICAL_GAP_DATA_INTEGRITY · OPEN |
| Disposition | Production qualification blocker for workforce evidence ingestion and dependent planning measurements; non-blocking for the synthetic P09 scope ([P08 acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/9)) |
| Status of this document | **Prepared approach only. Nothing here is implemented.** The correction is retained for a separately authorized bounded activity before production qualification. |
| Evidence | `docs/evidence/p07/accepted-baseline/source-review-probes.txt` (section B) |

## What the investigation showed

These were injected into the synthetic test database and then restored. Baseline for the developer offering: 1 available, 95.9 rostered hours, 1 valid specialist.

| Injected evidence | Effect today |
|---|---|
| The same roster row delivered twice | Available 1 → 2; rostered hours 95.9 → 103.9 |
| An overlapping roster row for the same person | Rostered hours → 111.9 |
| The same skill row delivered twice | Valid specialists 1 → 2; dependency risk critical → elevated |
| The roster file re-delivered with different bytes | Roster rows 77 → 155; rostered hours 191.8 |

A byte-identical re-delivery is already skipped (`workforce_source` is unique on organization, file name and checksum). Any other re-delivery appends every row again.

## Authorized correction direction (P08 acceptance)

1. Repeated evidence delivery must not silently inflate workforce measurements.
2. Duplicate skill evidence must not count the same eligible person more than once for the same skill and offering.
3. Duplicate or overlapping roster evidence must be detected and must not silently inflate capacity or availability.
4. Source provenance is preserved, and duplicate delivery is distinguished from a legitimate revision.
5. Ambiguous overlapping assignments are not resolved with an invented staffing policy.

## Minimum approach, consistent with the approved data model

No new tables and no change to the accepted entities (P07-DEV-002). Each step is independent and can be authorized separately.

**A. Count people, not rows (measurement invariant; no policy).**
* Shift availability counts **distinct staff members** who are rostered on the shift and hold a skill valid for the whole shift, not matching rows.
* Specialist counts for dependency count **distinct staff members** per skill and offering.
* Rostered hours count **the union of one person's assignment intervals** for an offering, so a duplicate or overlapping row for the same person and offering adds no time. One person cannot be present twice in the same offering at the same moment, so this invents no staffing rule.
* This closes items 1–3 for the measurements without deleting or altering any stored evidence.

**B. Detect and show, never drop silently.**
* A derived-on-read evidence check lists, per workforce source:
  * exact duplicate rows (same person, offering, skill or shift, same values);
  * overlapping roster intervals for the same person and offering;
  * overlapping roster intervals for the same person across **different** offerings;
  * overlapping skill validity for the same person, skill and offering with different levels.
* Coverage, dependency and workload pages flag affected offerings ("duplicate evidence counted once"; "overlapping assignments awaiting review"), alongside the existing "unknown" and "insufficient evidence" states.
* Every row keeps its `source_id`, so each exception points to the delivery it came from.

**C. Separate re-delivery from revision (needs the owner's answer to Q1).**
* Today a changed file is treated as new evidence and appended.
* Once the delivery semantics are decided, the loader records whether a delivery **supersedes** an earlier one (a full snapshot) or **adds to** it (an increment), and measurements read only the current set. Superseded rows stay stored with their provenance; nothing is deleted. No retention period is introduced (P07-L16 remains open).

**D. Optional database guard (schema change; only if directed).**
* An exclusion constraint on roster intervals per person and offering, and uniqueness on identical skill rows, would refuse duplicates at load time. Because this is a schema change, it is listed for decision and not proposed as part of the minimum.

## Owner questions (to be answered before implementation)

| # | Question | Why it is a policy decision |
|---|---|---|
| Q1 | When a workforce file is delivered again with changes, is it a **complete replacement** of the earlier delivery for its period (snapshot) or an **increment** to it? | Decides supersession. Picking either one silently would change which evidence counts |
| Q2 | Can one person be rostered to **two different offerings at the same time** (for example, shared on-call)? If so, do they count as available to both, or is their time split? | Overlap across offerings needs a staffing policy; until it is answered, such overlaps are flagged and counted as delivered |
| Q3 | If a person's skill for the same offering has **overlapping validity with different levels**, which level applies? | Level resolution is a competency policy |
| Q4 | Should duplicate or overlapping evidence **block** a delivery (rejected and returned to the source owner), or be **accepted with an exception** shown to the workforce manager? | Decides the operational workflow and who resolves exceptions |

## Validation plan for the authorized activity

* Reproduce each case in section 1 as a failing test first, using the P07 probe as the template.
* After step A: duplicate roster and skill rows leave availability, dependency and rostered hours unchanged; overlapping rows for the same person and offering add no hours.
* After step B: each injected case appears in the evidence check with its source, and the affected pages show the flag.
* After step C: a revised delivery replaces or adds according to the Q1 answer, and earlier rows remain traceable.
* Re-run the cumulative regression and the P07 and P08 journeys. The seeded synthetic figures are expected to be unchanged, because the fixtures contain no duplicates.
