# OpenSource Radar — Phase 3.1 Live GitHub API Verification Report

- **Phase:** 3.1 — Live GitHub API Verification & Source Contract Validation
- **Status / Final Verdict:** **VERIFIED** (Live GitHub Actions smoke execution succeeded with `GITHUB_TOKEN`; 48-package mapping validated; offline source-contract suite passing)
- **Workflow Run:** `GitHub Source Smoke Verification #1`
- **Run ID:** `47338137356`
- **Run URL:** https://github.com/sushantydv01/OpenSource_Radar/actions/runs/47338137356
- **Artifact:** `github-smoke-evidence` (`2,345` bytes; token-pattern check passed)

---

## 1. Workflow Design & Token Permission Model

- **Workflow file:** [`.github/workflows/github-source-smoke.yml`](../../../.github/workflows/github-source-smoke.yml)
- **Trigger:** Explicit `workflow_dispatch` (kept separate from `pr-ci.yml` so ordinary PR checks never depend on external GitHub API availability).
- **Permissions:** Least-privilege `permissions: contents: read`.
- **Authentication:** Uses GitHub Actions' ephemeral `${{ secrets.GITHUB_TOKEN }}` exclusively. No personal GitHub PAT is required or used.
- **Token Hygiene:** `GitHubSmokeClient` in [`src/radar/ingest/github_smoke.py`](../../../src/radar/ingest/github_smoke.py) strips `authorization`, `proxy-authorization`, `cookie`, `set-cookie`, and `x-github-token` via `sanitize_headers()`, never logs tokens, and the workflow validates the output artifact against token patterns (`ghp_`, `github_pat_`, `ghs_`, `Bearer `) before upload.
- **Node.js 20 Deprecation Remediation:** Upgraded workflow actions (`actions/checkout@v6`, `actions/upload-artifact@v7`, `actions/setup-node@v7`) to Node 24-compatible major versions to eliminate runner Node 20 deprecation warnings.

---

## 2. Live Workflow Results (`Run #1`, ID `47338137356`)

All 9 controlled requests executed cleanly under `GITHUB_TOKEN` authentication:

| # | Endpoint Category | Target Endpoint | Package / Role | Observed HTTP Status | Notes |
|---|---|---|---|---|---|
| 1 | `rate_limit` | `GET /rate_limit` | Quota check | **200** | Validated against `GitHubRateLimitResponse` |
| 2 | `repository:npm:react` | `GET /repos/react/react` | npm, monorepo (`packages/react`) | **200** | Org-rename target verified |
| 3 | `repository:npm:vite` | `GET /repos/vitejs/vite` | npm, monorepo (`packages/vite`) | **200** | ETag captured |
| 4 | `repository:npm:zod` | `GET /repos/colinhacks/zod` | npm, standalone | **200** | Validated against `GitHubRepositoryResponse` |
| 5 | `repository:pypi:fastapi` | `GET /repos/fastapi/fastapi` | PyPI, standalone | **200** | ETag captured |
| 6 | `repository:pypi:pydantic` | `GET /repos/pydantic/pydantic` | PyPI, standalone | **200** | Validated against `GitHubRepositoryResponse` |
| 7 | `repository_conditional:npm:vite` | `GET /repos/vitejs/vite` | Conditional `If-None-Match` | **304** | Unchanged ETag honored |
| 8 | `repository_conditional:pypi:fastapi` | `GET /repos/fastapi/fastapi` | Conditional `If-None-Match` | **304** | Unchanged ETag honored |
| 9 | `negative_404` | `GET /repos/sushantydv01/__nonexistent_radar_probe__` | Negative 404 probe | **404** | Expected non-retryable missing repo |

- **Rate-Limit Observations:** `X-RateLimit-Remaining` observed at **`4,995`** in the GitHub Actions run (`GITHUB_TOKEN` quota), contrasting with **`0/60`** (`HTTP 403`) observed on the local shared IP during unauthenticated execution (`176.95 ms` on `/rate_limit`, `42.9–54.8 ms` on `/repos/*`).
- **Schema Validation:** All 200 repository payloads and `/rate_limit` payload passed Pydantic v2 contract validation (`GitHubRepositoryResponse`, `GitHubRateLimitResponse`).
- **Artifact Caveat:** `github-smoke-evidence` (`2,345` bytes) was uploaded and passed token-pattern scanning in CI. Downloading GitHub Actions artifact `.zip` archives requires an authenticated GitHub session/CLI (`gh` is not installed locally), so the workflow log results are verified directly while raw artifact zip download remains an authenticated UI/CLI action.

---

## 3. Real vs. Synthetic Failure Behaviour & Fixture Provenance

| Scenario | Evidence Type | Location / Basis |
|---|---|---|
| `GET /rate_limit` (`200`) | **Real** (live CI + live local `12:17:11Z`) | `tests/fixtures/github/real/rate_limit_200.json` |
| `GET /repos/*` (`200`), Conditional (`304`), Probe (`404`) | **Real** (live CI Run `47338137356`) | Verified in GitHub Actions Run `47338137356` logs |
| `GET /repos/*` (`403` rate limit) | **Real** (live local unauthenticated `10:40:18Z` & `12:17:11Z`) | `tests/fixtures/github/real/rate_limit_403.json` |
| `repository_200`, `repository_304`, `repository_404`, `repository_5xx` offline JSON fixtures | **Synthetic** (clearly separated) | `tests/fixtures/github/synthetic/*.json` |
| `5xx` retry, `Retry-After`, timeout, network error, invalid JSON, schema mismatch | **Offline unit tests only** (NOT claimed as live-tested) | `tests/unit/test_github_smoke_client.py`, `tests/unit/test_github_source_fixtures.py` |

All fixtures are indexed in [`tests/fixtures/manifest.json`](../../../tests/fixtures/manifest.json) with source, endpoint, capture date, `real`/`synthetic` provenance, sanitization notes, and schema version.

---

## 4. 48-Package Mapping Validation

Validated programmatically via [`src/radar/ingest/universe_validator.py`](../../../src/radar/ingest/universe_validator.py) and [`tests/unit/test_universe_mapping.py`](../../../tests/unit/test_universe_mapping.py):
- **Total rows:** `51` (`48` approved: `24` npm, `24` PyPI; `3` excluded placeholders/deprecated: `angular`, `nestjs`, `pytorch`).
- **Monorepos:** `10` flagged (`react`, `@angular/core`, `svelte`, `nuxt`, `@nestjs/core`, `vite`, `prisma`, `jest`, `vitest`, `tailwindcss`).
- **Collisions / Format Errors:** `0`.

---

## 5. Remaining Limitations

1. **5-Repo Sample Scope:** Phase 3.1 live-tested 5 representative repositories (`react/react`, `vitejs/vite`, `colinhacks/zod`, `fastapi/fastapi`, `pydantic/pydantic`), not all 48 repositories. Full 48-package collection is executed in Phase 3.2.
2. **Synthetic Offline Repo Fixtures:** Until an authenticated artifact download replaces `tests/fixtures/github/synthetic/repository_{200,304,404}.json` with CI artifact exports, offline tests keep them strictly under `github/synthetic/` and labeled `"provenance": "synthetic"`.
