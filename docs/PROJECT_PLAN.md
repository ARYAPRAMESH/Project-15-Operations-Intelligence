# Project 15 · Operations Intelligence · Project plan

Implementation repository for **FDE-Projects-Infocreon / Project-15-Operations-Intelligence**.
Phase specifications, feeder documents and review discussions live in the upstream
[project discussions](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions).

## What this product does

Operations Intelligence helps IT service organizations turn incident and case data into
reviewed, evidence-backed management decisions:

1. Import incident/case data (CSV/XLSX, later a read-only ServiceNow connector).
2. Show which service offerings need review, with trustworthy SLA, backlog and trend metrics.
3. Let a bounded, read-only AI investigator propose evidence-cited explanations.
4. Let managers approve, revise, reject, delegate or defer findings and assign interventions.
5. Measure whether interventions actually improved outcomes.
6. Support workforce coverage and leadership planning without automated staffing decisions.

Core principles: strict organization scoping, deny-by-default grants, versioned and audited
changes, and independent human authority over every decision.

**Stack:** PostgreSQL · Alembic · Python API + worker · Next.js web UI.

## Phase plan

| Phase | Upstream discussion | Scope | Branch | Status |
|---|---|---|---|---|
| P00 | [#1](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/1) | Enterprise stack foundation and source acceptance | `p00-foundation` | Accepted |
| P01 | [#2](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/2) | Organization, identity and service management | `p01-identity-service-management` | Accepted |
| P02 | [#3](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/3) | Operational data management | `p02-operational-data` | Accepted |
| P03 | [#4](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/4) | Portfolio Intelligence Centre | `p03-portfolio-intelligence` | Accepted |
| P04 | [#5](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5) | Agentic Investigation Centre | `p04-agentic-investigation` | Accepted |
| P05 | [#6](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/6) | Management Decision Centre | `p05-management-decisions` | Accepted |
| P06 | [#7](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/7) | Continuous Improvement Centre | `p06-continuous-improvement` | Accepted |
| P07 | [#8](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/8) | Workforce Intelligence | `p07-workforce-intelligence` | Accepted |
| P08 | [#9](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/9) | Leadership and Planning Centre | `p08-leadership-planning` | Accepted |
| P09 | [#10](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/10) | Enterprise Integration Centre | `p09-enterprise-integration` | Accepted |
| P10 | [#11](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/11) | Governed Automation (optional, disabled unless approved) | `p10-governed-automation` | Accepted (synthetic qualification only; disabled by default) |
| P11 | [#12](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/12) | Enterprise Qualification | `p11-enterprise-qualification` | Submitted for review (qualification evidence) |

Phases run strictly in order. Each phase starts from the previous accepted commit and its
fresh Repomix snapshot, and closes only after maintainer review.

## Gap register

Out-of-scope observations are tracked in `docs/gap-analysis/GAP_REGISTER.csv`
(initialized during P00 from the Set 04 starter).

## Standing Product Lead decisions (Discussion #1, 7 Dec 2026)

- **P00**: commit v0.2.0 baseline unchanged after checksum verification, then sanitized Repomix and runtime validation.
- **P01**: resolver relationships are effective-dated; audit history alone is insufficient.
- **P02**: equal-version conflicts are preserved, held and shown for steward review without overriding the accepted projection; no extra manual resolution workflow.
- **P03**: configurable, versioned *synthetic* SLA policies, priority targets and pause rules, clearly distinguished from approved production policy.
- **P04**: configurable LLM provider architecture with a fixture adapter; no provider-specific dependencies or credentials in business logic; live validation separately authorized.
- **P05**: no reopening of cancelled/closed interventions; terminal states are final.
- **P06**: follow-up windows, minimum samples and evidence eligibility configurable in the measurement policy; insufficient/incompatible evidence is inconclusive.
- **P07**: supplied synthetic coverage fixture plus supplementary synthetic roster/skills fixtures; P02 intake contract not expanded.
- **P08**: CSV export for initial delivery; PDF export is an optional enhancement.
- **P09**: deterministic synthetic adapter evidence; live ServiceNow access separately approved.
- **P10**: **not authorized**; external write-back stays disabled; the product is read-only toward authoritative sources.
- **P11**: record observed performance and recovery baselines during implementation; numeric targets agreed before qualification.

Each phase closes only through the formal acceptance gate before the next starts.
