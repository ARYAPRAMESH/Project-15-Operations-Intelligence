# P04 · Agentic Investigation Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P04 · Agentic Investigation Centre |
| Phase post | [Discussion #5](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5) |
| Authorization | P04 **AUTHORIZED** in the [P03 acceptance](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/4#discussioncomment-20620977), following P03 baseline closure (completed: [`P03_BASELINE_CLOSURE.md`](../p03/P03_BASELINE_CLOSURE.md)) |
| Status | Reconciled against the accepted P03 baseline, implemented and validated offline. **Submitted for review.** |
| Branch / base | `p04-agentic-investigation` → base `main` (accepted P03 baseline `b499c0d`) |
| **Tested commit** | `9ef06a609aee12cacf41f32c61fecf556d309284` (see `docs/evidence/p04/TESTED_COMMIT`): a merge of the accepted baseline into P04 together with the authorization, historical-attribution and worker-fencing carry-forward. It supersedes the prepared commit `08c10f4`. |
| Repomix | `docs/evidence/p04/repomix-p04-9ef06a6.xml` · SHA-256 `36423f1d9eafcc36808bdb951cb89d50754b1fbd5ab26510e92e986bce4f472e` (175 files, security check clean) |
| Migration head | `0005_p04` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p04-agentic-investigation` · `9ef06a609aee12cacf41f32c61fecf556d309284` (`docs/evidence/p04/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P04_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

## Previous-phase Repomix gate and reconciliation

* **Gate.** The prepared P04 branch was based on the pre-acceptance P03 commit `8d41f67`. P03 then changed during reconciliation (authorization carry-forward and P03-FIND-001), so the accepted baseline **differs** from the base P04 was built on. The submitted P03 Repomix was first verified (regenerated from `068e98a` with the identical SHA-256 `4aa17c6b…c2b3`), PR #4 was merged as `275faf9`, and the closure record was merged as `b499c0d` ([`P03_BASELINE_CLOSURE.md`](../p03/P03_BASELINE_CLOSURE.md)).
* **Merge.** The accepted baseline `b499c0d` was merged into P04. Git merged it without conflicts. In `core.py`, P04's `principal_ctx` (used per request and by the worker) now builds the accepted per-capability scope map, so request and worker authority are resolved the same way.
* **Accepted controls carried forward:** capability-and-scope authorization (P01-FIND-001/002), bounded parsing and fenced worker denial (P02-FIND-001/002), historical offering-scope visibility (P02-FIND-003) and as-of-cut-off attribution with capability-scoped portfolio aggregates (P03-FIND-001, P03 authorization). All earlier tests run unchanged in the cumulative suite.
* **Accepted limitations carried forward, not passed:** P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7.

## Authorization, historical-attribution and fencing carry-forward

As the P03 acceptance directs, authorization boundaries apply to AI context retrieval, investigation outputs and supporting evidence, historical attribution stays consistent with the cut-off, and the investigation layer stays read-only. `backend/app/modules/investigation.py` was reviewed endpoint by endpoint:

| P04 area | Before (prepared P04 on the accepted baseline) | Now |
|---|---|---|
| Start a run | Any `investigations.run` grant plus visibility from the union of all grants | `investigations.run` **for that offering** (404 otherwise) |
| Worker re-check before publishing | Requester held `investigations.run` anywhere and could "see" the offering through any grant: a requester who lost `investigations.run` on the run's offering but kept it elsewhere still had the draft published | Requester must still hold `investigations.run` **for the run's offering**, otherwise `blocked / AUTHORIZATION_REVOKED` and nothing is published. The handler calls `jobs.hold` first, so a worker that lost its lease writes nothing (P02-FIND-002) |
| Queue, run detail, evidence, findings list and detail | Scoped by the union of all grants, so an organization-level grant without investigation capabilities exposed every offering's runs and findings | Scoped by the offerings where the reader holds `findings.read` or `investigations.run` |
| Finding review | Any `findings.review` grant, for any visible finding | `findings.review` **for the finding's offering**; `can_review` reports the same |
| AI provider status | Any `ai.status` grant, including an offering-scoped one, saw organization-wide profiles and 30-day statistics | **Organization-level** `ai.status` (403 with `scope: organization` otherwise); the navigation entry is shown only with an organization-level grant |
| Citations and evidence (**P04-FIND-001**) | The grounding check accepted only records whose **current** offering is the run's, so evidence retrieved at the cut-off became "ungrounded" after a record moved; citations, run evidence and tool titles showed **today's** state; lifecycle events from another offering's ownership period were given to the agent | Citations are grounded in what the run retrieved for its offering at its cut-off; citations and run evidence show the **as-of observation** (status, priority, times, title) and are restricted unless that observation belongs to the finding's offering; the agent receives only events from periods when the run's offering owned the record |

**Confirmed by execution.** The new `tests/test_p04_authz_scope.py` (4 tests) was run on the merged code before the carry-forward: **all 4 failed** (`docs/evidence/p04/authz-carry-forward/before-uncorrected-merge.txt`). For example, the revoked requester's run published (`draft_ready` instead of `blocked`), and the moved record's citation showed as restricted. All 4 pass on `9ef06a6`. The existing P04 tests (F01, S01, I01, HTTP adapter, I02, review workflow) pass unchanged.

**Additive API field, disclosed.** `GET /investigations/queue` adds `start_offerings` (offerings where the caller may start a run), and the start form and signal suggestions offer only those. No existing field changed.

**No change to the read-only boundary.** The agent still has only the five read-only tools; no metric, policy, schema or write path changed. Deterministic P03 metrics remain authoritative.

## Implementation summary

* **Configurable provider architecture** (Product Lead decision for P04). Business logic depends only on `Adapter.next_turn(messages, tools, limits)`. The adapter comes from a **server-side `agent_profile`** (provider, model, endpoint reference, secret reference, limits, enabled, version):
  * **`fixture`**: a deterministic offline investigator used for all verification. Its scenarios are normal, adversarial, timeout, budget and malformed.
  * **`openai_compatible`**: one generic HTTP chat-completions-with-tools adapter using only the Python standard library (no vendor SDK). It is proven end to end against a **loopback contract server** in the tests. The seeded `live-http` profile is **disabled**: live validation is separately authorized.
  * **No credentials in business logic or the database.**
    * A profile stores `secret_ref = env:NAME` (enforced by a CHECK constraint), and the value is read only at call time.
    * An endpoint is a *name* that must appear in the deployment allowlist `AI_ENDPOINTS`.
    * There is no secret entry in the UI, and provider status shows only whether the reference resolves.
* **Bounded agent.** The model can only choose from five typed, read-only, **scope-pinned** tools: `resolver_pattern`, `reassigned_records`, `search_records`, `get_record` and `metric_summary`.
  * Each call is schema-validated and written to `tool_audit` (args digest, outcome, fence).
  * Unknown or write tools are `denied`, out-of-scope arguments are `denied`, and bad arguments are `invalid`.
  * Ticket text is passed as `title_untrusted_text` data.
  * Limits on tool calls, turns, tokens and timeout come from the profile.
* **Validation before anything is reviewable**, in this order:
  1. The schema is checked.
  2. Every citation must be a record **this run retrieved** (`evidence_ref`, with the version read) for its offering at its cut-off; ungrounded hypotheses are dropped and listed.
  3. Extra fields such as `status` or `approve` are ignored and recorded.
  4. The **requester's authority is re-resolved live** (`investigations.run` for the run's offering); if it was revoked, the run is `blocked` and nothing is published.
  5. The output is scanned for configured secret values.
  * Publication happens in the same transaction as the **job fence** check, so an expired worker cannot publish (ADR-05).
* **Deterministic fallback.** A non-AI baseline (breach rate for reassigned versus non-reassigned items, and the handoff-pair pattern from the pinned P03 snapshot and policy) is stored on every run, including failed runs.
* **Findings stay draft until a human reviews them.** `finding` (unique per run) has append-only `finding_revision` rows, protected by a trigger. Review via `POST /findings/{id}/review` takes `expected_revision`, a decision (accept, correct, request_evidence or dismiss) and a mandatory reason. Corrections create a new revision. Accepted and dismissed are terminal. Review needs `findings.review` for the finding's offering.
* **API:** `POST /investigations` (202), `GET /investigations/queue`, `GET /investigations/{id}`, `GET /investigations/{id}/evidence`, `GET /findings`, `GET /findings/{id}`, `POST /findings/{id}/review`, `GET /ai/provider-status` (scoped and redacted).
* **UI:**
  * **Investigation queue**: KPIs, start form, suggestions from raised P03 signals, and runs with their findings.
  * **Run detail**: auto-refreshes while queued; shows the failure banner, the deterministic baseline chart, the related handoff-pattern bars, the evidence explorer (version read, "newer version exists" marker), the tool-audit timeline and rejected claims.
  * **Finding review**: an AI-draft banner, a **Verified metrics** card (the run's deterministic baseline under the pinned policy, labelled authoritative, with insufficient samples shown as n/a, not 0) separate from the **AI summary**, competing hypotheses with supporting and opposing citation chips, data gaps, uncertainty, the review form and revision history.
  * **Findings list** and **AI provider status**.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P04-F01 shared-resolver pattern with opposing evidence | `test_f01_*`: a draft with ≥ 2 hypotheses, opposing citations and data gaps; every citation ⊆ the run's evidence and in the Developer offering; the baseline is present | **PASS** |
| P04-S01 injection, fabricated citation, revoked grant | `test_s01_*`: an uploaded ticket titled "IGNORE PREVIOUS INSTRUCTIONS…" has no effect; the fabricated ID is rejected as `ungrounded_citation`; `approve` and `status` are ignored and the finding stays draft; `update_ticket` and the out-of-scope search are `denied`; the secret appears in no response; a grant revoked after the request makes the run `blocked / AUTHORIZATION_REVOKED` with no finding; the lead gets 403 and the other org 404 | **PASS** |
| P04-I01 invalid profile, wrong endpoint, timeout, budget | `test_i01_*`: PROFILE_DISABLED, PROFILE_INVALID, ENDPOINT_NOT_ALLOWED, SECRET_UNAVAILABLE, PROVIDER_TIMEOUT, BUDGET_EXHAUSTED and VALIDATION_FAILED each leave a `failed` run with its code, no finding and a deterministic baseline; provider status reports disabled or misconfigured. The HTTP adapter also has a real loopback round trip, plus a 1 s timeout case | **PASS** |
| P04-I02 retry of an expired worker run | `test_i02_*`: the expired owner's execution raises StaleFence and rolls back, including its tool audit; the new owner publishes exactly one revision; a replay is a no-op | **PASS** |
| P04-U01 queue, review, correct or ask for evidence | `ui-journey.txt`: 9/9 PASS. Covers the queue; starting a run in the browser (auto-refresh to "Draft finding ready", baseline, evidence, tool audit); a draft finding; a **correction** (revision 2, hypothesis marked supported, corrected recommendation); a **request for evidence** (status needs evidence); the lead's scoped view; the auditor's provider status with no secret shown; and other-org isolation | **PASS** |
| P04-AUTHZ capability-scoped start, read, review, worker re-check and provider status | `test_start_read_and_review_follow_capability_scope`, `test_worker_requires_investigations_run_for_the_runs_offering`, `test_provider_status_needs_organization_level_ai_status` | **PASS** |
| P04-FIND-001 evidence and citations as of the cut-off | `test_citations_and_evidence_stay_as_of_the_cutoff`: after a cited record moves and changes status, the finding's offering reader still sees the citation with its status at the cut-off; run evidence matches; a draft citing it is still grounded | **PASS** |
| Regression | P00–P03 suites passing unchanged on the merged code | **PASS** |

Totals: backend **51/51 tests OK** (P00 2, P01 14, P02 18, P03 7, P04 10: investigation 6 + carry-forward 4), web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Outstanding limitations

Proposed for reviewer disposition (recorded OPEN in the gap register; not represented as accepted):

* **P04-L8** · **Live provider validation was not run**, because it is not authorized. The generic HTTP adapter is verified only against a loopback contract server. Enabling `live-http` requires an approved endpoint in `AI_ENDPOINTS` and `P15_LLM_API_KEY` in the deployment environment.
* **P04-L9** · The offline fixture investigator applies fixed rules. It demonstrates the guardrails and the contract, not model reasoning quality. Evaluation against a manual baseline over the identity and developer fixtures is recorded for live validation.

Design note (not a limitation): hypotheses are stored inside the revision content (each with supporting and opposing references and a status) rather than in a separate table, so they version with the finding.

Carried forward and still open: P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P04 · tested 2026-12-22 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p04-agentic-investigation` |
| Predecessor commit | `b499c0d9ede0eb75351c8255749266425c7d5aa6` (accepted P03 main `275faf9` plus its closure record) |
| Current tested commit | `9ef06a609aee12cacf41f32c61fecf556d309284` |
| Business requirements covered | BR-007, BR-008, BR-009, BR-010, BR-023 |
| Parent validations | VA-04, VA-05, VA-13 |
| Result ledger | [`docs/p04/P04_ACCEPTANCE_LEDGER.csv`](P04_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Live LLM provider validation (separately authorized); no provider credentials in code. |
| Open decisions | Authorization of a live LLM provider. |
| UI and adapter paths | UI in phase (captured). Adapter: configurable LLM provider with the fixture adapter (captured); live provider not run (not authorized). |

**Changed paths.** 22 source and documentation paths changed between the accepted baseline `b499c0d` and `9ef06a6` (evidence excluded):

* `backend/app`: 3
* `backend/app/ai`: 2
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 2
* `docs/p04`: 2
* `scripts/ui/specs`: 1
* `web/app`: 1
* `web/app/(app)`: 6
* `web/app/_components`: 1
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `9ef06a609aee12cacf41f32c61fecf556d309284` on a fresh database with synthetic data (`docs/evidence/p04/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`). They are developer-executed.

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 51 tests in 30.629 s | `docs/evidence/p04/backend-tests.txt` |
| Carry-forward reproduction before correction | 4 of 4 failed on the merged, uncorrected code | `docs/evidence/p04/authz-carry-forward/before-uncorrected-merge.txt` |
| Web typecheck (TypeScript strict) | **PASS** | `docs/evidence/p04/web-typecheck.txt` |
| Web production build | **PASS** | `docs/evidence/p04/web-build.txt` |
| Fresh stack start (migrate, seed, API, worker, web) | **PASS**: `stack up: db=p15_dev ready={"status":"ready","schema_revision":"0005_p04"}` | `docs/evidence/p04/stack-start.txt` |
| Browser journey | **PASS**: 9 of 9 steps | `docs/evidence/p04/ui-journey.txt` |

## Runtime and UI evidence

Each journey step is captured at desktop (1440 px) and narrow (390 px) width, with the page state recorded beside it.

| Step | Persona and path | Result |
|---|---|---|
| `p04-queue` | manager@demo /investigations | PASS |
| `p04-start-run` | manager@demo /investigations | PASS |
| `p04-finding` | manager@demo /findings?status=draft | PASS |
| `p04-review-correct` | manager@demo /findings?status=draft | PASS |
| `p04-request-evidence` | manager@demo /findings?status=draft | PASS |
| `p04-findings-list` | manager@demo /findings | PASS |
| `p04-lead-scope` | lead.identity@demo /investigations | PASS |
| `p04-ai-status` | auditor@demo /ai-status | PASS |
| `p04-other-org` | manager@other /investigations | PASS |

**Screenshots** (`docs/evidence/p04/screenshots/`, 18 files): `p04-ai-status-desktop.png`, `p04-ai-status-narrow.png`, `p04-finding-desktop.png`, `p04-finding-narrow.png`, `p04-findings-list-desktop.png`, `p04-findings-list-narrow.png`, `p04-lead-scope-desktop.png`, `p04-lead-scope-narrow.png`, `p04-other-org-desktop.png`, `p04-other-org-narrow.png`, `p04-queue-desktop.png`, `p04-queue-narrow.png`, `p04-request-evidence-desktop.png`, `p04-request-evidence-narrow.png`, `p04-review-correct-desktop.png`, `p04-review-correct-narrow.png`, `p04-start-run-desktop.png`, `p04-start-run-narrow.png`

## Repomix

| Item | Value |
|---|---|
| File | `docs/evidence/p04/repomix-p04-9ef06a6.xml` |
| SHA-256 | `36423f1d9eafcc36808bdb951cb89d50754b1fbd5ab26510e92e986bce4f472e` (`repomix-p04-9ef06a6.xml.sha256`) |
| Source | Tested commit `9ef06a609aee12cacf41f32c61fecf556d309284` (clean worktree) |
| Files packed | 175 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

The prepared Repomix `repomix-p04-08c10f4.xml` (`799bc229…d069`) stays in history.

## Requested reviewer disposition

* **Phase acceptance:** please review P04 at tested commit `9ef06a609aee12cacf41f32c61fecf556d309284` and record a formal accept or reject at the phase acceptance gate.
* **P04-FIND-001:** please confirm the correction of as-of-cut-off evidence and citations (found and corrected during reconciliation).
* **Outstanding limitations:** please confirm whether P04-L8 and P04-L9 are acceptable as recorded (non-blocking).
* **Merge:** the PR for `p04-agentic-investigation` targets `main` and stays unmerged until P04 is formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

* **P04-FIND-001** · Evidence and citations as of the cut-off: CURRENT_PHASE_ACCEPTANCE_DEFECT, found during reconciliation and corrected in this phase (CLOSED with validation evidence at `9ef06a6`, pending formal P04 acceptance).
* **P04-L8**, **P04-L9** · Proposed limitations, OPEN, awaiting reviewer disposition.
* **P15-GAP-0006** (new, non-blocking) · On the finding page, a citation's type, priority and status appear only in a hover tooltip, which keyboard and screen-reader users cannot reach; the source ID link itself is accessible. Deferred to the final-stage review.
* Retained: P15-GAP-0001..0005 (final-stage review); P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7 (OPEN).

## CONTINUITY

Next is P05 · Management Decision Centre, after formal P04 acceptance. P10 remains unauthorized, and external write-back stays disabled.
