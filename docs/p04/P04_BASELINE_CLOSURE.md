# P04 · Source-baseline closure record

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Review decision | **P04 · PASS WITH ACCEPTED LIMITATIONS** · [Product Lead phase review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5#discussioncomment-20622724) |
| Submission | [P04 completion](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/5#discussioncomment-20622091) |
| Accepted predecessor | P03 · accepted main commit `275faf91f4f31a3ce643f117ca4da1b870dabd16` (closure record merged as `b499c0d`) |
| **Exact runtime-tested commit** (preserved) | `9ef06a609aee12cacf41f32c61fecf556d309284` |
| Evidence-only commit (preserved) | `495779e35d6fbe08c72164bf2cd741ba126d86b6` |
| Earlier P04 tested commit (preserved in history) | `08c10f4` (prepared P04, before reconciliation) |
| **Accepted main-branch commit** | **`3ab38ef15a296a7770a5d3a3465a3b907e9c22c4`**: a merge commit of PR #5 (`p04-agentic-investigation` into `main`), so the tested and evidence commits remain separately identifiable |
| Submitted P04 Repomix (from the tested commit) | `docs/evidence/p04/repomix-p04-9ef06a6.xml` · SHA-256 `36423f1d9eafcc36808bdb951cb89d50754b1fbd5ab26510e92e986bce4f472e` (175 files) |
| **Fresh Repomix of the accepted baseline** | `docs/evidence/p04/accepted-baseline/repomix-p04-accepted-3ab38ef.xml` · SHA-256 `f4d373bf4ac10ea2edc7862475a022ab9df81e8965d6387554363f79d142b0df` |

## Closure activities

1. **The submitted Repomix checksum is verified and corresponds to the exact tested source.** The committed file hashes to the submitted `36423f1d…472e`. Repomix was **regenerated** from a clean worktree of `9ef06a6` with the same exclusions and gave the identical SHA-256 (175 files, security check clean).
2. **Source and evidence integrity.**
   * `docs/evidence/p04/TESTED_COMMIT` names `9ef06a6`.
   * The evidence commit `495779e` changes only `docs/` relative to `9ef06a6`.
   * The recorded gate result is `RESULT tests=0 typecheck=0 stack=0 journey=0`.
   * A scan of `docs/evidence/p04/` found no local paths, user names, email addresses or customer data.
3. **The merge is consistent with the reviewed content.** PR #5 was merged through the GitHub CLI, pinned to its reviewed evidence head `495779e` (the merge would have been refused if the head had changed). GitHub recorded the merge commit `3ab38ef`, with parents `b499c0d` (accepted P03 baseline and closure) and `495779e`.
4. **The merged runtime source is identical to the tested source.**
   * `git diff 9ef06a6 3ab38ef -- . ':(exclude)docs'` is **empty**: no change to backend, web, migrations, Compose, scripts or tests.
   * The tree of `3ab38ef` is **identical** to the tree of the reviewed evidence commit `495779e`.
   * Both `9ef06a6` and `495779e` are ancestors of `main`.
5. **Additive API field: compatibility confirmed.**
   * `GET /investigations/queue` keeps every existing field (`items`, `counts`, `can_start`, `can_review`) and adds only `start_offerings`.
   * `can_start` still means "holds `investigations.run`": it is true exactly when the caller holds that capability on at least one offering.
   * The sole consumer is the investigations page. No other module, script or test reads this response.
   * Regression coverage is retained in `test_p04_authz_scope.py` (`start_offerings` asserted) and in the browser journey.
   * No broader API contract change was made.
6. **Fresh sanitized Repomix.**
   * Generated from a clean worktree of `3ab38ef` (`git status` empty) with the same exclusions as earlier phases: `*.xlsx`, `package-lock.json`, images and earlier Repomix files.
   * It packs 176 files and about 272k tokens. Compared with the submitted Repomix, the file list differs only in evidence added by `495779e`: `docs/evidence/p04/authz-carry-forward/before-uncorrected-merge.txt` is added and `repomix-p04-08c10f4.xml.sha256` is replaced by `repomix-p04-9ef06a6.xml.sha256`. No source file differs.
   * Secretlint found **no suspicious files**.
   * Verify with `sha256sum -c docs/evidence/p04/accepted-baseline/repomix-p04-accepted-3ab38ef.xml.sha256`.
7. **Preserved.** The tested commit, the developer-executed results and every reference under `docs/evidence/p04/` are unchanged. The results are backend 51/51, carry-forward tests 4/4 after correction, typecheck, build, fresh stack, browser journey 9/9 and 18 screenshots. Runtime results remain developer-executed evidence and are not represented as independently rerun. The offline fixture validates the agent execution framework, guardrails and provider contract. It does **not** establish live LLM reasoning quality, production prompt-injection resilience or live provider reliability.
8. **Acceptance ledger updated.** `P04-BASELINE` records the checksum verification, merge, source equivalence and queue-response compatibility.
9. **Execution tracker updated** (`docs/tracker/…Execution_Tracker_v2.0.0.xlsx`):
   * **Phase tracker:** P04 is `ACCEPTED` with the tested and accepted commits and the lead disposition; P05 is recorded as `AUTHORIZED`.
   * **Requirement coverage:** BR-007, BR-008, BR-009, BR-010 and BR-023 are accepted (developer-executed evidence).
   * **Review log:** the acceptance is added; P04-FIND-001 is recorded as CLOSED by the Product Lead.
   * **Decisions and risks:** P04-L8 and P04-L9 carry the accepted-limitation disposition.
10. **Gap register updated.**
    * P04-FIND-001 is CLOSED upon formal evidence verification.
    * P04-L8 and P04-L9 are ACCEPTED LIMITATIONS, OPEN.
    * P15-GAP-0006 is a non-blocking UX and accessibility gap, deferred to final-stage review.
    * P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6 and P03-L7 are retained OPEN.
    * P15-GAP-0001..0006 are retained.

## Accepted limitations (open, not passed)

| ID | Limitation | Reviewer disposition | Milestone |
|---|---|---|---|
| P00-L1 | Docker Compose qualification not performed | Retained; open | P11 container qualification |
| P00-L2 | Screen-reader validation not performed | Retained; open | Final accessibility review |
| P01-L3 | Enterprise identity provider (OIDC/PKCE) not qualified | Retained; open | Before enterprise identity qualification |
| P01-L4 | Production CSRF qualification outstanding | Retained; open | P11 deployment-security qualification |
| P02-L5 | Synchronous upload parsing (bounded by P02-FIND-001) | Retained; open | P11 performance review |
| P03-L6 | SLA clock is synthetic elapsed 24×7 UTC | Retained; open | Approved business calendar |
| P03-L7 | Portfolio snapshots computed on read; synthetic-scale timings only | Retained; open | P11 performance and snapshot strategy |
| P04-L8 | Live LLM provider validation not run; HTTP adapter verified against loopback only | Accepted; open. The `live-http` profile stays **disabled** until separately authorized | Authorized live provider qualification |
| P04-L9 | Offline fixture demonstrates guardrails and the contract, not model reasoning quality | Accepted; open. The distinction is retained in all documentation and demonstrations | Authorized live provider qualification |

During an authorized live provider qualification, the scenarios to evaluate are:

* evidence-grounded reasoning;
* unsupported or misleading conclusions;
* citation relevance and correctness;
* prompt-injection resistance;
* authorization boundary preservation;
* uncertainty representation;
* provider failure and timeout behaviour;
* token consumption, latency and cost.

These are future qualification considerations, not P04 acceptance requirements.

These checks were **not executed** and are not represented as passed. Live AI provider execution, production identity, deployment security, container readiness and production-scale performance remain unqualified.

## Continuity

P05 · Management Decision Centre is **authorized**. The prepared P05 branch will be reconciled against this accepted baseline (`3ab38ef`). The reconciliation preserves:

* capability-scoped authorization;
* historical attribution at the selected cut-off;
* the authority of deterministic metrics;
* transaction integrity;
* worker fencing;
* the agentic execution controls.

Verified facts, AI-generated findings and human management decisions stay distinct. AI findings never become approved decisions automatically. If reconciliation changes runtime code, the applicable validation is repeated and a fresh exact tested commit is established before submission. Synthetic data remains the execution boundary. P10 and live AI provider execution remain unauthorized, and external write-back stays disabled.
