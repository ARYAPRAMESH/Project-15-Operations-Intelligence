# P04 · Agentic Investigation Centre · Phase report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase | P04 · Agentic Investigation Centre |
| Phase post | [Discussion #5](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5) |
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P03 acceptance** (stacked branch). |
| Branch / base | `p04-agentic-investigation` → base `p03-portfolio-intelligence` |
| **Tested commit** | `08c10f414267040e5d456f1d94d9d6e75cd3453b` |
| Repomix | `docs/evidence/p04/repomix-p04-08c10f4.xml` · SHA-256 `799bc22931d1fa4fe07904a6dd2002d83db8f66f04a88767822941ac8258d069` (144 files, security check clean) |
| Migration head | `0005_p04` |


## Submission checklist

These are the required contents of a phase completion submission (Product Lead clarifications · RealRails FDE v1.3.4).

| # | Required content | Where |
|---|---|---|
| 1 | Repository URL | Table above: https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| 2 | Phase and implementation status | Table above (Phase, Status) |
| 3 | Branch and exact tested commit | `p04-agentic-investigation` · `08c10f414267040e5d456f1d94d9d6e75cd3453b` (`docs/evidence/p04/TESTED_COMMIT`) |
| 4 | Implementation summary | [Implementation summary](#implementation-summary) |
| 5 | Requirement and acceptance coverage | [Acceptance coverage](#acceptance-coverage) |
| 6 | Actual validation results | [Actual validation results](#actual-validation-results) |
| 7 | Runtime and UI evidence | [Runtime and UI evidence](#runtime-and-ui-evidence) |
| 8 | Fresh sanitized Repomix and its checksum | [Repomix](#repomix) |
| 9 | Outstanding limitations and requested reviewer disposition | [Outstanding limitations](#outstanding-limitations) · [Requested reviewer disposition](#requested-reviewer-disposition) |
| — | Synthetic data only | All data is synthetic; no customer information, enterprise credentials or confidential operational records |
| — | Result ledger and closure details | [Phase closure details](#phase-closure-details) · `P04_ACCEPTANCE_LEDGER.csv` |
| — | Gap-analysis records | [GAP-ANALYSIS RECORDS](#gap-analysis-records) (`docs/gap-analysis/`) |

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
  2. Every citation must be a record **this run retrieved** (`evidence_ref`, with the version read) and still in scope; ungrounded hypotheses are dropped and listed.
  3. Extra fields such as `status` or `approve` are ignored and recorded.
  4. The **requester's authority is re-resolved live**; if it was revoked, the run is `blocked` and nothing is published.
  5. The output is scanned for configured secret values.
  * Publication happens in the same transaction as the **job fence** check, so an expired worker cannot publish (ADR-05).
* **Deterministic fallback.** A non-AI baseline (breach rate for reassigned versus non-reassigned items, and the handoff-pair pattern from the pinned P03 snapshot and policy) is stored on every run, including failed runs.
* **Findings stay draft until a human reviews them.** `finding` (unique per run) has append-only `finding_revision` rows, protected by a trigger. Review via `POST /findings/{id}/review` takes `expected_revision`, a decision (accept, correct, request_evidence or dismiss) and a mandatory reason. Corrections create a new revision. Accepted and dismissed are terminal. Only operations managers review.
* **API:** `POST /investigations` (202), `GET /investigations/queue`, `GET /investigations/{id}`, `GET /investigations/{id}/evidence`, `GET /findings`, `GET /findings/{id}`, `POST /findings/{id}/review`, `GET /ai/provider-status` (scoped and redacted).
* **UI:**
  * **Investigation queue**: KPIs, start form, suggestions from raised P03 signals, and runs with their findings.
  * **Run detail**: auto-refreshes while queued; shows the failure banner, the deterministic baseline chart, the related handoff-pattern bars, the evidence explorer (version read, "newer version exists" marker), the tool-audit timeline and rejected claims.
  * **Finding review**: an AI-draft banner, competing hypotheses with supporting and opposing citation chips, data gaps, uncertainty, the review form and revision history.
  * **Findings list** and **AI provider status**.

## Acceptance coverage

| Check | Evidence | Result |
|---|---|---|
| P04-F01 shared-resolver pattern with opposing evidence | `test_f01_*`: a draft with ≥ 2 hypotheses, opposing citations and data gaps; every citation ⊆ the run's evidence and in the Developer offering; the baseline is present | **PASS** |
| P04-S01 injection, fabricated citation, revoked grant | `test_s01_*`: an uploaded ticket titled "IGNORE PREVIOUS INSTRUCTIONS…" has no effect; the fabricated ID is rejected as `ungrounded_citation`; `approve` and `status` are ignored and the finding stays draft; `update_ticket` and the out-of-scope search are `denied`; the secret appears in no response; a grant revoked after the request makes the run `blocked / AUTHORIZATION_REVOKED` with no finding; the lead gets 403 and the other org 404 | **PASS** |
| P04-I01 invalid profile, wrong endpoint, timeout, budget | `test_i01_*`: PROFILE_DISABLED, PROFILE_INVALID, ENDPOINT_NOT_ALLOWED, SECRET_UNAVAILABLE, PROVIDER_TIMEOUT, BUDGET_EXHAUSTED and VALIDATION_FAILED each leave a `failed` run with its code, no finding and a deterministic baseline; provider status reports disabled or misconfigured. The HTTP adapter also has a real loopback round trip, plus a 1 s timeout case | **PASS** |
| P04-I02 retry of an expired worker run | `test_i02_*`: the expired owner's execution raises StaleFence and rolls back, including its tool audit; the new owner publishes exactly one revision; a replay is a no-op | **PASS** |
| P04-U01 queue, review, correct or ask for evidence | `ui-journey.txt`: 9/9 PASS. Covers the queue; starting a run in the browser (auto-refresh to "Draft finding ready", baseline, evidence, tool audit); a draft finding; a **correction** (revision 2, hypothesis marked supported, corrected recommendation); a **request for evidence** (status needs evidence); the lead's scoped view; the auditor's provider status with no secret shown; and other-org isolation | **PASS** |
| Regression | P00–P03 suites passing | **PASS** |

Totals: backend **26/26 tests OK**, web typecheck and production build OK, UI journey **9/9 PASS** at 1440 px and 390 px.

## Outstanding limitations

* **Live provider validation was not run**, because it is not authorized. The generic HTTP adapter is verified only against a loopback contract server. Enabling `live-http` requires an approved endpoint in `AI_ENDPOINTS` and `P15_LLM_API_KEY` in the deployment environment.
* The offline fixture investigator applies fixed rules. It demonstrates the guardrails and the contract, not model reasoning quality. Evaluation against a manual baseline over the identity and developer fixtures is recorded for live validation.
* Hypotheses are stored inside the revision content (each with supporting and opposing references and a status) rather than in a separate table, so they version with the finding.


## Phase closure details

| Item | Value |
|---|---|
| Phase ID and date | P04 · tested 2026-12-16 |
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Branch | `p04-agentic-investigation` |
| Predecessor commit | `d2a27dfd5271493adb12df23a396279e77624419` (P03 tested commit; submitted, awaiting formal acceptance) |
| Current tested commit | `08c10f414267040e5d456f1d94d9d6e75cd3453b` |
| Business requirements covered | BR-007, BR-008, BR-009, BR-010, BR-023 |
| Parent validations | VA-04, VA-05, VA-13 |
| Result ledger | [`docs/p04/P04_ACCEPTANCE_LEDGER.csv`](P04_ACCEPTANCE_LEDGER.csv): one row per acceptance check; status PASS / FAIL / BLOCKED / NOT_RUN |
| Explicit exclusions | Live LLM provider validation (separately authorized); no provider credentials in code. |
| Open decisions | Authorization of a live LLM provider. |
| UI and adapter paths | UI in phase (captured). Adapter: configurable LLM provider with the fixture adapter (captured); live provider not run (not authorized). |

**Changed paths.** 20 source and documentation paths changed between the predecessor tested commit `d2a27df` and `08c10f4` (evidence excluded):

* `backend/app`: 3
* `backend/app/ai`: 2
* `backend/app/modules`: 2
* `backend/migrations/versions`: 1
* `backend/tests`: 1
* `docs/p03`: 1
* `scripts/ui/specs`: 1
* `web/app`: 1
* `web/app/(app)`: 6
* `web/app/_components`: 1
* `web/app/_lib`: 1

## Actual validation results

These were run against the tested commit `08c10f414267040e5d456f1d94d9d6e75cd3453b` on a fresh database with synthetic data (`docs/evidence/p04/summary.txt`: `RESULT tests=0 typecheck=0 stack=0 journey=0`).

| Check | Result | Evidence |
|---|---|---|
| Backend test suite (cumulative regression of all earlier phases included) | **PASS**: 26 tests in 5.313 s | `docs/evidence/p04/backend-tests.txt` |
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
| File | `docs/evidence/p04/repomix-p04-08c10f4.xml` |
| SHA-256 | `799bc22931d1fa4fe07904a6dd2002d83db8f66f04a88767822941ac8258d069` (`repomix-p04-08c10f4.xml.sha256`) |
| Source | Tested commit `08c10f414267040e5d456f1d94d9d6e75cd3453b` |
| Files packed | 144 |
| Security scan | clean (no suspicious files) |
| Sanitization | Runtime paths and user names replaced in evidence; synthetic data only; no credentials |

## Requested reviewer disposition

* **Phase acceptance:** please review P04 at tested commit `08c10f414267040e5d456f1d94d9d6e75cd3453b` and record a formal accept or reject at the phase acceptance gate.
* **Outstanding limitations:** please confirm each item under *Outstanding limitations* is acceptable as recorded (non-blocking).
* **Merge:** the PR for `p04-agentic-investigation` is stacked on the preceding phase. It stays unmerged until that phase and this one are formally accepted.

## PHASE ACCEPTANCE

* **Acceptance blockers:** none known. All required checks above pass.
* **Phase gate:** awaiting the Product Lead's formal acceptance. Approval in this report is not assumed.

## GAP-ANALYSIS RECORDS

NO_NEW_NONBLOCKING_GAPS. No functional, security or data-integrity defects are open for this phase.

## CONTINUITY

next is P05 (stacked branch `p05-management-decisions`).
