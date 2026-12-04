# Cross-Ecosystem Comparison: npm vs. PyPI (with OSV.dev & deps.dev Verification)

**Research Stream:** R4 — Package Registries & Package Universe  
**Collection Date (UTC):** `2026-12-04T10:42:07Z` – `2026-12-04T10:46:33Z`  
**Scope:** 26 npm candidates + 25 PyPI candidates = 51 live-probed packages (resulting in a validated 48-package cohort: 24 npm + 24 PyPI).

---

## 1. API & Ingestion Comparison Matrix

| Dimension | npm (`registry.npmjs.org` + `api.npmjs.org`) | PyPI (`pypi.org` + `pypistats.org` / BigQuery) | Classification |
|---|---|---|---|
| **Authentication required** | None for public reads | None for public reads | Verified through official documentation & live API testing |
| **CDN & Caching** | Cloudflare (`cache-control: public, max-age=300`, `ETag`, `If-None-Match` → `304`) | Fastly (`cache-control: max-age=900, public`, `ETag`, `x-pypi-last-serial`, `If-None-Match` → `304`) | Verified through live API testing |
| **Full metadata payload (uncompressed)** | Median **2.21 MiB**, max **42.23 MiB** (`prisma`), total **194.78 MiB** across 26 pkgs | Median **875 KiB**, max **5.96 MiB** (`ruff`), total **34.55 MiB** across 25 pkgs | Verified through live API testing |
| **Lightweight metadata option** | `install-v1+json` cuts 54.94% total (still up to 24.6 MiB for `next`), **strips `time`, `repository`, `license`, `maintainers`**; `GET /{pkg}/latest` is **1–16 KiB** (lacks `time`) | `GET /pypi/{pkg}/{ver}/json` cuts **97.02%** total (**25 KiB** median, **144 KiB** max) while keeping `info`, `urls`, `vulnerabilities`, `ownership` | Verified through live API testing |
| **Gzip wire compression** | 87–92% reduction (`prisma`: 42.23 MiB → 5.44 MiB; `next`: 30.19 MiB → 2.30 MiB) | ~82% reduction (`ruff`: 5.96 MiB → 1.05 MiB) | Verified through live API testing |
| **Download counts (native)** | Official `api.npmjs.org/downloads/{point,range}` (18-mo window, 1–3 day lag; **scoped pkgs fail with HTTP 400 on bulk**) | **Broken/deprecated in JSON API (`downloads: -1`)**; requires `pypistats.org` or BigQuery Linehaul dataset | Verified through official documentation & live API testing |
| **Repository URL field** | Dedicated `repository.url` (+ optional `repository.directory` for monorepos); supports bare `owner/repo` shorthand (`vercel/next.js`) | Unstructured `info.project_urls` dict (arbitrary keys: `Source`, `Repository`, `Code`, `Download`, `Homepage`) + `info.home_page` | Verified through live API testing |
| **License metadata quality** | High: `26/26` concise SPDX string in `license` (e.g., `MIT`, `Apache-2.0`, `ISC`) | Fragmented: `15/25` PEP 639 `license_expression`, `4/25` full license text in `info.license`, `4/25` short string, `1/25` classifier-only (`seaborn`), `1/25` missing (`pytorch`) | Verified through live API testing |
| **Deprecation / Yanked signals** | Version-level `deprecated` string (preserved in both full and `install-v1+json`!) | File/version-level `yanked` boolean + `yanked_reason`; `15/25` pkgs have yanked historical releases (`polars`: 67/435) | Verified through live API testing |
| **Built-in vulnerability field** | None in `registry.npmjs.org` packument | `vulnerabilities[]` array included natively in `/pypi/{pkg}/json` (for latest version) | Verified through official documentation & live API testing |
| **Package integrity hashes** | `dist.shasum` (SHA-1) + `dist.integrity` (SRI `sha512-...`) | `urls[].digests` (`sha256`, `blake2b_256`, `md5`) | Verified through live API testing |

---

## 2. Cross-Ecosystem Verification via OSV.dev & deps.dev

We queried `POST https://api.osv.dev/v1/querybatch` across all 51 candidate `(ecosystem, name, latest_version)` tuples and `GET https://api.deps.dev/v3/systems/{eco}/packages/{name}` for the 7 anomaly/mapping cases (`angular`, `@angular/core`, `nestjs`, `@nestjs/core`, `pytorch`, `torch`, `scikit-learn`). **[Verified through live API testing]**

1. **OSV.dev Ecosystem Naming:**
   - Exact ecosystem strings: **`"npm"`** and **`"PyPI"`** (case-sensitive in OSV queries). **[Verified through live API testing]**
   - Across all 51 latest versions, only **3 packages** returned non-zero advisories on their latest/tagged version:
     - `npm:angular@1.8.3` → **10 advisories** (legacy EOL AngularJS, e.g., `GHSA-2qqx-w9hr-q5gx`, `GHSA-2vrf-hf26-jrp5`).
     - `npm:nuxt@4.7.1` → **4 advisories** (`GHSA-96x6-fvhx-49hg`, `GHSA-f3x9-2chm-73c8`, `GHSA-hf59-9xwc-2g4p`, `GHSA-vjh5-4x84-xrqp`).
     - `PyPI:pytorch@1.0.2` → **1 advisory (`PYSEC-2026-1856`)** — an OSV ecosystem mapping quirk where an upstream PyTorch vulnerability (`torch.load` `weights_only`) is attached to the `pytorch` placeholder package! **[Verified through live API testing]**
   - Note: `api.osv.dev/v1/querybatch` returned `HTTP 200` for all 51 queries in a single POST call (~40 KB response). **[Verified through live API testing]**

2. **deps.dev v3 Mapping Check:**
   - All 7 tested packages returned `HTTP 200` on `api.deps.dev/v3` (`systems/npm` and `systems/pypi`), confirming exact default versions matching the live registries (`angular`: `1.8.3`, `@angular/core`: `22.3.2`, `nestjs`: `0.0.1`, `@nestjs/core`: `12.6.3`, `pytorch`: `1.0.2`, `torch`: `2.15.0`, `scikit-learn`: `1.9.1`). **[Verified through live API testing]**

---

## 3. Recommended 48-Package Validated Cohort (24 npm + 24 PyPI)

### Replacements Applied (3 Misleading/Placeholder Names Removed)

| Proposed Name | Issue Verified Live | Replacement | Evidence Summary |
|---|---|---|---|
| `npm:angular` | **EOL / Deprecated AngularJS 1.8.3** | **`npm:@angular/core`** | `angular@1.8.3` has `deprecated` warning, 10 OSV vulns, 2.74M/mo downloads (`angular/angular.js`); `@angular/core@22.3.2` is active, 36.74M/mo (`angular/angular`). |
| `npm:nestjs` | **2015 Placeholder / Abandoned `0.0.1`** | **`npm:@nestjs/core`** | `nestjs@0.0.1` has 1 release, no README, no repo, 76K/mo accidental downloads; `@nestjs/core@12.6.3` has 490 releases, 107.0M/mo (`nestjs/nest`). |
| `pypi:pytorch` | **Official Placeholder `1.0.2`** | **`pypi:torch`** | `pytorch@1.0.2` description says *"The package named for PyTorch is 'torch'"*, no repo/license, 171K/mo accidental downloads; `torch@2.15.0` has 55.3M/mo (`pytorch/pytorch`). |

**[Recommended design decision]**

### Final Cohort Composition (48 Packages)
- **npm (24):** `react`, `vue`, `@angular/core`, `svelte`, `next`, `nuxt`, `express`, `fastify`, `@nestjs/core`, `vite`, `webpack`, `typescript`, `eslint`, `prettier`, `lodash`, `zod`, `axios`, `prisma`, `mongoose`, `playwright`, `jest`, `vitest`, `tailwindcss`, `redux`
- **PyPI (24):** `numpy`, `pandas`, `scipy`, `scikit-learn`, `torch`, `tensorflow`, `fastapi`, `django`, `flask`, `pydantic`, `requests`, `httpx`, `sqlalchemy`, `polars`, `matplotlib`, `seaborn`, `jupyterlab`, `pytest`, `ruff`, `black`, `streamlit`, `transformers`, `xgboost`, `celery`

See [validated_package_universe.csv](validated_package_universe.csv) and [repository_mapping.csv](repository_mapping.csv) for full row-level metrics and verified GitHub mappings.
