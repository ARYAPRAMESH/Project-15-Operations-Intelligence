# P06 · Source-baseline closure record

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Review decision | **P06 · PASS WITH ACCEPTED LIMITATIONS** · [Product Lead phase review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/7#discussioncomment-20686473) |
| Submission | [P06 completion](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/7#discussioncomment-20685972) |
| Accepted predecessor | P05 · accepted main commit `9b7c8e346743ebc90f410d38a826168370884d90` (closure record merged as `4734c03`) |
| **Exact runtime-tested commit** (preserved) | `e52ab620dd69420cc3824ebb85e8c636ea1ec9f3` |
| Evidence-only commit (preserved) | `707099e8b0f40cc0001a27b6f2ef15208acd1865` |
| Earlier P06 commits (preserved in history) | `977fde0` (prepared P06, before reconciliation) · `240950f` (reconciliation merge and authorization carry-forward) · `703d42a` (intermediate evidence) |
| **Accepted main-branch commit** | **`49a1f526e2db342a976a7770fda4da4b6da0821e`**: a merge commit of PR #7 (`p06-improvement-tracking` into `main`), so the tested and evidence commits remain separately identifiable |
| Submitted P06 Repomix (from the tested commit) | `docs/evidence/p06/repomix-p06-e52ab62.xml` · SHA-256 `2c44750f3413426be1af0196cd5b26765f6d67e32de79eb93b2b051d08d43732` (223 files) |
| **Fresh Repomix of the accepted baseline** | `docs/evidence/p06/accepted-baseline/repomix-p06-accepted-49a1f52.xml` · SHA-256 `fb813895c1ee1988aa7613ef3ba41659c8c9a85672e959abf72d7f0954a99d51` |

## Closure activities

1. **The submitted Repomix checksum is verified and corresponds to the exact tested source.** The committed file hashes to the submitted `2c44750f…3732`. Repomix was **regenerated** from a clean worktree of `e52ab62` with the same exclusions and gave the identical SHA-256 (223 files, security check clean).
2. **Source and evidence integrity.**
   * `docs/evidence/p06/TESTED_COMMIT` names `e52ab62`.
   * The evidence commit `707099e` changes only `docs/` relative to `e52ab62`.
   * The recorded gate result is `RESULT tests=0 typecheck=0 stack=0 journey=0`.
   * The pushed branch head was `707099e` at merge time.
3. **P06-DEV-001 relationship and integrity constraints verified** (`docs/evidence/p06/accepted-baseline/p06-dev-001-relationship-verification.txt`; every probe ran inside `BEGIN … ROLLBACK`).
   * **Uniqueness.** `improvement_intervention_id_key UNIQUE (intervention_id)` and `baseline_plan_improvement_id_key UNIQUE (improvement_id)`. A second improvement for the same intervention, and a second plan for the same improvement, are both rejected.
   * **Foreign keys and tenant integrity.** `improvement (org_id, intervention_id) → intervention (org_id, id)` and `baseline_plan (org_id, improvement_id) → improvement (org_id, id)`. Both are composite on `org_id`, so an improvement in one organization cannot reference another organization's intervention; the probe is rejected by `improvement_org_id_intervention_id_fkey`.
   * **Terminal-state control preserved.** Setting `measure_plan_id` on a completed intervention is refused by the accepted P05 trigger (`intervention … is terminal (completed)`). No exception was introduced.
   * **Consistency.** No improvement's offering differs from its intervention's; no intervention has more than one improvement; no improvement has more than one plan. `measure_plan_id` stays nullable and is set on 0 of 12 interventions.
4. **The merge is consistent with the reviewed content.** PR #7 was merged through the GitHub CLI, pinned to its reviewed evidence head `707099e`. GitHub recorded the merge commit `49a1f52`, with parents `4734c03` (accepted P05 baseline and closure) and `707099e`.
5. **The merged runtime source is identical to the tested source.**
   * `git diff e52ab62 49a1f52 -- . ':(exclude)docs'` is **empty**.
   * The tree of `49a1f52` is **identical** to the tree of the evidence commit `707099e`.
   * `e52ab62` is an ancestor of `main`.
6. **Fresh sanitized Repomix.**
   * Generated from a clean worktree of `49a1f52` with the same exclusions as earlier phases.
   * It packs 223 files. The file list is identical to the submitted Repomix except that `repomix-p06-240950f.xml.sha256` is replaced by `repomix-p06-e52ab62.xml.sha256` (evidence refreshed by `707099e`). No source file differs.
   * Secretlint found **no suspicious files**.
   * Verify with `sha256sum -c docs/evidence/p06/accepted-baseline/repomix-p06-accepted-49a1f52.xml.sha256`.
7. **Resource-management warnings investigated (P15-GAP-0007)** (`docs/evidence/p06/accepted-baseline/resource-warnings-investigation.txt`).
   * **Observed.** The committed test log ends with one unclosed `127.0.0.1` socket and two psycopg connections "deleted while still open", printed after `OK` at interpreter shutdown. A rerun with all warnings shown and allocation tracing also lists three fixture CSV file handles opened by the seed step.
   * **Test fixture teardown: contributing.** The test process exits without disposing the module-level SQLAlchemy engine, so idle pooled connections are collected at exit. The socket warning is emitted at the same moment and is consistent with such a connection.
   * **Database connection lifecycle: bounded.** After 200 transactions, 0 connections are checked out and 1 idle connection is pooled. Disposing the engine at exit removes the warning.
   * **Application shutdown handling: contributing.** The API and seed scripts do not dispose the engine on exit, and `seed_demo.py` (line 168) opens fixture files without closing them, once per seed.
   * **Runtime leakage: not established.** The live stack holds 2 idle sessions after more than 60 requests, with none active or idle in a transaction.
   * **Disposition.** NON-BLOCKING TECHNICAL GAP, OPEN. The proportionate correction (engine disposal in test teardown and an API shutdown hook; `with open(...)` in the seed) is retained for P11 performance and deployment qualification. It is not implemented in the accepted baseline, and the passing suite is not represented as evidence of correct resource lifecycle management.
8. **Preserved.** The tested commit, the developer-executed results and every reference under `docs/evidence/p06/` are unchanged. The results are backend 69/69, carry-forward tests 3/3 after correction, typecheck, build, fresh stack, browser journey 9/9 and 18 screenshots. These remain **submitted, developer-executed evidence**: they are not independently verified and are not represented as independently rerun. Unexecuted qualification activities are listed below.
9. **Acceptance ledger updated.** `P06-BASELINE` records the checksum verification, the merge, source equivalence and the P06-DEV-001 constraint verification.
10. **Execution tracker updated:**
    * **Phase tracker:** P06 is `ACCEPTED`; P07 is `AUTHORIZED`.
    * **Requirement coverage:** BR-015 and BR-016 are accepted.
    * **Review log:** the acceptance and the resource-warning finding are added.
    * **Decisions and risks:** P06-DEV-001 carries the option (a) change-control disposition; P06-L12..L14 carry the accepted-limitation disposition; P15-GAP-0007 is added.
11. **Gap register updated.** P06-DEV-001, P06-L12..L14 and P15-GAP-0007 carry the dispositions below. P00-L1 through P05-L11 keep their existing dispositions, and P15-GAP-0001..0006 are retained for final-stage review.

## Authoritative data-model relationship (P06-DEV-001, option a)

The repository has no separate data-model document. This record and the tracker's *Decisions and risks* entry are the applicable data-model records.

```
intervention (org_id, id) 1 ── 0..1 improvement (org_id, intervention_id UNIQUE) 1 ── 1 baseline_plan (org_id, improvement_id UNIQUE)
```

* The relationship through `improvement` is **authoritative** for linking an intervention to its measurement plan.
* `intervention.measure_plan_id` is retained as an **unused nullable attribute**. It is never written, and no duplicate relationship or synchronization mechanism exists or will be introduced.
* The P05 terminal-state trigger is unchanged, with no exception.
* Removing the unused attribute may be considered during final-stage data-model reconciliation, only under separate authorization. No migration or corrective implementation was made.
* The P05 schema clarification (approved-design provenance of `measure_plan_id`, Set 02 v2.0.0 P05 feeder) remains recorded in `P05_BASELINE_CLOSURE.md` and the tracker (`P05-SCHEMA`).

## Dispositions recorded

| ID | Item | Reviewer disposition | Milestone |
|---|---|---|---|
| P06-DEV-001 | `intervention.measure_plan_id` not filled; plan linked 1:1 through `improvement` | **Accepted data-model deviation, option (a)** | Final-stage data-model reconciliation (removal only if separately authorized) |
| P06-L12 | Recurrence signature uses normalized titles only (`title-v1`) | Accepted; open. Not represented as semantic root-cause identification | Future signature version, if authorized |
| P06-L13 | Seeded measured improvement uses a retrospective change date | Accepted; open. Disclosed as synthetic demonstration evidence, not an observed customer outcome | — |
| P06-L14 | Knowledge-gap status workflow not exposed | Accepted; open. No workflow added without authorization | If authorized |
| P15-GAP-0007 | Resource-management warnings at test and seed process shutdown | Non-blocking technical gap; open | P11 performance and deployment qualification |

## Accepted limitations (open, not passed)

| ID | Limitation | Reviewer disposition | Milestone |
|---|---|---|---|
| P00-L1 | Docker Compose qualification not performed | Retained; open | P11 container qualification |
| P00-L2 | Screen-reader validation not performed | Retained; open | Final accessibility review |
| P01-L3 | Enterprise identity provider (OIDC/PKCE) not qualified | Retained; open | Before enterprise identity qualification |
| P01-L4 | Production CSRF qualification outstanding | Retained; open | P11 deployment-security qualification |
| P02-L5 | Synchronous upload parsing | Retained; open | P11 performance review |
| P03-L6 | SLA clock is synthetic elapsed 24×7 UTC | Retained; open | Approved business calendar |
| P03-L7 | Portfolio snapshots computed on read | Retained; open | P11 performance and snapshot strategy |
| P04-L8 | Live LLM provider validation not run; `live-http` disabled | Retained; open | Authorized live provider qualification |
| P04-L9 | Offline fixture is not model reasoning quality | Retained; open | Authorized live provider qualification |
| P05-L10 | Deferred findings rediscovered in the inbox; no notification channel | Retained; open | Only if notification is authorized |
| P05-L11 | Delegated finding stalls if the delegate loses authority (fails safe) | Retained; open. Business-policy review required | Before production qualification |
| P06-L12 | Title-based recurrence signature | Accepted; open | Future signature version, if authorized |
| P06-L13 | Retrospective synthetic change date in the demo | Accepted; open | — |
| P06-L14 | No knowledge-gap status workflow | Accepted; open | If authorized |

These checks were **not executed** and are not represented as passed. The outcome thresholds are synthetic policy values, not approved production measurement policies.

## Continuity

P07 · Workforce Intelligence is **authorized**. The prepared P07 branch will be reconciled against this accepted baseline (`49a1f52`), preserving every accepted control:

* tenant and capability-specific authorization, and offering boundaries;
* historical attribution;
* deterministic measurement policies;
* transaction integrity;
* worker fencing;
* agentic execution boundaries;
* human review and decision accountability;
* intervention lifecycle integrity;
* governed outcome measurement.

If reconciliation changes runtime code, the applicable validation is repeated and a fresh exact tested commit is established before submission. Synthetic data remains the execution boundary. P10 and live AI provider execution remain unauthorized, and external write-back stays disabled.
