# P07 · Source-baseline closure record

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Review decision | **P07 · PASS WITH ACCEPTED LIMITATIONS: SYNTHETIC-DATA SCOPE** · [Product Lead phase review](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/8#discussioncomment-20687978). The acceptance does **not** authorize production workforce data processing. |
| Submission | [P07 completion](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/8#discussioncomment-20687698) |
| Accepted predecessor | P06 · accepted main commit `49a1f526e2db342a976a7770fda4da4b6da0821e` (closure record merged as `86a1e97`) |
| **Exact runtime-tested commit** (preserved) | `fd2a125c8b219b858c49d29656c596e87f648d22` |
| Evidence-only commit (preserved) | `c01c883df1ee79d62779b3dd445bbf76fd0b99c4` |
| Earlier P07 commits (preserved in history) | `6292061` (prepared P07, before reconciliation) · `ad56f9e` (prepared P07 documents) |
| **Accepted main-branch commit** | **`e5ce680040c5e9a7c3fc3cbdadc7471b5dd72b63`**: a merge commit of PR #8 (`p07-workforce-intelligence` into `main`), so the tested and evidence commits remain separately identifiable |
| Submitted P07 Repomix (from the tested commit) | `docs/evidence/p07/repomix-p07-fd2a125.xml` · SHA-256 `5708577728440b3e5aa5341c85e2eea1170c1411d51f78f23116aec1ad7b7c4c` (252 files) |
| **Fresh Repomix of the accepted baseline** | `docs/evidence/p07/accepted-baseline/repomix-p07-accepted-e5ce680.xml` · SHA-256 `81c1a2b9dc494039cfd67d604bf466b6c35217da6faecbdd6b3042b874b0b741` |

## Closure activities

1. **The submitted Repomix checksum is verified and corresponds to the exact tested source.** The committed file hashes to the submitted `57085777…7c4c`. Repomix was **regenerated** from a clean worktree of `fd2a125` with the same exclusions and gave the identical SHA-256 (252 files, security check clean).
2. **Source and evidence integrity.**
   * `docs/evidence/p07/TESTED_COMMIT` names `fd2a125`.
   * The evidence commit `c01c883` changes only `docs/` relative to `fd2a125`.
   * The recorded gate result is `RESULT tests=0 typecheck=0 stack=0 journey=0`.
   * The pushed branch head was `c01c883` at merge time.
3. **The merge is consistent with the reviewed content.** PR #8 was merged through the GitHub CLI, pinned to its reviewed evidence head `c01c883`. GitHub recorded the merge commit `e5ce680`, with parents `86a1e97` (accepted P06 baseline and closure) and `c01c883`.
4. **The merged runtime source is identical to the tested source.**
   * `git diff fd2a125 e5ce680 -- . ':(exclude)docs'` is **empty**.
   * The tree of `e5ce680` is **identical** to the tree of the evidence commit `c01c883`.
5. **Fresh sanitized Repomix.**
   * Generated from a clean worktree of `e5ce680` with the same exclusions as earlier phases.
   * It packs 253 files. The file list differs from the submitted Repomix only in evidence added by `c01c883`: `authz-carry-forward/before-uncorrected-merge.txt` is added, and `repomix-p07-6292061.xml.sha256` is replaced by `repomix-p07-fd2a125.xml.sha256`. No source file differs.
   * Secretlint found **no suspicious files**.
   * Verify with `sha256sum -c docs/evidence/p07/accepted-baseline/repomix-p07-accepted-e5ce680.xml.sha256`.
6. **Source-review findings investigated** (`docs/evidence/p07/accepted-baseline/source-review-probes.txt`). Every probe ran against synthetic data and restored it afterwards.
   * **A. Aggregate privacy inference: confirmed (P15-GAP-0008).**
     * The aggregate coverage response carries exact `summary.required` and `summary.available` totals and accepts `offering`, `start` and `end` filters.
     * Narrowed to one developer shift, leadership reads `available: 1`, below the minimum group of 3.
     * Differencing two windows isolates the same shift.
     * The UI daily table and the CSV export expose neither total, and the export ignores the filters, so the three are inconsistent.
     * Skills and dependency views are suppressed as designed.
   * **B. Workforce evidence duplication: confirmed, latent (P15-GAP-0009).**
     * `roster_assignment` and `member_skill` carry no uniqueness or overlap constraint, and calculations count qualifying evidence rows.
     * An exact duplicate roster row counts the same person twice on a shift (available 1 → 2) and adds 8 rostered hours (95.9 → 103.9).
     * An overlapping roster row for the same person adds a further 8 hours (→ 111.9).
     * A duplicate skill-validity row raises valid specialists 1 → 2 and moves the dependency from critical to elevated.
     * A corrected re-delivery of the roster file through the real loader (`load_fixtures`, which skips a file only when its checksum is identical) reloads every row (roster rows 77 → 155; rostered hours 95.9 → 191.8).
     * **Reachability:** no API writes workforce evidence; it enters only through the fixture loader at seed time. The shipped fixtures contain no duplicate or overlapping rows (0 pairs).
     * **Classification:** confirmed latent denominator-integrity defect, non-blocking for synthetic execution. Under the approved definition ("rostered people holding a valid skill"), counting distinct people per shift is the intended reading. Choosing between distinct-person counting, loader supersession of re-delivered files and an evidence constraint is a measurement and ingestion rule, so it is **recorded for disposition, not implemented**.
7. **Resource-management warnings.** The P07 backend test log still contains the shutdown-time ResourceWarnings (3 lines). P15-GAP-0007 stays OPEN for P11 qualification, and the bounded investigation is not represented as production-scale proof of resource-management correctness.
8. **Preserved.** The tested commit, the developer-executed results and every reference under `docs/evidence/p07/` are unchanged. The results are backend 79/79, carry-forward tests 5/5 after correction, typecheck, build, fresh stack, browser journey 9/9 and 18 screenshots. These remain **submitted, developer-executed evidence**: they are not independently verified, and complete feeder reconciliation is not claimed.
9. **Acceptance ledger updated.** `P07-BASELINE` records the checksum verification, the merge, source equivalence and the probe results.
10. **Execution tracker and gap register updated** with the dispositions below. P07 is `ACCEPTED (synthetic-data scope)`; P08 is `AUTHORIZED`.

## Approved data-model deviation P07-DEV-002 (option a): authoritative relationships and derivation rules

The repository has no separate data-model document. This section and the tracker's *Decisions and risks* entry are the applicable data-model records.

**Stored evidence** (all tenant-composite foreign keys on `org_id`, each row tied to `workforce_source` with provenance and SHA-256):

```
workforce_source 1 ── * coverage_shift (offering, skill, shift, required, declared_available)  UNIQUE (org, offering, skill, shift)
workforce_source 1 ── * roster_assignment (staff, offering, shift)
workforce_source 1 ── * member_skill (staff, skill, offering, level, valid)
staff_member (org, ref UNIQUE) ── team
support_request (offering, kind, skill?, staff?, owner_team, version) 1 ── * support_request_transition (append-only)
```

**Derived on read (authoritative rules, versioned by code):**

* **Coverage (per shift):** available = rostered assignments for the offering that span the whole shift, whose person holds the shift's skill for that offering with validity covering the whole shift. A shift with no overlapping roster evidence is **unknown**.
* **Specialist dependency (`staffing_dependency`):** valid holders of each offering skill **as of** a stated instant. Critical ≤ 1, elevated 2, resilient ≥ 3. For aggregate viewers, a count below the policy minimum group is withheld together with its label.
* **Workload (`workload_snapshot`):** for the roster window, items opened and closed by the offering in the record's as-of observation, compared with rostered hours (each assignment counted once). Not utilization, productivity or performance.

**Reproducibility.** Each result is reproducible from the stored evidence rows, their provenance and the measurement policy in force (`workforce_min_group`). Results are **computed when requested and are not immutable historical snapshots**. If evidence is corrected or reloaded, or the policy changes, a later read can differ from an earlier one. Historical reproducibility and performance at scale remain qualification considerations (final qualification; compare P03-L7).

**Implications of the omitted attributes.**
* **No `team_id` on `coverage_shift`:** coverage is attributed to the offering and its skill. Team responsibility follows the offering's owner team (offering_version), so team views are derived and not separately evidenced.
* **No `version` on `coverage_shift`:** coverage rows are append-only evidence identified by their source file and checksum; there is no row-level revision. A corrected file is a new source, and how it supersedes the earlier one is part of P15-GAP-0009.

No speculative schema was introduced to mirror the original entity names. The disposition **does not waive** the named-data retention requirement (P07-L16) or other workforce privacy obligations.

## Dispositions recorded

| ID | Item | Reviewer disposition | Milestone |
|---|---|---|---|
| P07-DEV-002 | Skill-keyed coverage shift; dependency and workload derived on read; versioned requests with append-only history | **Accepted data-model deviation, option (a)**, with the conditions above | Final qualification (reproducibility and performance) |
| P07-L15 | One-week synthetic roster | Accepted; open. Not evidence of long-term capacity or production trends | — |
| P07-L16 | Named workforce data retention policy not implemented | **Accepted for synthetic execution only: PRODUCTION BLOCKER.** An owner-approved retention policy must be obtained, implemented and validated across source evidence, application records, exports, audit records and other persistence before real workforce data. No retention periods or deletion rules are invented | Before any real workforce data |
| P07-L17 | Combined aggregate and detail grants receive detail for readable offerings only | Accepted; open. Visibility is never broadened through the union of unrelated capabilities | Subsequent review, if required |
| P15-GAP-0008 | Aggregate coverage summaries expose exact small counts under narrow filters | Technical gap; OPEN, non-blocking for synthetic execution; must be resolved before real workforce data | Before real workforce data |
| P15-GAP-0009 | Duplicate or overlapping workforce evidence inflates counts and capacity | Technical gap; OPEN, confirmed latent; correction rule awaiting disposition | Before real workforce data |
| P15-GAP-0007 | Resource-management warnings | Non-blocking technical gap; OPEN | P11 qualification |
| P06-DEV-001 | Plan linked through `improvement` | Retained (accepted, option a) | — |

## Accepted limitations (open, not passed)

P00-L1, P00-L2, P01-L3, P01-L4, P02-L5, P03-L6, P03-L7, P04-L8, P04-L9, P05-L10, P05-L11, P06-L12, P06-L13, P06-L14, P07-L15, **P07-L16 (production blocker)** and P07-L17 keep their recorded dispositions. P15-GAP-0001..0006 are retained for final-stage review. These checks were **not executed** and are not represented as passed.

## Continuity

P08 · Leadership and Planning Centre is **authorized**. The prepared P08 branch will be reconciled against this accepted baseline, preserving every accepted control:

* tenant and capability-specific authorization;
* historical attribution;
* deterministic measurement policies;
* transaction integrity;
* worker fencing;
* agentic execution boundaries;
* human review and decision accountability;
* intervention lifecycle integrity;
* governed outcome measurement;
* workforce privacy and aggregate disclosure boundaries.

The workforce-planning boundary is maintained: no individual performance assessment, automated personnel decision or surveillance. Synthetic data remains the execution boundary. Real workforce data processing, P10 and live AI provider execution remain unauthorized, and external write-back stays disabled.
