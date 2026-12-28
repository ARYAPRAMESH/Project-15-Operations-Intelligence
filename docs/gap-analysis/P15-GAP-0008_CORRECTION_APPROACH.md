# P15-GAP-0008 — Minimum correction approach (aggregate workforce disclosure)

**Status: proposal only; not implemented.** It is retained for privacy qualification, as directed in the P09 final acceptance (discussion #10).

**Policy direction (owner).** Aggregate workforce information must not indirectly disclose individual availability, working hours or productivity.

**Boundaries.** This approach introduces no isolated suppression rule. It changes no approved disclosure policy or measure without separate authorization. It applies the **existing** organization policy `workforce_min_group` (synthetic organization: 3) consistently.

**Basis.** The source was read at the accepted P09 baseline `983860b`, and the synthetic roster was queried on the local stack.

## 1. Where the existing minimum-group policy applies today

| Aggregate output (viewer: `workforce.aggregate`) | Source | `workforce_min_group` applied? | Residual disclosure path |
|---|---|---|---|
| Skill counts (`/workforce/skills` → `by_skill`) | `workforce.py: skills` | **Yes** (`_suppress`) | none found |
| Dependency risk (`/workforce/dependencies`) | `workforce.py: dependencies` | **Yes.** The count is suppressed, and the risk label becomes `below_min_group` so the count cannot be recovered from it. | none found |
| Coverage summary per offering (`/workforce/coverage`) | `workforce.py: coverage` | **Partly.** `required` and `available` are removed for aggregate viewers (P08 remediation), and the filters were closed in P08. Shift counts by status (covered, gap, unknown) remain. | Low: these are counts of shifts, not people. |
| Daily coverage (`daily`) | `workforce.py: _daily` | Not applicable (shift counts) | Low (same as above) |
| **Workload per offering** (`/workforce/workload`): `rostered_hours`, `items_per_rostered_hour`, `shifts`, `unrostered_shifts` | `workforce.py: workload` | **No** | **High for small offerings.** In the synthetic roster, the *developer* offering has **2** rostered people (below the minimum of 3). Its rostered hours are those two people's working hours, and `items_per_rostered_hour` is effectively their productivity. |
| **Scenario offerings** (`/leadership/scenarios/{id}/comparison` → `offerings`): `covered_hours`, `items_per_covered_hour`, `sensitivity` | `leadership.py: simulate`, `_disclosed` | **No.** Only `required_hours` and the `uncovered_windows` staffing are stripped. | **Medium.** With a disclosed reduced-availability window, the change in `covered_hours` and `gap` between versions shows whether the removed availability was the only cover in that window. Repeating versions over overlapping windows narrows this further. |
| Scenario totals (`totals`, `delta`; also in the scenario list) | `leadership.py` | **No** | Medium (shift counts, combined with the windows above) |
| Leadership centre and review scorecards | `leadership.py: scorecard` | Not applicable (service measures, no workforce fields) | none found |

## 2. Minimum correction (one consistent rule, existing policy)

**Rule.** For a viewer **without** organization-level `workforce.read`, any workforce-derived measure for an offering is shown as `{"value": null, "suppressed": true}`, with the reason `below_min_group`. This applies when that offering's **distinct rostered (or eligible) people in the measured window** number fewer than `workforce_min_group`.

This is the same `_suppress` contract already used for skills and dependencies, applied at offering level.

**Measures in scope:**
1. **Workload:** `rostered_hours`, `items_per_rostered_hour`, `shifts` and `unrostered_shifts`.
2. **Scenario offerings:** `covered_hours`, `items_per_covered_hour` and `sensitivity`. Also scenario totals and `delta` when **any** contributing offering is suppressed, because a total would otherwise reveal the suppressed part by subtraction. In that case the total is suppressed, and the list shows "not disclosed below the minimum group".
3. **Coverage summary shift counts:** unchanged. They count shifts, not people, and the P08 remediation already removed person counts.

**Implementation footprint, if authorized:**
- one helper `offering_group_size(conn, org_id, window)` (distinct `staff_id` per offering in `roster_assignment` for the window);
- applying the existing `_suppress` in `workforce.workload` and in `leadership._disclosed`;
- UI cells reading `suppressed` (the pattern already exists on the skills page).

There is no schema change, no new policy value and no change for named or organization-wide viewers.

**Dependency.** Distinct-person counting relies on de-duplicated workforce evidence. While **P15-GAP-0009** is open, duplicate staff rows could overstate group size and under-suppress. The correction should therefore be sequenced after, or together with, the GAP-0009 correction (Q1–Q4).

## 3. Validation to run when authorized

- An aggregate viewer sees `suppressed` for the developer offering's workload and scenario measures, and the actual values for offerings with ≥ 3 people.
- Scenario totals are suppressed when any contributing offering is suppressed. Differencing two scenario versions recovers no suppressed value.
- Named and organization-wide viewers are unchanged; the P07 and P08 accepted tests still pass.
- The API, UI and CSV export are consistent.

## 4. Owner decisions requested (P15-GAP-0008-Q)

1. Confirm that `workforce_min_group` applies at offering level to the workload and scenario measures listed above, using distinct rostered people in the window.
2. Confirm that totals are suppressed when any contributing offering is suppressed. The alternative is to exclude that offering from the total, with a visible note.
