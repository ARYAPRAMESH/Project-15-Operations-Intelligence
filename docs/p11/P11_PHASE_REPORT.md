# P11 · Enterprise Qualification · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P11 — Enterprise Qualification (BR-021, BR-022, BR-024; VA-12, VA-14) |
| Authority | [Discussion #12](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/12); authorized by the P10 closure acceptance ([#11](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/11)) |
| Status | Final review: **PASS WITH ACCEPTED LIMITATIONS — SYNTHETIC QUALIFICATION ONLY**; baseline closure authorized subject to the mandatory evidence reconciliation, now completed and submitted ([`P11_REVIEW_RESPONSE.md`](P11_REVIEW_RESPONSE.md)). **Owner readiness disposition:** synthetic demonstration GO; real-data read-only pilot NO-GO; production NO-GO; live AI and live publication NOT AUTHORIZED. |
| Branch / base | `p11-enterprise-qualification` → `main` at accepted P10 closure `0cf60be` (accepted P10 main `c2d24b0`) |
| **Tested commit** | `aaea9e377743dcdb6e73fb06f36b09e361ddbf47` (`docs/evidence/p11/TESTED_COMMIT`). Supersedes the reviewed `bd6b1dd` after the mandatory evidence reconciliation: [`P11_REVIEW_RESPONSE.md`](P11_REVIEW_RESPONSE.md) |
| Repomix | `docs/evidence/p11/repomix-p11-aaea9e3.xml` · SHA-256 `e122b89ce7be52babc80b341ba8c6b6014749004feed2b7b409ed98f09eeaffb` (371 files, security check clean). Reviewed submission: `repomix-p11-bd6b1dd` · `9cb3aba7…d3d9` (357 files). |
| Migration chain | `0001` → `0011_p10`, unchanged. P11 adds no migration, application module, route, screen, role or business rule. |
| Environment | Single Windows host (16 logical CPUs): PostgreSQL 17, FastAPI API, durable worker, Next.js production build, Python 3.12. Synthetic data only. |

All results are developer-executed and have not been independently rerun by the reviewer. No live source, live AI provider, external transfer or credential was used. Governed publication (P10) stays **disabled** throughout P11.

## 1. Previous-phase Repomix gate

| Item | Status |
|---|---|
| Accepted predecessor | P10 accepted main `c2d24b0`; closure `0cf60be`; accepted-baseline Repomix `19051ebc…b19a` (349 files) |
| Gate | This branch starts from `0cf60be`. Before any change, the full cumulative suite and the carried P11 checks ran on that baseline. No mismatch with the accepted runtime was found. |
| P10 | Implemented and accepted for synthetic qualification only. It is **disabled by default** and stays disabled here (P11-S01, journey step `p11-manager-publication-disabled`). |

## 2. Reconciliation of the prepared P11 branch

The earlier `p11-qualification` branch (tested `531ffa4`, PR #11) was prepared on top of the then-unaccepted P09 branch, before P10 existed. It was **not merged**. A new branch from the accepted baseline carries forward only its P11 source:

| Carried path | Reconciliation |
|---|---|
| `backend/tests/test_p11_qualification.py` | **Corrected (P11-FIND-001, below).** Route discovery now reads the delivered API contract. The P10 routes join the read sweep, and a new cross-organization **write** sweep covers every state-changing route. The "write-back absent" check now reads "publication disabled by default". Every swept resource must exist, so no route is skipped silently. |
| `backend/tools/qualify_performance.py` | Unchanged; rerun on the accepted baseline |
| `backend/tools/qualify_recovery.py` | Unchanged; rerun (restores `0011_p10`) |
| `scripts/ui/specs/p11.json` | The 13 original steps are kept, and 6 steps added for feeder states the original walkthrough did not show: evidence drilldown, stale source, stale portfolio, provider degradation, P10 disabled, and offering-scope denial |
| Old docs and evidence | Not carried. They describe `531ffa4` on the P09 branch. They are rewritten here, and remain preserved on `p11-qualification`. |

**Preserved:** migration continuity (`0011_p10`), architecture, business functionality, authorization and tenant isolation, cumulative regression, publication disabled by default, and every accepted limitation and production gap.

### P11-FIND-001 — Cross-scope sweep completeness guard did not see any route

| Field | Disposition |
|---|---|
| Reproduction | `docs/evidence/p11/reconciliation/before-route-discovery.txt`. The carried guard enumerated `app.routes`. FastAPI 0.165 keeps included routers unflattened there, so `app.routes` holds 17 top-level entries and **0** ID routes. |
| Before result | The guard that "fails if a new route is not covered" was vacuous, as was the "no write-back route" check. Two P10 ID routes (`/publication/intents/{iid}`, `/attempts`) were outside the sweep, yet the test passed. |
| Classification | Confirmed current-phase defect in qualification evidence (no runtime behaviour affected) |
| Correction | Routes come from `app.openapi()`. Each check asserts that it sees the delivered API, and every swept resource must exist. |
| After result | Read sweep: **24/24** ID routes × 3 foreign roles → 403/404, with no ID echoed. Write sweep: **21** state-changing ID routes (strengthened to valid payloads after review; see `P11_REVIEW_RESPONSE.md` 3.1). The negative check (`reconciliation/after-guard-check.txt`) removes one route from each map, and the test now **fails**. |
| Disposition | Proposed closed |

## 3. Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| **P11-I01** upload → investigation → approval → intervention → follow-up | **Fresh journey** (`test_i01_fresh_business_journey`, added in the evidence reconciliation): a new upload is committed → an investigation cites that batch → review → decision → intervention completed → outcome submitted and approved by a second manager → traced back to the same batch. **Seeded trace:** `test_i01_cross_phase_trace` resolves the chain: approved outcome → frozen baseline plan (policy version) → improvement → intervention → decision → finding → investigation run (cut-off, policy) → evidence → source observations → committed import batches. Everything is in one organization, no evidence postdates the cut-off, each step is audited, and the chain is reachable through the API (manager) and read-only for the auditor. | **PASS** |
| **P11-S01** cross-scope, revoked grants, provider failure, safe external disable | **HTTP:** read sweep (section 2) and the **valid-payload write sweep**: 21 routes × 4 foreign roles → 403/404 (never 422), a capability holder reaching the organization-scope 404 on each route, every org-scoped demo record unchanged, and an authorized same-organization control (13 × 2xx, 8 × 409 business state); see `P11_REVIEW_RESPONSE.md` 3.1; an unauthenticated call → 401. **Revoked grant:** ending the leadership grant refuses export download, reviews and portfolio on the next request, and restoring it restores access. **Export:** scoped and refused after revocation. **External disable:** source adapters expose only `describe`/`fetch`; write-back configurations are refused (`WRITE_NOT_PERMITTED`); no write-back route exists. Publication is disabled by default: its four effect-producing endpoints → 409 `PUBLICATION_DISABLED`, and its only target is the synthetic target. **Worker:** a queued publication is blocked at the boundary when disabled (P10 `test_s02_*`). **Provider failure:** P04-F01 deterministic fallback, plus journey step `p11-auditor-provider-degradation`. **Source:** P09-S01/F01 (expired auth, throttling, unavailable source → blocked, no partial commit). | **PASS** |
| **P11-P01** representative concurrency and volume | Section 4. Recorded only; **no approved targets** (owner decision P11-Q1). | **RECORDED** |
| **P11-R01** backup → isolated restore → replay | Section 5. Tool result **PASS**. No approved recovery target (P11-Q1). | **PASS** (observed) |
| **P11-U01** multi-role walkthrough and final-stage gaps | 19/19 steps at 1440 px and 390 px (section 6). Gaps are reconciled in `docs/gap-analysis/FINAL_STAGE_RECONCILIATION.md`: **0 open acceptance defects**; production blockers listed separately from ranked non-blocking proposals. | **PASS** |
| **API boundary** | Section 7: liveness and readiness, correlation, log redaction, background restart | **PASS** |
| **Regression** | **158/158** backend tests (P00 2, P01 14, P02 18, P03 7, P04 10, P05 9, P06 9, P07 10, P08 12, P09 24, P10 37, P11 6); typecheck; production build; fresh stack | **PASS** |

## 4. Observed performance baseline (P11-P01)

These are observations, not targets (`docs/evidence/p11/performance-baseline.json`).

**Dataset:** 1,051 incidents, 360 cases, 6 offerings, about 90 days of synthetic history; 67 tables and 13,249 rows in total.

| Workload | Requests | Errors | p50 | p95 | Max |
|---|---|---|---|---|---|
| Read: 8 concurrent clients over 16 role-appropriate paths | 120 | 0 | 382 ms | 1,094 ms | 1,276 ms |
| Read during staged concurrent writes | 120 | 0 | 358 ms | 1,301 ms | 1,500 ms |

* **Throughput:** 17.0 requests/s.
* **Staged concurrent writes:** connector sync 202 in 992 ms; review preparation 201 in 1,506 ms; investigation request 202 in 363 ms. The background sync succeeded.
* **Query hot spots:** `/portfolio/summary` (p50 1,051 ms, p95 1,197 ms) and `/portfolio/signals` (p50 1,092 ms, p95 1,276 ms) compute as-of-cut-off metrics on request (accepted limitation P03-L7). Every other path has p95 ≤ 682 ms.
* **Memory (working set):** PostgreSQL 324 MB across 13 processes; Python (API and worker) 222 MB; Next.js 156 MB. CPU utilization was not sampled (P11-L24).

## 5. Observed recovery rehearsal (P11-R01)

These are observations, not targets (`docs/evidence/p11/recovery-rehearsal.json`).

| Step | Observed |
|---|---|
| Backup | `pg_dump` custom format, 1.13 MB, SHA-256 recorded, 1.46 s |
| Restore | Into the new isolated database `p15_restore`, 3.48 s; revision `0011_p10` = `0011_p10` |
| Reconciliation | All 67 tables' row counts equal; per-organization counts equal for 56 org-scoped tables; audit trail equal (count 50, max id and digest); 11 guard and immutability triggers equal |
| Replay | Watermark cleared on the restored database, then a full re-read of 1,050 rows: 1,049 replayed onto the restored identities, 1 rejected (foreign organization), **0 accepted**, no jobs pending; 6.05 s |
| Source | Unchanged by the replay |
| **Total** | **About 11.0 s** of observed recovery |

## 6. Multi-role walkthrough (P11-U01)

Every step was captured at desktop (1440 px) and narrow (390 px) width (`docs/evidence/p11/screenshots/`, `ui-journey.txt`).

| Step | Role and path | Shows | Result |
|---|---|---|---|
| p11-steward-intake | steward /intake | Data intake | PASS |
| p11-steward-integrations | steward /integrations | Read-only integration centre | PASS |
| p11-steward-stale-source | steward /integrations | **Stale** source against the freshness policy; no secret | PASS |
| p11-manager-portfolio | manager /portfolio | Executive dashboard | PASS |
| p11-manager-investigations | manager /investigations | Queue | PASS |
| p11-manager-evidence-drilldown | manager → investigation | **Evidence drilldown** (evidence read, evidence explorer) | PASS |
| p11-manager-decisions | manager /decisions | Decision inbox | PASS |
| p11-lead-interventions | offering lead /interventions | Scoped interventions | PASS |
| p11-lead-forbidden-offering | offering lead /portfolio/developer | **Out-of-scope offering refused** | PASS |
| p11-manager-improvements | manager /improvements | Improvements | PASS |
| p11-manager-workforce | manager /workforce | Coverage | PASS |
| p11-manager-publication-disabled | manager /publications | **P10 disabled**; no request action | PASS |
| p11-leader-reviews | leadership /leadership/reviews | Operating reviews | PASS |
| p11-auditor-audit | auditor /audit | Audit trail | PASS |
| p11-auditor-provider-degradation | auditor /ai-status | **Provider degradation**: deterministic fallback, endpoint not allowlisted, no secret | PASS |
| p11-system-status | admin /system | System status | PASS |
| p11-lead-denied-integrations | offering lead /integrations | **Role transition**: denied | PASS |
| p11-other-org-isolated | other organization /leadership/reviews | Isolated | PASS |
| p11-other-stale-portfolio | other organization /portfolio | **Stale data** state | PASS |

UI change in P11: **SKIP**. No screen was added or changed; only the walkthrough was extended.

## 7. API boundary probes

`docs/evidence/p11/runtime-probes.txt`, run against the running stack.

| Probe | Observed |
|---|---|
| `/health/live`, `/health/ready` | 200 / 200, `schema_revision 0011_p10` |
| Correlation | `X-Correlation-ID` on the response; the same ID in the API log; `correlation_id` in error bodies |
| Log redaction (API and worker logs) | 0 occurrences of the session token, the database password, the synthetic connector token, `Bearer ` or `Authorization` |
| Background restart | Worker stopped (0 processes); a sync requested meanwhile stays `queued`. After the restart it reaches `succeeded` in 5 s, with 0 jobs queued or running and a fresh heartbeat. |
| Source downtime | Synthetic only: P09-S01/F01. A live ServiceNow downtime test is unauthorized (P09-L20). |
| Deployment connectivity | The fresh-stack gate (migrate, seed, API, worker, web, readiness) passes on one host. Multi-host deployment is not run (P00-L1, P11-L24). |

## 8. Limitations, owner decisions and gaps

* **P11-Q1 (owner decision, open):** no approved p95 latency, throughput, RTO or RPO targets exist. Values are recorded only; the earlier question in #12 remains open.
* **Review dispositions:** P11-REV-001 (write qualification; P11 part met), P11-REV-002 (fresh journey; closed), P11-L25 (recovery content and isolation; production), P15-GAP-0025 (outcome self-approval; owner decision), P15-GAP-0007 retained.
* **P11-L24 (new limitation):** a single-host local environment; CPU not sampled; no multi-host, pilot-environment or live-source downtime run. The figures describe this machine only.
* **Gap analysis:** P11-FIND-001 is closed (above). P11-Q1 and P11-L24 are recorded. There are **no new non-blocking product gaps**. All retained gaps, limitations and production blockers stay as recorded (`docs/gap-analysis/FINAL_STAGE_RECONCILIATION.md`).

## 9. Evidence-based readiness recommendation (for the owner's go/no-go)

**Owner decision recorded (P11 final review):** continued synthetic demonstration **GO**; real-data read-only pilot **NO-GO**; production deployment **NO-GO**; live AI provider activation and live external publication **NOT AUTHORIZED**. The table below is the developer recommendation it confirmed.

| Decision | Recommendation | Basis |
|---|---|---|
| Continued synthetic demonstration and evaluation | **GO** | All acceptance checks pass; cross-organization isolation, revocation, recovery and restart are verified on synthetic data |
| Authorized **read-only** pilot on real data | **NO-GO until** P15-GAP-0009 and P07-L16 are corrected or decided, P15-GAP-0008 and P15-GAP-0016 are corrected, real identity is in place (P01-L3, P01-L4), and P11-Q1 targets are approved and measured in a representative environment | Open production blockers and dependencies |
| Production | **NO-GO** | The above, plus a container or deployment qualification (P00-L1) and live-source qualification (P09-L20) |
| Live publication (P10) | **Not applicable**: unauthorized; disabled | P10-L22 |

The owner signs the go/no-go. This report makes no production or commercial claim.

## 10. Phase closure details

| Item | Value |
|---|---|
| Predecessor | Accepted P10 main `c2d24b0`; closure `0cf60be` |
| Tested commit | `aaea9e377743dcdb6e73fb06f36b09e361ddbf47` (reviewed submission `bd6b1dd`) |
| Changed paths since the predecessor (runtime) | `backend/tests/test_p11_qualification.py`, `backend/tools/qualify_performance.py`, `backend/tools/qualify_recovery.py`, `scripts/ui/specs/p11.json` (no application code) |
| Result ledger | `docs/p11/P11_ACCEPTANCE_LEDGER.csv` |
| Gate | `phase-check p11` (publication flag unset): `RESULT tests=0 typecheck=0 stack=0 journey=0` |
| Exclusions | P10 activation; live integration, providers or credentials; numeric targets; product maturation workstreams; any correction of retained gaps |

## PHASE ACCEPTANCE

Scope: the original P11 contract. Exact commit and Repomix are above. Validations actually run: sections 3–7. **Acceptance blockers: none known.** Production blockers are listed separately and are not waived.

## GAP-ANALYSIS RECORDS

P11-FIND-001 (closed), P11-Q1 (owner decision), P11-L24 (limitation); NO_NEW_NONBLOCKING_GAPS for product functionality. The register stays authoritative: `docs/gap-analysis/GAP_REGISTER.csv`. Deferred entries leave P11's scope intact.

## CONTINUITY

P11 is the final engineering phase. After acceptance come baseline closure and the owner-signed go/no-go. Product maturation workstreams follow only after separate review and authorization.
