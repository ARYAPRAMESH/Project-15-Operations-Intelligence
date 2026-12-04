# Project 15 · Operations Intelligence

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
| P00 | [#1](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/1) | Enterprise stack foundation and source acceptance | `p00-foundation` | Not started |
| P01 | [#2](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/2) | Organization, identity and service management | `p01-identity-service-management` | Not started |
| P02 | [#3](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/3) | Operational data management | `p02-operational-data` | Not started |
| P03 | [#4](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/4) | Portfolio Intelligence Centre | `p03-portfolio-intelligence` | Not started |
| P04 | [#5](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5) | Agentic Investigation Centre | `p04-agentic-investigation` | Not started |
| P05 | [#6](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/6) | Management Decision Centre | `p05-management-decisions` | Not started |
| P06 | [#7](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/7) | Continuous Improvement Centre | `p06-continuous-improvement` | Not started |
| P07 | [#8](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/8) | Workforce Intelligence | `p07-workforce-intelligence` | Not started |
| P08 | [#9](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/9) | Leadership and Planning Centre | `p08-leadership-planning` | Not started |
| P09 | [#10](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/10) | Enterprise Integration Centre | `p09-enterprise-integration` | Not started |
| P10 | [#11](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/11) | Governed Automation (optional, disabled unless approved) | `p10-governed-automation` | Not started |
| P11 | [#12](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/12) | Enterprise Qualification | `p11-enterprise-qualification` | Not started |

Phases run strictly in order. Each phase starts from the previous accepted commit and its
fresh Repomix snapshot, and closes only after maintainer review.

## Gap register

Out-of-scope observations are tracked in `docs/gap-analysis/GAP_REGISTER.csv`
(initialized during P00 from the Set 04 starter).
