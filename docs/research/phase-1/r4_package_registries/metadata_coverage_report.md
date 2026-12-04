# Metadata Coverage & Normalization Report (All 51 Probed / 48 Validated Packages)

**Research Stream:** R4 — Package Registries & Package Universe  
**Collection Date (UTC):** `2026-12-04T10:42:07Z` – `2026-12-04T10:46:33Z`

---

## 1. Overall Coverage Summary (48 Validated Cohort vs. 3 Excluded)

| Signal / Field | npm Validated (24) | PyPI Validated (24) | Combined Validated (48) | Excluded 3 (`angular`, `nestjs`, `pytorch`) | Classification |
|---|---:|---:|---:|---:|---|
| **Registry HTTP 200** | 24/24 (100%) | 24/24 (100%) | **48/48 (100%)** | 3/3 (100%) | Verified through live API testing |
| **Latest Version & Release Count** | 24/24 (100%) | 24/24 (100%) | **48/48 (100%)** | 3/3 (100%) | Verified through live API testing |
| **Normalized GitHub `owner/repo` (HEAD 200)** | 24/24 (100%) | 24/24 (100%) | **48/48 (100%)** | 1/3 (`angular/angular.js` only; `nestjs` & `pytorch` missing) | Verified through live API testing |
| **License Identifiable** | 24/24 (100% SPDX) | 24/24 (100% with classifier fallback) | **48/48 (100%)** | 2/3 (`angular` MIT, `nestjs` ISC; `pytorch` missing) | Verified through live API testing |
| **Dependency Field Present** | 24/24 (`dependencies` or 0-dep leaf) | 22/24 non-null (`numpy`, `ruff` = `null`) | **46/48 non-null** | 0 runtime deps (`angular`/`nestjs` empty, `pytorch` `null`) | Verified through live API testing |
| **Monthly Downloads Available** | 24/24 (`api.npmjs.org`) | 24/24 (`pypistats.org`; PyPI JSON `-1`) | **48/48 (100%)** | 3/3 (all polluted by legacy/typo traffic) | Verified through live API testing |
| **Integrity Hashes (`integrity`/`sha256`)** | 24/24 (100%) | 24/24 (100%) | **48/48 (100%)** | 3/3 (100%) | Verified through live API testing |

---

## 2. Repository URL Normalization Edge Cases (Critical for GitHub Correlation)

Every one of the 48 validated packages resolved to a unique, live-verified (`HTTP HEAD 200`) GitHub `owner/repo` slug ([repository_mapping.csv](repository_mapping.csv)), **but naive URL parsing would fail or mis-map several packages without these rules**: **[Verified through live API testing]**

1. **Bare `owner/repo` Shorthand (npm):**
   - `next@16.5.0` specifies `"repository": {"type": "git", "url": "vercel/next.js"}` without `https://github.com/`. Must match `^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$` per npm `package.json` conventions.
2. **GitHub Organization / Repo Migrations:**
   - `react@19.3.1` now points to `react/react` (`https://github.com/facebook/react` returns `HTTP 301 → https://github.com/react/react`).
   - `prisma@8.0.0-rc.40` points to `prisma/prisma-cli` (`packages/prisma`), while `https://github.com/prisma/prisma` returns `HTTP 301 → https://github.com/prisma/orm`.
   - *Design rule:* Always normalize using the live registry's canonical URL AND follow HTTP 301 redirects when linking historical GitHub metrics. **[Recommended design decision]**
3. **Monorepo Packages (10 of 24 npm packages):**
   - `react` (`packages/react`), `@angular/core` (`packages/core`), `svelte` (`packages/svelte`), `nuxt` (`packages/nuxt`), `@nestjs/core` (`packages/core`), `vite` (`packages/vite`), `prisma` (`packages/prisma`), `jest` (`packages/jest`), `vitest` (`packages/vitest`), `tailwindcss` (`packages/tailwindcss`).
   - *Implication:* GitHub repository stars, PRs, issues, and commit counts apply to the **entire monorepo**, not solely the single npm package (`packages/*`). Downstream analytics must treat GitHub metrics as monorepo-level unless filtered by `repository.directory`. **[Inferred from evidence]**
4. **Unstructured PyPI `project_urls` Keys:**
   - Keys vary wildly (`source`, `Source`, `Source Code`, `Repository`, `repository`, `Code`, `Homepage`, `Download`).
   - `tensorflow` exposes only `Download: https://github.com/tensorflow/tensorflow/tags` and `Homepage: https://www.tensorflow.org/` — requiring fallback scanning of non-standard `project_urls` keys and stripping `/tags` (as well as `/tree/...`, `/blob/...`, `.git`). **[Verified through live API testing]**

---

## 3. License Metadata Quality Audit

- **npm (24/24 clean):** All 24 validated npm packages provide concise SPDX identifiers (`MIT`: 21, `Apache-2.0`: 3 [`typescript`, `prisma`, `playwright`]). **[Verified through live API testing]**
- **PyPI (4 distinct patterns across 24 validated packages):** **[Verified through live API testing]**
  1. **PEP 639 `info.license_expression` (`15/24`):** Clean SPDX expressions (`numpy`, `pandas`, `scikit-learn`, `torch`, `fastapi`, `django`, `flask`, `pydantic`, `httpx`, `sqlalchemy`, `pytest`, `ruff`, `black`, `streamlit`, `xgboost`). Note compound expressions like `numpy` (`BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`) and `torch`.
  2. **Full license text in `info.license` (`4/24`):** `scipy`, `polars`, `matplotlib`, `jupyterlab` embed multi-line copyright/license text; all 4 also provide `License :: OSI Approved :: ...` classifiers.
  3. **Concise free-form strings in `info.license` (`4/24`):** `tensorflow` (`"Apache 2.0"`), `requests` (`"Apache-2.0"`), `transformers` (`"Apache 2.0 License"`), `celery` (`"BSD-3-Clause"`). Requires string normalization to SPDX.
  4. **Classifier-only (`1/24`):** `seaborn` sets both `info.license` and `info.license_expression` to `null`, exposing license only via `info.classifiers` (`"License :: OSI Approved :: BSD License"`).

---

## 4. Dependency, Release-Tag & Deprecation Quality Caveats

- **Zero runtime dependencies ≠ missing metadata:** **[Verified through live API testing]**
  - On npm, `react`, `prettier`, `lodash`, `zod`, and `tailwindcss` (v4.3.5) have `0` runtime `dependencies` (with `dependencies` key omitted from `package.json`).
  - On PyPI, `numpy` and `ruff` have `info.requires_dist == null` because they ship self-contained native extensions/binaries.
- **Pre-release tagged as `latest`:** `prisma` currently has `dist-tags.latest == "8.0.0-rc.40"` (`prev == "7.10.1"`). Release cadence analytics should inspect `dist-tags` and semver pre-release suffixes (`-rc`, `-beta`, `-canary`). **[Verified through live API testing]**
- **Yanked releases on PyPI:** `15/24` validated PyPI packages contain yanked historical releases (`polars` has `67/435` yanked releases, `transformers` `6/258`, `ruff` `4/433`). Release-history analyzers must filter `yanked == true` when computing active release cadence or latest stable versions. **[Verified through live API testing]**
