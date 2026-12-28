# Consolidated product and UI/UX assessment (P01–P09 integrated application)

**Scope.** This is an assessment and evidence activity only. Nothing was redesigned. No role, permission, workflow or module was added, and no accepted backend behaviour was changed.

**Application.** Assessed at tested commit `3b011453b49bba2edc7f4b1e3ab16cdc452b2679`, on the local synthetic stack (fictional data, no live sources).

**Evidence.** All in `docs/evidence/p09/ux-walkthrough/`:
- 54 fresh screenshots in `screens/` (1440×900);
- three journey recordings in `video/` (WebM, 2 frames per second);
- per-screen and per-role measurements in `walkthrough.json`;
- the capture script, `walkthrough.cjs`.

All screenshots are fresh because the navigation and the Integration Centre changed in P09. Everything here was produced by the developer; it is not reviewer-executed validation.

**Design reference.** Sir's design reference, `Operations_Intelligence_Enterprise_v3.html` (attached to discussion #10), was read as an advisory reference only. It is not a specification and it does not authorize any change.

## 1. Screenshot coverage

| Area | Screens (`screens/…png`) |
|---|---|
| Application entry | `entry-login`, and `role-*-landing` (plus `-full`) for each role |
| Navigation | the left rail in every `role-*-landing` screenshot; item lists in `walkthrough.json` → `roles[].nav` |
| P01 Organization, offerings, access | `p01-service-portfolio`, `p01-service-detail`, `p01-administration` |
| P02 Intake, mapping, validation, reconciliation | `p02-data-intake`, `p02-intake-batch-detail`, `p02-incidents`, `p02-work-item-detail`, `p02-data-quality` |
| P03 Portfolio intelligence | `p03-executive-dashboard`, `p03-offering-drilldown`, `p03-signals`, `p03-review-briefs`, `p03-measurement-policy` |
| P04 Investigation | `p04-investigations`, `p04-investigation-detail`, `p04-findings`, `p04-finding-detail` |
| P05 Decisions and interventions | `p05-decision-inbox`, `p05-decision-detail` (action form), `p05-interventions`, `p05-intervention-detail` |
| P06 Continuous improvement | `p06-recurring-issues`, `p06-improvement-register`, `p06-improvement-detail` |
| P07 Workforce | `p07-coverage`, `p07-skills-dependencies`, `p07-team-workload`, `p07-support-requests` |
| P08 Leadership | `p08-leadership-centre`, `p08-operating-reviews`, `p08-review-detail`, `p08-staffing-scenarios`, `p08-scenario-detail` |
| P09 Integration Centre | `p09-integration-centre` (list, health, new-connection form), `p09-connection-detail` (configuration, credential, actions), `p09-sync-job-detail` (job monitoring and reconciliation) |
| Governance | `gov-audit-trail`, `gov-system-status` |
| States | **Restricted:** `state-restricted-integrations-lead`, `state-restricted-admin-manager`. **Empty:** `state-empty-other-org-portfolio`. **Failed:** the cases connection in `p09-integration-centre` and `p09-connection-detail` (`Blocked`, auth expired). **Stale:** the incidents connection in `p09-integration-centre` ("Stale", source data 299 h old). |

## 2. Role-specific experience (what each user sees after sign-in)

| Approved role (demo persona) | Lands on | Nav items / groups | What the landing offers | Primary activities reachable |
|---|---|---|---|---|
| Customer Administrator (`org_admin`, admin@demo) | Home ("Good morning, Dana") | 11 / 5 | Service-registry counts; shortcuts to Service portfolio, Executive dashboard, Incidents, Administration, Audit, System | Administration is 1 click. Onboarding a new organization is not possible (P15-GAP-0012). |
| Data Steward (steward@demo) | the same Home | 12 / 5 | The same registry counts; shortcuts to Data intake and System status | Intake and Integration Centre are 1 click. A blocked or stale source is not mentioned on Home. |
| Operations Manager (manager@demo) | the same Home | **24 / 9** | The same registry counts; four generic shortcuts | Dashboard, investigations, decisions and interventions are each 1 click, but nothing says which decision is waiting or which offering is at risk. |
| Technical Lead (`offering_lead`, lead.identity@demo) | the same Home (scoped) | 17 / 8 | Counts for assigned offerings | Investigations, interventions and support requests are 1 click. |
| Senior Leadership (leader@demo) | the same Home | 13 / 5 | **One shortcut (Executive dashboard) and an empty page below it** | The leadership centre and reviews are 1 click, but neither is on Home. |
| Auditor (auditor@demo) | the same Home | 20 / 9 | Registry counts; shortcuts | Audit trail is 1 click. |
| Workforce Manager | — | — | **No such approved role.** Workforce capabilities sit with Operations Manager (named), Technical Lead (scoped) and Leadership (aggregate). | Recorded as an observation only; no role was introduced. |

## 3. Assessment against the review questions

| Question | Assessment | Evidence |
|---|---|---|
| Is the navigation overloaded? | **Yes, for the Operations Manager:** 24 items in 9 groups, and the rail scrolls at 900 px. The Auditor has 20. Other roles have 11–17 and are manageable. | `role-operations-manager-landing-full`; `walkthrough.json` |
| Are areas grouped by business responsibility? | **Partly.** The group names are business-like, but their order follows delivery (Portfolio, Investigation, Decisions, Improvement, Workforce, Leadership, then Service management and Operational data at the bottom), not the order of daily work. Data intake, the first step of the journey, is near the bottom. | `navigation.ts` order; landing screenshots |
| Are daily activities separated from administration? | **No.** Configuration and technical screens sit beside daily work in the same groups: Measurement policy, AI provider status, Integration Centre, Data quality and System status. The reference HTML's split into Workspace, Operations, Planning and "Data & administration" is clearer. | landing screenshots |
| Can the user tell where to begin? | **Weakly.** Every role gets the same P01 registry Home (services, critical services, teams, ownership changes). "Start here" lists generic shortcuts, not work that is waiting. Leadership's Home is nearly empty. | `role-*-landing` |
| Are layout, terminology and hierarchy consistent? | **Yes, largely.** Every workspace uses the same header (eyebrow, title, lead text), KPI cards, card and table patterns, badges and breadcrumbs, so it reads as one product. **Exceptions:** developer terms on business screens. Investigation detail leads with Tool calls, Tokens 6,664 and provider turns. Other screens show "title-v1", "fixture-offline", "P10 not authorized" and "P00 foundation checks". | `p04-investigation-detail`, `p06-recurring-issues`, `p09-integration-centre`, `gov-system-status` |
| Do related workspaces support a natural journey? | **Partly.** Decision detail links to its finding, investigation and interventions, and improvement detail links back to its interventions and findings. The forward path breaks in four places: (1) the portfolio drill-down and signals have no route into an investigation; (2) a finding does not link to its decision; (3) an intervention does not link to its measured outcome; (4) the leadership review links only back to the leadership centre. The recorded journey therefore used the navigation for every step (2 clicks each). | `walkthrough.json` → `journey`; `video/2-manager-portfolio-to-outcome.webm` |
| Do dashboards separate actionable information from evidence? | **Mostly yes.** The executive dashboard puts KPIs, trends and a prioritized signal list first, and the decision screen clearly separates AI-drafted, human-reviewed and accountable decision steps. **Exceptions:** Recurring issues lists all 59 groups on one page (≈4,300 px); intake batch detail (≈3,300 px) and the audit trail (≈3,200 px) are long single pages with no progressive disclosure. | `p03-executive-dashboard`, `p05-decision-detail`, `p06-recurring-issues` |
| Are restricted, empty, stale and failed states understandable? | **Failed and blocked: yes.** Plain-language cause and remedy are shown ("AUTH EXPIRED … Renew the secret …"). **Stale: yes** after the FIND-002 correction. **Empty: yes**; "Unavailable" is shown rather than 0, and "No signals raised" is explained. **Restricted: no.** The page shows a red "Unable to load" error with a correlation ID, which looks like a system failure rather than "your role does not include this". It is reachable only by URL because the navigation already hides it. | `state-*`, `p09-*` |
| Can users work without knowing the phases? | **Mostly.** Phases are not visible in the navigation, but phase IDs leak into a few texts ("P10 not authorized", "P00 foundation checks"). | `p09-integration-centre`, `gov-system-status` |
| Does it feel like one enterprise product? | **Visually yes; experientially not yet.** The shell, styling and patterns are uniform. The experience, though, is organized by capability (one area per phase) rather than by role. There is no role-specific starting point and no "what needs my attention" across workspaces. | all |

## 4. End-to-end business walkthrough

| Recording | Persona | Steps (each opened from the navigation) |
|---|---|---|
| `video/1-steward-data-intake.webm` | Data Steward | Data intake → batch detail (validation and reconciliation) → Integration health |
| `video/2-manager-portfolio-to-outcome.webm` | Operations Manager | Portfolio → offering drill-down → investigation → decision → intervention → outcome (improvement) |
| `video/3-leadership-review.webm` | Senior Leadership | Leadership centre → operating review |

**Developer-dependent steps:**
- **Starting a new customer:** the organization exists only through the seed script (P15-GAP-0012).
- **Workforce evidence:** loaded only from fixtures (P15-GAP-0015).
- **Recurring synchronization:** not executed (P09-L21 and P15-GAP-0013).
- **Investigations:** run against the offline fixture profile (live AI not authorized).

**Navigation difficulties:** the four journey breaks listed in section 3.

**Incomplete journeys:** none inside the approved scope. Every step can be completed by a user with the right role.

## 5. Comparison with the reference HTML

| Concept in the reference | Current application | Keep or consider |
|---|---|---|
| Role-specific overview: a data operations view for stewards and admins; an "Operations command centre" for managers with "Needs your attention" | One registry Home for every role | **Consider.** This is the highest-impact opportunity (P15-GAP-0017). |
| Four business groups (Workspace, Operations, Planning, Data & administration) | Nine capability groups in delivery order | **Consider** grouping by responsibility (P15-GAP-0018). |
| Context drawer for detail (progressive disclosure) | Full-page detail with breadcrumbs | **Retain the current approach.** Full pages carry the audit-grade evidence and the versioned decision forms better. Use expandable sections only on the very long pages (P15-GAP-0021). |
| "Follow the evidence to an outcome" continuity timeline | A step strip on the decision screen only | **Consider** contextual forward links (P15-GAP-0019). |
| Persona switcher, one simulated tenant, invented figures | Real role grants, tenant isolation and audited data | **Retain the current approach.** The reference is a simulation. |
| Separate fact, AI hypothesis, human decision and outcome | Already done on decision, finding and improvement screens | **Retain.** The current application is stronger here. |

## 6. Gap records (added to `docs/gap-analysis/GAP_REGISTER.csv`, no duplicates of 0012–0015)

| Gap | Workspace | Business user | Observation | Classification | Proposed priority |
|---|---|---|---|---|---|
| P15-GAP-0017 | Home | all roles, especially Leadership and Operations Manager | The same registry Home for every role, with no "needs your attention" (waiting decisions, raised signals, blocked or stale sources) | NONBLOCKING_UX_PRODUCT_GAP | **1 — high impact, frontend-only, uses existing APIs** |
| P15-GAP-0018 | Navigation | Operations Manager, Auditor | 24 or 20 items in 9 groups, in delivery order; administration mixed with daily work | NONBLOCKING_UX_PRODUCT_GAP | **2** |
| P15-GAP-0019 | Portfolio, signals, finding, intervention, leadership review | Operations Manager, Leadership | Missing forward links from problem to investigation, finding to decision, intervention to outcome, and review to its offerings and actions | NONBLOCKING_UX_PRODUCT_GAP | **3** |
| P15-GAP-0020 | Restricted pages | all roles | Missing access is shown as a red system error with a correlation ID | NONBLOCKING_UX_PRODUCT_GAP | 4 — small |
| P15-GAP-0021 | Investigation detail, recurring issues, intake batch, audit trail, integration and system texts | Operations Manager, Data Steward, Auditor | Developer terms in business screens (tokens, tool calls, title-v1, fixture-offline, phase IDs); very long single pages with no progressive disclosure | NONBLOCKING_UX_PRODUCT_GAP | 5 |
| P15-GAP-0022 | Roles | Workforce Manager | No Workforce Manager role exists; its activities are split across Operations Manager, Technical Lead and Leadership | OBSERVATION_ROLE_MODEL | Owner decision; no role introduced |

**Optional visual preferences (not recorded as gaps):**
- duplicated y-axis tick labels when a chart's values are very small (`state-empty-other-org-portfolio`);
- wrapping inside narrow table columns.

**Proposed order if a UI/UX refinement is separately authorized:** 0017, 0018, 0019, then 0020 and 0021.
- None of these needs backend, schema or permission changes; each is a presentation change over existing authorized data.
- They are proposals only: nothing has been implemented.
