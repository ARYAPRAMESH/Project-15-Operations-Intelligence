# Bounded UI/UX refinement proposal (non-blocking research)

**Status: proposal only.** Nothing here is implemented, and implementation needs separate approval. The proposal does not change P10 scope, does not delay phase progression, and does not reopen accepted screens. Each item reuses existing authorized data and existing permissions. No architecture, data contract, business rule or role changes.

**Basis.** The P09 product experience assessment ([`../p09/P09_PRODUCT_EXPERIENCE_ASSESSMENT.md`](../p09/P09_PRODUCT_EXPERIENCE_ASSESSMENT.md)) and gaps P15-GAP-0017 to 0021, with emphasis on 0021, 0017 and 0019 as directed. P15-GAP-0022 is an owner decision and is not addressed (no new role).

**External patterns.** These are general interaction patterns of Amazon Seller Central, Shopify Analytics, YouTube Studio and Meta Business Suite, as described in their public help material and product descriptions. They were not re-verified against the live products in this environment. They are cited as patterns, not copied: no names, layouts, visuals or assets of those products are reproduced.

## Proposed adjustments

### R1 · Concise, business-first detail screens (P15-GAP-0021, high priority)

| Field | Content |
|---|---|
| Workspace | Investigation detail, recurring issues, intake batch, integration connection |
| User | Operations Manager, Data Steward, Auditor |
| Business question | "What did we find, how sure are we, and what should I do?" |
| Current limitation | Technical evidence (tool calls, tokens, provider turns, version labels) is shown first. Long single pages (recurring issues about 4,300 px, 59 groups) have no progressive disclosure. |
| External pattern | YouTube Studio analytics opens with a plain-language summary sentence and a few headline figures, with detail one tab or "see more" away. Shopify Analytics shows headline metrics with a comparison period and expands into a report on demand. |
| Decision | **Adapt.** Keep all evidence, but move it one level down. |
| Proposed improvement | A summary block at the top of each detail screen (conclusion, confidence, recommended next step) built from existing fields. Technical evidence moves to a collapsed "Evidence and provenance" section. Long lists show the top 10 by impact, with "Show all". Version and fixture labels move to the evidence section. |
| Benefit | Shorter time to understand a screen. Auditors still reach full evidence in one click. |
| Analytics dependency | None new. Uses existing finding, confidence and group-impact fields. |

### R2 · Role-appropriate Home showing what needs attention (P15-GAP-0017)

| Field | Content |
|---|---|
| Workspace | Home |
| User | All roles, especially Operations Manager and Leadership |
| Business question | "What needs my attention today?" |
| Current limitation | Every role lands on the same registry Home. Leadership sees one shortcut and an empty page. |
| External pattern | Amazon Seller Central and Meta Business Suite open on a home page of action cards (for example account health issues, or messages and tasks waiting), each linking straight to the place to act. |
| Decision | **Adopt** the "attention cards" pattern, limited to existing authorized counts. |
| Proposed improvement | Home shows up to six cards, chosen by the user's capabilities: decisions waiting (`decisions.make`), signals raised (`portfolio.read`), interventions blocked or escalated, support requests to approve, sources blocked or stale (`integrations.read`), and reviews to approve (`reviews.approve`). Each card shows a count, the oldest item's age, and a link. The registry content stays below. |
| Benefit | Each role starts from its own queue. Leadership no longer lands on an empty page. |
| Analytics dependency | Counts from existing list endpoints, read-only. No new metric. Aggregate disclosure rules (P15-GAP-0008/0009) apply unchanged to any workforce card. |

### R3 · Forward links along the problem-to-outcome journey (P15-GAP-0019)

| Field | Content |
|---|---|
| Workspace | Portfolio drill-down, signals, findings, interventions, leadership reviews |
| User | Operations Manager, Leadership |
| Business question | "This looks wrong: what are we doing about it, and did it work?" |
| Current limitation | Backward links exist, but there are no forward links from signal to investigation, finding to decision, intervention to measured outcome, or review to its items. |
| External pattern | Shopify Analytics and Seller Central link a metric directly to the report or list behind it, and a flagged issue to the page where it is resolved. |
| Decision | **Adopt** contextual links, without new workflows. |
| Proposed improvement | Add a "Next step" link on each object: signal → "Investigate" (prefilled, existing P04 form); finding → its decision; intervention → its outcome measurement; review → the decisions and interventions it cites. A link appears only when the user holds the target capability. |
| Benefit | The journey can be followed end to end without the navigation menu. |
| Analytics dependency | Existing foreign keys (finding → decision → intervention → improvement). No new data. |

### R4 · Navigation grouped by daily responsibility (P15-GAP-0018)

| Field | Content |
|---|---|
| Workspace | Primary navigation |
| User | Operations Manager (24 items), Auditor (20) |
| Business question | "Where do I do my daily work?" |
| Current limitation | Groups follow delivery order. Configuration and technical screens sit beside daily work. |
| External pattern | Meta Business Suite and YouTube Studio keep a short primary menu (home, content, insights, inbox) and put settings and tools in a separate secondary area. |
| Decision | **Adapt**, as a limited refinement and not a restructure. |
| Proposed improvement | Regroup the existing entries into "Daily work", "Analysis", "Planning" and "Data and settings". The last group is collapsed by default. No entry is added or removed, and permissions are unchanged. |
| Benefit | Daily items fit on one screen. Configuration is still one click away. |
| Analytics dependency | None. |

### R5 · Understandable access-denied feedback (P15-GAP-0020)

| Field | Content |
|---|---|
| Workspace | Any page opened by URL outside the user's grants |
| User | Any role |
| Business question | "Why can't I see this, and whom do I ask?" |
| Current limitation | A missing grant is shown as a red "Unable to load" error with a correlation ID. |
| External pattern | Business suites show a neutral "You don't have access" state that names the permission and tells the user to ask an administrator. |
| Decision | **Adopt.** |
| Proposed improvement | For 403 responses, show a neutral notice: "This needs <responsibility>, at organization level or for <offering>. Ask your administrator." The API already returns `capability` and `scope`. Real failures keep the error style. |
| Benefit | Access limits stop looking like outages. |
| Analytics dependency | None. Uses the existing 403 error fields. |

### Rejected patterns

* **Realtime counters and celebratory milestones** (YouTube Studio). **Reject.** They are not decision-relevant, and could encourage surveillance-style monitoring of people.
* **Per-person performance leaderboards.** **Reject.** This is excluded by the workforce policy and P15-GAP-0008/0009.
* **Recommended automatic actions** (marketing suites). **Reject.** Decisions and publication require human approval.

## Sequencing (if approved)

R1 (0021), then R2 (0017), then R3 (0019), then R5 (0020), then R4 (0018). Each is a bounded change with its own journey checks. None is part of P10.
