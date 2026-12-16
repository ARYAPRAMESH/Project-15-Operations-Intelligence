# P04 · Agentic Investigation Centre · Phase report

| Field | Value |
|---|---|
| Phase post | [Discussion #5](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5) |
| Status | Implemented and validated offline. **Submitted for review; depends on P00–P03 acceptance** (stacked branch). |
| Branch / base | `p04-agentic-investigation` → base `p03-portfolio-intelligence` |
| **Tested commit** | `08c10f414267040e5d456f1d94d9d6e75cd3453b` |
| Repomix | `docs/evidence/p04/repomix-p04-08c10f4.xml` · SHA-256 `799bc22931d1fa4fe07904a6dd2002d83db8f66f04a88767822941ac8258d069` (144 files, security check clean) |
| Migration head | `0005_p04` |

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

## Limitations and disposition requests

* **Live provider validation was not run**, because it is not authorized. The generic HTTP adapter is verified only against a loopback contract server. Enabling `live-http` requires an approved endpoint in `AI_ENDPOINTS` and `P15_LLM_API_KEY` in the deployment environment.
* The offline fixture investigator applies fixed rules. It demonstrates the guardrails and the contract, not model reasoning quality. Evaluation against a manual baseline over the identity and developer fixtures is recorded for live validation.
* Hypotheses are stored inside the revision content (each with supporting and opposing references and a status) rather than in a separate table, so they version with the finding.

**GAP-ANALYSIS RECORDS:** NO_NEW_NONBLOCKING_GAPS.
**CONTINUITY:** next is P05 (stacked branch `p05-management-decisions`).
