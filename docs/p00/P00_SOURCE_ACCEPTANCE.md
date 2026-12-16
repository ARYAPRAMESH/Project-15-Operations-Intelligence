# P00 · Source acceptance and regression plan

**Phase authority** · [Discussion #1](https://github.com/FDE-Projects-Infocreon/Project-15-Operations-Intelligence/discussions/1), Product Lead decision of 7 Dec 2026: commit the supplied v0.2.0 baseline unchanged after checksum verification, generate the initial sanitized Repomix, and run the prescribed runtime validation.
**Branch** · `p00-foundation` (from baseline commit `98a637513c804e96a5c5553853ae2f1a4a8c31e9` on `main`)

## 1. Supplied archive verification

| Item | Expected (Set 04 `07_P00_SOURCE_AND_RUNTIME_HANDOFF.md`) | Actual | Result |
|---|---|---|---|
| `OperationsIntelligence_Project15_Phase0_Baseline_v0.2.0.zip` SHA-256 | `8058595ff1dd5bf8331bb567fd567bdadfd26add278ea07c9f8caa0b01b20bca` | `8058595ff1dd5bf8331bb567fd567bdadfd26add278ea07c9f8caa0b01b20bca` | PASS |
| Nested `SOURCE_MANIFEST.sha256` (`sha256sum -c`) | 30 entries OK | 30 / 30 OK (extracted archive, the repository working tree, and a clean clone) | PASS |
| Archive contents vs manifest | 31 files (30 listed and the manifest itself) | 31 files, no extras | PASS |

Supporting packages received with the phase post (SHA-256, for provenance only):

| Package | SHA-256 |
|---|---|
| Set 01 Enterprise Product Bible v2.0.0 | `29cfc2d6786eea67bbd3fb3301eb87177be6949c5310c2fc07a88c72564066de` |
| Set 02 Feeder Documents v2.0.0 | `d90e1bc75013ee827fbb77e3f403c84eaafd07c2aa32f69862c5af8b6eb926f4` |
| Set 03 Engineering Guardrails v2.0.0 | `80de45961813cbe5f5a214a184541ff11269522892df3450113d09f33aced69e` |
| Set 04 Execution, Validation and Evidence v2.0.0 | `4f761c7742cbb7f9c3dc480de4e6f015832b5095ae65f94e676620fa99abb36a` |
| FDE Adaptive Phase Execution and Approval Guide v1.1 | `fc9678ef49346534613c76b4e822e280e4be593f7d98fda42163f93495f90b0d` |

The Set 01 to Set 04 documents are not copied into this public repository. Only the Set 04 `docs/gap-analysis/` starter and the execution tracker are copied in, because P00 requires them.

## 2. Baseline commit

* `98a6375` on `main` contains the 31 archive files **byte-for-byte**. Nothing was reformatted, renamed or omitted.
* The baseline `README.md` replaced the earlier repository README. The earlier phase-plan text is now in [`docs/PROJECT_PLAN.md`](../PROJECT_PLAN.md) and remains in history at `2370edb`.
* `core.autocrlf=false` was used for the import. On this branch, `.gitattributes` (`* -text`) stops Windows checkouts from rewriting LF line endings, which would otherwise make `sha256sum -c SOURCE_MANIFEST.sha256` fail for reviewers on Windows. This changes no baseline file.

## 3. Source handoff paths checked

| Path from feeder or handoff | Present | Note |
|---|---|---|
| `backend/migrations/versions/0001_p00.py` (revision `0001_p00`, `down_revision=None`) | Yes | Four `p00_*` tables with CHECK constraints for kind, state and job state |
| `backend/app/{db,main,seed,worker}.py` | Yes | Matches the P00 feeder's entities and API contract |
| `/health/live`, `/health/ready`, `/api/v1/foundation/summary` | Yes | `main.py` |
| `web/app/page.tsx` server-side fetch via `OPS_API_ORIGIN` | Yes | `dynamic = "force-dynamic"`, `cache: "no-store"`, 3.5 s timeout |
| `compose.yaml` loopback publishing (`127.0.0.1:8000`, `127.0.0.1:3000`), DB not published | Yes | Static review only; Docker is unavailable on this host (see limitations) |
| `scripts/smoke.py`, `backend/tests/test_foundation.py` | Yes | Run unchanged by the harness |
| Set 04 `docs/gap-analysis/` starter | Installed | Byte-identical copy, then P00 entries appended |

## 4. Existing behaviours that need regression coverage

These are the baseline behaviours that later phases must not break. Each has an executable check in [`scripts/p00/validate_native.py`](../../scripts/p00/validate_native.py) or in the unchanged baseline tests.

| # | Behaviour (source) | Check |
|---|---|---|
| R1 | Liveness does not depend on the database (`main.live`) | P00-N01 |
| R2 | Readiness is 200 only when `alembic_version` equals `0001_p00`; otherwise 503 (unmigrated, outage, newer or unknown revision) (`main.ready`) | P00-N01, P00-V01 |
| R3 | Summary returns 503 `DATABASE_UNAVAILABLE` on any database error and never serves cached data (`Cache-Control: no-store`) | P00-N01 |
| R4 | Every response carries a UUID `X-Correlation-ID`, also logged as structured JSON with route, status and elapsed time | P00-BASE |
| R5 | Seed is idempotent (`ON CONFLICT DO NOTHING`): 2 offerings, 4 items, 3 open, 1 job | P00-F01, P00-R01 |
| R6 | Probe claim and completion share one transaction (`FOR UPDATE SKIP LOCKED`); a completed probe is never re-queued or re-stamped | P00-I01 (including a race of 4 concurrent workers), P00-R01 |
| R7 | Heartbeat upserts every 5 s; the API reports `waiting`, `active` (within 30 s) or `stale` | P00-I01 |
| R8 | The worker survives database loss (logs `worker_database_unavailable`, `--once` exits 1) | P00-N01 |
| R9 | The web shell separates API-unavailable (`role="status"`) from an empty collection; it has no business navigation | P00-N01, P00-U01 |
| R10 | Only `OPS_MODE=local-synthetic` is accepted (`db.database_url`) | P00-BASE |
| R11 | Services listen on loopback only | P00-BASE |

## 5. Phase-boundary statement

P00 makes **no change** to the baseline runtime: backend, web, migration, Compose and the supplied tests are untouched, and the manifest still verifies. The additions are validation tooling (`scripts/p00/`), documentation, the gap register, the tracker and evidence. Production identity, uploads, LLM use, source credentials and deployment stay excluded. P10 write-back stays disabled and is not authorized.
