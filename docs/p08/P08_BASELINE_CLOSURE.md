# P08 · Source-baseline closure record

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Review decision | **P08 · PASS WITH ACCEPTED LIMITATIONS** · [Product Lead phase review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/9) |
| Submission | [P08 completion](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/9#discussioncomment-20690150) |
| Accepted predecessor | P07 · accepted main commit `e5ce680040c5e9a7c3fc3cbdadc7471b5dd72b63` (closure record merged as `3705953`) |
| **Exact runtime-tested commit** (preserved) | `2a4bdda435ac6c10164aaa1b9c7b643efecd27b3` |
| Evidence-only commit (preserved) | `40cfed95429e6cd3557e29037a3db6bc1d93d6ce` |
| Earlier P08 commits (preserved in history) | `c110dc3` (prepared P08, before reconciliation) · `e4a487b` (prepared P08 documents) |
| **Accepted main-branch commit** | **`8a6553885c1c72a81521ea4277df29b1b1c68bd6`**: a merge commit of PR #9 (`p08-executive-reviews` into `main`), so the tested and evidence commits are preserved |
| Submitted P08 Repomix (from the tested commit) | `docs/evidence/p08/repomix-p08-2a4bdda.xml` · SHA-256 `a0bd84d23442d160578b112dab5e96d98ab4a3555e9bee09ec0a092d5bbbacd6` (278 files) |
| **Fresh Repomix of the accepted baseline** | `docs/evidence/p08/accepted-baseline/repomix-p08-accepted-8a65538.xml` · SHA-256 `00355f957da80d81261187dac40a9d3b244f9f070b463de4353c1db8f6905cc2` (279 files, security check clean) |

## Closure activities

1. **Submitted Repomix verified against the exact tested source.** The committed `repomix-p08-2a4bdda.xml` hashes to the submitted value. I regenerated it from a clean worktree of `2a4bdda` with the same command and exclusions and got the identical SHA-256 `a0bd84d2…acd6` (278 files).
2. **Source and evidence integrity.**
   * `docs/evidence/p08/TESTED_COMMIT` names `2a4bdda`.
   * The evidence commit `40cfed9` changes only `docs/`.
   * The recorded gate result is `RESULT tests=0 typecheck=0 stack=0 journey=0`.
   * The backend log contains the 3 `ResourceWarning` lines already recorded as P15-GAP-0007.
3. **P08-DEV-003 conditions confirmed** (below, and `docs/evidence/p08/accepted-baseline/closure-probes.txt`, section C).
4. **P15-GAP-0008 remediation verified across the supported paths; one residual path found, contained in P09 reconciliation and escalated** (below, section G of the same file).
5. **PR #9 merged at the reviewed evidence head.** The merge was pinned with `--match-head-commit 40cfed95429e6cd3557e29037a3db6bc1d93d6ce`. The accepted main commit is `8a65538` (parents `3705953` and `40cfed9`).
6. **Merged runtime source identical to the tested source.** `git diff 2a4bdda 8a65538 -- . ':(exclude)docs'` is empty, and the tree of `8a65538` is identical to the tree of `40cfed9`.
7. **Fresh sanitized Repomix of the accepted baseline** generated from `8a65538`. Compared with the submitted Repomix, the packed file set differs only in evidence files (the before-fix record and the new Repomix checksum file). No runtime file differs.
8. **Ledger, tracker and gap register updated:**
   * P08 ACCEPTED and P09 AUTHORIZED in the tracker;
   * P08-DEV-003 accepted (option a) with its conditions;
   * P08-L18 and P08-L19 accepted, OPEN;
   * P15-GAP-0009 dispositioned as a production qualification blocker, with the minimum correction approach and owner questions prepared in [`P15-GAP-0009_CORRECTION_APPROACH.md`](../gap-analysis/P15-GAP-0009_CORRECTION_APPROACH.md) (not implemented);
   * a P08-BASELINE row in the acceptance ledger.

## Accepted data-model deviation P08-DEV-003 (option a): conditions verified

Developer-executed against the tested commit on a fresh synthetic database (`closure-probes.txt`, section C):

| Condition | Verification | Result |
|---|---|---|
| Scenario versions retain their exact assumptions, baseline and evidence references | Every `scenario_version` has non-null `inputs`, `assumption_source`, `baseline`, `result`, `evidence` and author. `evidence` names the method `deterministic-coverage-v1` and each workforce source with its file name, SHA-256, provenance and load time. Updating `inputs` or `result`, or deleting a version, is refused by `scenario_version_immutable` | Holds |
| Approved reviews cannot be silently modified | Updating an approved review's scorecard or cut-off, reverting it to draft, or deleting it is refused by `operating_review_guard` | Holds |
| Embedded results retain provenance for interpretation and verification | The frozen scorecard carries the cut-off, window, definition version, policy (id, version, provenance, clock), eligibility, freshness and intervention counts. Each row keeps its measures with numerators and denominators and its portfolio snapshot id. The approval keeps the approver and note | Holds |
| Export artifacts remain bound to the originating review and its frozen scope | `export_artifact (org_id, review_id)` is a composite foreign key to `operating_review (org_id, id)`. Changing an export's content or re-pointing it to another review is refused by `export_artifact_immutable`. 0 orphaned exports | Holds |
| Download authorization is evaluated against current grants | Leadership scoped to one offering is refused (403) for an all-offering review's export. Organization-level leadership receives it (200). Revocation after creation is refused (accepted test `test_s01_revoked_role_and_injected_fields`) | Holds |
| Tenant integrity and approved lifecycle controls remain enforced | `scenario_version → scenario` and `export_artifact → operating_review` are composite `(org_id, …)` foreign keys. Moving a version or export to another organization is refused. Reviews move only draft → approved | Holds |

No normalization, duplicate persistence or schema change was introduced.

## P15-GAP-0008 · verification of the remediation

Each supported path was exercised as the aggregate-only leadership persona, and as a member holding organization-level leadership plus offering-level detail for identity (`closure-probes.txt`, section G):

| Path | Observation | Result |
|---|---|---|
| Coverage filters and overlapping windows | A single shift, and windows overlapping it from either side, return only shifts, covered, gap and unknown counts per offering and day. No `required`, `available` or shift list | Closed |
| API, UI and CSV export | The aggregate CSV ignores filters and carries `offering, day, shifts, gap_shifts, unknown_shifts`, the same as the API. The UI renders the same fields. The review export allow-list holds portfolio measures only | Consistent |
| Mixed aggregate and detail permissions | Detail is returned only for the offering where detail is held (identity); other offerings are not returned at all (accepted P07-L17 fail-safe). Scenario comparisons withhold per-shift counts, because detail is not organization-wide | Consistent |
| **Leadership scenario comparisons and version differences** | **Residual path.** For aggregate viewers, scenario results still carried `required_hours` per offering, and each redacted removal still appeared as one "a specialist" entry. In the seeded scenario, removing **one** specialist turns one identity shift into a gap while `required_hours` gives 1 required per shift. An aggregate viewer can therefore infer that exactly one person was available on that shift: a shift-level staffing count the approved policy withholds | **Residual inference found** |

**Containment and escalation.**
* The residual path is recorded under P15-GAP-0008 rather than as a duplicate entry, and the gap stays **OPEN**.
* Containment is delivered in the P09 reconciliation commit (runtime changes are not made on the accepted baseline). For viewers without organization-level `workforce.read`:
  * scenario results omit `required_hours`;
  * removal assumptions are shown as the affected windows ("specialist availability reduced"), without the number of people removed.
  * Validated by a test written to fail first.
* **Escalated policy question.** Offering-level rostered hours for the roster week are an approved P07 aggregate measure (95.9 hours over twelve 8-hour shifts for each offering in the synthetic roster). For any offering they imply an *average* staffing level per shift. That is not a shift-level or small-group count, and it is not changed. Whether aggregate viewers should continue to see rostered hours where an offering's staffing is small is a disclosure-policy decision for the owner.

## Dispositions recorded

| ID | Item | Reviewer disposition | Milestone |
|---|---|---|---|
| P08-DEV-003 | Embedded immutable scenario results and scorecard; review-derived export scope | **Accepted data-model deviation, option (a)**, with the six conditions above (verified). No speculative normalization, duplicate persistence or schema change | — |
| P08-L18 | Synthetic demand and sensitivity | Accepted; open. Planning illustrations, not forecasts | — |
| P08-L19 | Organization-level scenario authorization | Accepted; open. An acceptable fail-safe boundary | — |
| P15-GAP-0008 | Aggregate privacy inference | Remediation acknowledged and verified on four paths; residual scenario path contained in P09 and escalated; OPEN pending confirmation | Before real workforce data |
| P15-GAP-0009 | Workforce evidence duplication | **OPEN: technical and data-integrity gap. Production qualification blocker** for workforce evidence ingestion and dependent planning measurements; non-blocking for synthetic P09. Minimum correction approach and owner questions Q1–Q4 prepared; not implemented | Separately authorized activity before production qualification |
| P07-L16 | Named workforce data retention | Retained: production blocker | Before production |
| P15-GAP-0007 | Resource-management warnings | Retained for P11 qualification | P11 |
| P15-GAP-0010, P15-GAP-0011 | PDF export; broader leadership UX | Non-blocking final-stage candidates | Final stage |

All earlier accepted limitations and gap dispositions remain unchanged.

## Customer perspective (Product Lead guidance, 24 Dec 2026)

Recorded for gradual assessment from P09 onward. No functionality is added. Observations go into the existing gap register with the affected role and journey, classified as AVAILABLE, PARTIAL, DEVELOPER_DEPENDENT, NOT_AVAILABLE or NOT_RUN. Business-policy questions are recorded separately for owner clarification.

## Continuity

P09 · Enterprise Integration Centre is authorized following this closure. It is reconciled against the accepted baseline `8a65538` (plus this closure record) as written in the approved P09 phase contract and feeder. P10 and live AI provider execution remain unauthorized, and external write-back remains disabled.
