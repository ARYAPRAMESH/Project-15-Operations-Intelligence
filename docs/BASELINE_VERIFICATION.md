# P00 baseline authoring verification · 2 December 2026

| Surface | Actual result |
|---|---|
| Clean frontend install and build | PASS. npm ci, next typegen and TypeScript checking, and Next.js 16.4.6 production build completed on Node 24. |
| Python dependencies and compilation | PASS. Pinned Python 3.12 environment, pip check, and source compilation. |
| PostgreSQL runtime in native rehearsal | PASS. PostgreSQL 17.12. FastAPI and Next.js served over localhost. An unmigrated database produced HTTP 503; Alembic head 0001_p00 applied and replayed. |
| Synthetic fixture and durable job | PASS. Two unittest checks. Seed replay kept four records, three open and one completed probe. Repeated execution left the probe timestamp intact. |
| Running API and Next.js SSR smoke | PASS. Liveness, readiness, scoped synthetic projection, request correlation, API-driven HTML, worker status and unknown route handling. |
| Outage and restart | PASS. PostgreSQL stop caused readiness 503 and an SSR unavailable state. Restart preserved offering workload and completed probe. |
| Docker Compose | NOT_RUN. Configuration parsed as YAML and dependency/port topology was checked statically. Docker Engine was unavailable. Per-environment image build and container-runtime checks remain with P00. |
| Headless visual/browser validation | NOT_RUN. Server-rendered HTML was checked over HTTP. The browser process did not complete in this restricted environment. Capture desktop and narrow-width interaction from the accepted FDE environment. |

See evidence/native-smoke.txt for the native runtime transcript. Its NOT_RUN browser entry applies to visual/browser acceptance. These are authoring checks using synthetic data. Arya still needs to obtain source-bound P00 evidence and Product Lead disposition. Later modules, production identity, rollout, ServiceNow and live model verification are outside P00.
