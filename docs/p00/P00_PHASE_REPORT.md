# P00 · Enterprise stack foundation and source acceptance · Phase completion report

| Field | Value |
|---|---|
| Repository | https://github.com/ARYAPRAMESH/Project-15-Operations-Intelligence |
| Phase post | [FDE-Projects-Infocreon/…/discussions/1](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/1) |
| Status | **Implemented and validated; submitted for Product Lead review.** Not yet accepted. |
| Branch | `p00-foundation` (PR into `main`) |
| Baseline commit (v0.2.0, unchanged) | `98a637513c804e96a5c5553853ae2f1a4a8c31e9` (on `main`) |
| **Exact tested commit** | **`3d295e041f730b5fa0bfb2dd0d48ced0f87a1399`** |
| Evidence commit | The next commit on `p00-foundation`. It adds only `docs/evidence/p00/`, this report, the ledger, the gap rows and the tracker update. No source or runtime file changes. |
| Repomix (sanitized, from the tested commit) | `docs/evidence/p00/repomix/repomix-p00-3d295e0.xml` |
| Repomix SHA-256 | `b9812dae385cb03ea55cdbbc0620808fbd4c4bbddfef42c55e29d8e69979b1b7` |

## 1. Implementation summary

P00 follows the Product Lead decision: **the supplied v0.2.0 baseline is committed unchanged** after checksum verification. No runtime source was modified. Backend, web, migration, Compose and the baseline tests are byte-identical, and `SOURCE_MANIFEST.sha256` reports 30/30 OK at the tested commit. The P00 work added:

1. **Source acceptance** ([`P00_SOURCE_ACCEPTANCE.md`](P00_SOURCE_ACCEPTANCE.md)). Archive SHA-256 `8058595f…0bca` matches the Set 04 handoff, the nested manifest verifies, the handoff paths were checked, and the inventory lists the 11 existing behaviours that need regression coverage (R1 to R11).
2. **Executable P00 checks** ([`scripts/p00/validate_native.py`](../../scripts/p00/validate_native.py) and [`scripts/p00/ui_check.cjs`](../../scripts/p00/ui_check.cjs)). One command creates a fresh database, then runs every P00 check, the baseline unittest suite and `scripts/smoke.py`, and a real browser check at desktop and narrow widths. It writes a transcript, JSON results and screenshots.
3. **Gap-analysis structure**. The Set 04 `docs/gap-analysis/` starter is installed byte-identical, with three evidence-linked non-blocking entries.
4. **Execution tracker**. The Set 04 workbook is in `docs/tracker/` with the P00 rows updated.
5. **Repository hygiene**. `.gitattributes` (`* -text`) keeps the manifest verifiable on Windows clones, and `docs/PROJECT_PLAN.md` holds the phase plan and the standing Product Lead decisions for P01 to P11.

## 2. Environment (actual)

| Item | Value |
|---|---|
| Host OS | Windows 11 (10.0.26300), loopback only |
| Python | 3.12.10 venv; `requirements.lock.txt` installed; `pip check` clean (see P15-GAP-0001 for `tzdata`) |
| PostgreSQL | 17.12 (EDB portable binaries), `listen_addresses=127.0.0.1`, port 55432, scram-sha-256 |
| Node / Next.js | Node 24.15.0, npm 10.6; `npm ci`, `npm run typecheck` and `npm run build` (Next.js 16.4.6) all exit 0 from a `git clean -ffdx` checkout of the tested commit |
| Browser | Microsoft Edge (Chromium) headless via playwright-core 1.66 (tool installed outside the repo) |
| Docker | **Not installed** on this host. The Compose path is NOT_RUN (see §6). |
| Data | Baseline synthetic fixture only (2 offerings, 4 work items, 1 probe). No customer data, credentials, uploads or LLM. |

Reproduce:

```sh
python scripts/p00/validate_native.py --pg-bin <pg17>/bin --pgdata <cluster> \
  --python <venv>/python --browser <chromium-exe> --playwright-core <path> --evidence docs/evidence/p00
```

## 3. Requirement and acceptance coverage

P00 scope is **Foundation / P00-BASE** (no BR IDs are assigned to P00 in Set 01 traceability).

| Check | Expected outcome (Set 04) | Actual result | Status |
|---|---|---|---|
| **P00-F01** | One version, two offerings, four records and three open | `alembic upgrade head` applied twice gives exactly one row, `0001_p00`. Seed applied twice gives SQL counts `2/4/3/1`. API summary shows Developer Platforms 2 total / 1 open and Identity Access 2 / 2; readiness returns `ready/0001_p00`. | **PASS** (6/6) |
| **P00-I01** | A single completed durable probe is retained and heartbeat advances | `worker --once` run twice leaves `p00-probe` succeeded with an identical `completed_at`. The heartbeat advanced, and advanced again on the ~5 s cadence. **4 concurrent workers** racing for a new probe claimed it exactly once. A heartbeat older than 30 s is reported `stale` in the API and UI, and a worker restart returns it to `active`. | **PASS** (8/8) |
| **P00-N01** | Readiness 503 and the workspace shows unavailable or a safe degraded state | **Unmigrated DB**: live 200, ready 503, summary 503, the UI shows the API-unavailable status, and the worker exits 1 cleanly. **Migrated but unseeded**: summary 200 with an empty list, and the UI shows the *empty-collection* message, which is a different state from unavailable. **PostgreSQL stopped while running**: live 200, ready and summary 503 (no stale data), the UI shows unavailable, and the worker logs `worker_database_unavailable` and keeps running. | **PASS** (14/14) |
| **P00-U01** | The same counts are visible and usable at desktop and narrow widths | At 1280 px and 360 px the table rows match the API offerings exactly, and worker state and completed probes match the API. There is no horizontal overflow, the table has a caption, 3 column headers and row headers, there is no business navigation, and Tab focus is not trapped. Run before and after restart (20 browser assertions each). | **PASS** (2/2 runs, 40 assertions) |
| **P00-R01** | No duplicate re-seed and no completed-state regression | After a PostgreSQL stop and start, re-migrate and re-seed (the Compose `migrate` equivalent), counts are still `2/4/3/1` and the probe status and `completed_at` are unchanged. The full stack passes again. | **PASS** (2/2 and the re-run stack) |
| **P00-V01** *(Lead checklist: "a database marked newer than the baseline migration")* | Rejected | With `alembic_version` set to `0002_future_unknown`, readiness returns **503** and `alembic upgrade head` **fails** ("Can't locate revision") with no schema change. | **PASS** (2/2) |
| **P00-BASE** regressions | Baseline behaviour intact | Manifest 30/30. Non-`local-synthetic` `OPS_MODE` is refused at import. A UUID `X-Correlation-ID` is returned and logged with route, status and elapsed time (e.g. `696dd81d-bc24-4fa0-8860-6a42cec9ad92`), and `Cache-Control: no-store` is set. Unknown route returns 404. Baseline **unittest 2/2 OK** and **`smoke.py` PASS**, both before and after restart. API, web and DB listen **only on 127.0.0.1**. | **PASS** (12/12) |

**Total: 46 assertions PASS, 0 FAIL** ([`p00-native-transcript.txt`](../evidence/p00/p00-native-transcript.txt), [`p00-results.json`](../evidence/p00/p00-results.json), [`P00_ACCEPTANCE_LEDGER.csv`](P00_ACCEPTANCE_LEDGER.csv)).

## 4. Runtime and UI evidence

All screenshots are from the running application at the tested commit, not concept images.

| State | Desktop (1280 px) | Narrow (360 px) |
|---|---|---|
| Seeded workspace (initial) | [u01-initial-desktop](../evidence/p00/screenshots/u01-initial-desktop.png) | [u01-initial-narrow](../evidence/p00/screenshots/u01-initial-narrow.png) |
| Seeded workspace (after restart) | [u01-after-restart-desktop](../evidence/p00/screenshots/u01-after-restart-desktop.png) | [u01-after-restart-narrow](../evidence/p00/screenshots/u01-after-restart-narrow.png) |
| Empty collection (migrated, unseeded) | [n01-empty…-desktop](../evidence/p00/screenshots/n01-empty-seeded-collection-desktop.png) | [n01-empty…-narrow](../evidence/p00/screenshots/n01-empty-seeded-collection-narrow.png) |
| API unavailable (unmigrated DB) | [n01-unmigrated-desktop](../evidence/p00/screenshots/n01-unmigrated-desktop.png) | [n01-unmigrated-narrow](../evidence/p00/screenshots/n01-unmigrated-narrow.png) |
| API unavailable (PostgreSQL outage) | [n01-db-outage-desktop](../evidence/p00/screenshots/n01-db-outage-desktop.png) | [n01-db-outage-narrow](../evidence/p00/screenshots/n01-db-outage-narrow.png) |

Logs (sanitized; local paths replaced with `<RUNTIME>`): `api.log` (structured JSON with correlation IDs), `worker.log`, `web.log`, `postgres.log`, `web-build.log`, `pip-freeze.txt` and `pip-check.txt` under [`docs/evidence/p00/logs/`](../evidence/p00/logs/).

**UI review applicability.** No UI was changed in P00. The supplied shell was validated against the P00 screen contract: root workspace, a real table, runtime status, unavailable kept separate from empty, no inactive navigation, keyboard access and narrow width. GV-01: the diff `98a6375..3d295e0` contains no runtime or UI changes, so there is no reference-driven scope drift.

## 5. Repomix

* Generated with `repomix 1.19.0` from a clean checkout at `3d295e0` (`git status` empty). It respects `.gitignore`, so `node_modules`, `.next`, `.venv` and `.env` are excluded. The binary tracker (`*.xlsx`), `package-lock.json` and images are also excluded.
* 39 files and about 20.6k tokens. The secretlint security check found **no suspicious files**. A manual scan found no personal data, local paths or real credentials. The only credential-like string is the baseline's documented synthetic `local-demo-only` demo password.
* SHA-256: `b9812dae385cb03ea55cdbbc0620808fbd4c4bbddfef42c55e29d8e69979b1b7`. Verify with `sha256sum -c docs/evidence/p00/repomix/repomix-p00-3d295e0.xml.sha256`.

## 6. Limitations and items needing disposition

| # | Item | Status | Owner and requested disposition |
|---|---|---|---|
| L1 | **Docker Compose path** (`docker compose config/up/ps`, containerised smoke and unittest) was **NOT_RUN**: Docker Engine is not installed on the FDE host. Every P00 check was run on the baseline's documented native path with the same pinned versions (PostgreSQL 17.12, Python 3.12, Node 24, Next 16.4.6). `compose.yaml` was reviewed statically (DB not published; API and web on `127.0.0.1` only; `migrate` gates `api` and `worker`). | NOT_RUN | Product Lead: accept the native-path evidence for P00, or ask for a Compose rerun once Docker Desktop is available. |
| L2 | The browser check uses Edge (Chromium) headless. Keyboard verification is automated (Tab traversal and End-key scrolling); there is no assistive-technology (screen reader) pass. | Recorded | Accept for P00 scope. |
| L3 | The evidence database stays local (`p00_validation`) and is not published. | Recorded | none |

## 7. PHASE ACCEPTANCE

* **Approved scope:** P00 / P00-BASE only, using the baseline unchanged as directed.
* **Exact commit:** `3d295e041f730b5fa0bfb2dd0d48ced0f87a1399`. **Repomix SHA-256:** `b9812dae385cb03ea55cdbbc0620808fbd4c4bbddfef42c55e29d8e69979b1b7`.
* **Validations actually run:** P00-F01, P00-I01, P00-N01, P00-U01, P00-R01, P00-V01 and the P00-BASE regressions. 46/46 PASS. Compose: NOT_RUN (L1).
* **Acceptance blockers:** none known. L1 needs a disposition.

## 8. GAP-ANALYSIS RECORDS

Register: [`docs/gap-analysis/GAP_REGISTER.csv`](../gap-analysis/GAP_REGISTER.csv)

| Gap ID | Classification | Summary | Decision |
|---|---|---|---|
| P15-GAP-0001 | NONBLOCKING_UX_PRODUCT_GAP | On Windows, the native install adds `tzdata` (a psycopg win32 dependency) that `requirements.lock.txt` does not list | DEFERRED_TO_FINAL_STAGE_REVIEW |
| P15-GAP-0002 | NONBLOCKING_UX_PRODUCT_GAP | Runtime status shows the worker state word without `last_seen` or the 30 s rule, although the API returns `last_seen` | DEFERRED_TO_FINAL_STAGE_REVIEW |
| P15-GAP-0003 | NONBLOCKING_UX_PRODUCT_GAP | During an outage, 503 responses take about 3 s (connect timeout) against a 3.5 s SSR fetch timeout | DEFERRED_TO_FINAL_STAGE_REVIEW |

No current-phase acceptance defect and no critical security or integrity issue was found. None of the deferred entries changes P00 scope, and none was implemented. The baseline remains unchanged.

## 9. CONTINUITY

The next authorized phase is **P01 · Organization, identity and service management** ([#2](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/2)). It will start from the accepted P00 commit and this Repomix only after formal P00 acceptance, and will apply the standing decision that resolver relationships are effective-dated. P10 stays not authorized.
