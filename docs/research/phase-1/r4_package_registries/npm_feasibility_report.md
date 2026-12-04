# npm Registry & Downloads API Feasibility Report

**Research Stream:** R4 — Package Registries & Package Universe  
**Collection Date (UTC):** `2026-12-04T10:42:07Z` – `2026-12-04T10:46:33Z`  
**Authentication:** Unauthenticated public HTTP `GET` requests only (zero tokens/keys).  
**Sample Directory (retained outside Git):** `~/Desktop/OpenSource_Radar_Phase1_Evidence/04_package_registries/npm/samples/`

---

## 1. Official Documentation & Endpoint Architecture

- **Registry Metadata Endpoints (`registry.npmjs.org`):** **[Verified through official documentation]** ([npm/registry `REGISTRY-API.md`](https://github.com/npm/registry/blob/main/docs/REGISTRY-API.md) and [`responses/package-metadata.md`](https://github.com/npm/registry/blob/main/docs/responses/package-metadata.md))
  - `GET /{package}` returns the full package metadata document ("packument") when `Accept: application/json` (or no `Accept` header) is sent, and returns abbreviated install-only metadata when `Accept: application/vnd.npm.install-v1+json` is sent.
  - `GET /{package}/{version}` (where `{version}` can be `latest` or an explicit version string) returns the single-version `package.json`-derived document plus registry fields (`dist`, `_npmUser`, `_npmVersion`, etc.).
  - `GET /-/v1/search` provides full-text search with `quality`, `popularity`, `maintenance` scores (`size` max 250).
  - Scoped packages (e.g., `@angular/core`, `@nestjs/core`) work directly on `registry.npmjs.org/@scope/pkg` (and percent-encoded `%2f`).
- **Downloads API (`api.npmjs.org`):** **[Verified through official documentation]** ([`download-counts.md`](https://github.com/npm/registry/blob/main/docs/download-counts.md))
  - `GET https://api.npmjs.org/downloads/point/{period}/{package}` returns a single aggregate download integer (`last-day`, `last-week`, `last-month`, `last-year`, or `YYYY-MM-DD:YYYY-MM-DD`).
  - `GET https://api.npmjs.org/downloads/range/{period}/{package}` returns daily breakdown arrays.
  - **Hard constraints:** Maximum **18-month** query window per request (data starts `2015-01-10`); daily map-reduce pipeline from AWS S3 logs lags by **1–3 days**; **bulk comma-separated queries (`/downloads/point/last-month/pkg1,pkg2`) are capped at 128 packages / 365 days and DO NOT support scoped packages (`@scope/pkg`)**.
  - Per-version download counts (`GET /versions/{package}/last-week`) cover only the previous 7 days and require percent-encoding `/` as `%2F` for scoped packages.

---

## 2. Live API Testing: Full Packument vs. Abbreviated (`install-v1`) vs. `/{package}/latest`

All 26 npm candidates (24 proposed + 2 replacement candidates `@angular/core` and `@nestjs/core`) returned **`HTTP 200`** across all three metadata endpoints and the downloads endpoint. **[Verified through live API testing]**

### 2.1 Aggregate Size & Latency Measurements (26 Packages, Uncompressed `Accept-Encoding: identity`)

| Metric | `GET /{pkg}` (Full Packument) | `GET /{pkg}` (`Accept: application/vnd.npm.install-v1+json`) | `GET /{pkg}/latest` (Single Version) |
|---|---:|---:|---:|
| **Minimum payload** | 1,530 B (`nestjs`) | 562 B (`nestjs`) | 995 B (`nestjs`) |
| **Median payload** | 2,320,989 B (~2.21 MiB) | 1,214,207 B (~1.16 MiB) | 4,362 B (~4.3 KiB) |
| **Maximum payload** | 44,286,043 B (42.23 MiB, `prisma`) | 25,800,986 B (24.61 MiB, `next`) | 15,919 B (~15.5 KiB, `webpack`) |
| **Total across 26 pkgs** | 204,242,976 B (194.78 MiB) | 92,040,151 B (87.78 MiB) | 123,322 B (~120.4 KiB) |
| **Aggregate reduction vs Full** | — | **54.94%** | **99.94%** |
| **Latency (min / median / max)** | 87.4 / 326.5 / 3,030.3 ms | 69.1 / 172.2 / 1,710.9 ms | 59.4 / 355.1 / 653.4 ms |

**[Verified through live API testing]**

### 2.2 Top 5 Largest npm Packuments (Canary/RC Release Bloat)

| Package | Releases | Full Bytes | Abbreviated Bytes | Reduction | `/{pkg}/latest` Bytes |
|---|---:|---:|---:|---:|---:|
| `prisma` | 9,458 | 44,286,043 (42.23 MiB) | 23,382,728 (22.30 MiB) | 47.20% | 2,844 |
| `vite` | 773 | 39,058,875 (37.25 MiB) | 2,374,830 (2.26 MiB) | 93.92% | 5,333 |
| `next` | 4,071 | 31,658,610 (30.19 MiB) | 25,800,986 (24.61 MiB) | 18.50% | 2,775 |
| `playwright` | 5,807 | 17,102,361 (16.31 MiB) | 8,236,265 (7.85 MiB) | 51.84% | 2,626 |
| `typescript` | 3,903 | 16,010,367 (15.27 MiB) | 8,816,886 (8.41 MiB) | 44.93% | 4,833 |

**[Verified through live API testing]**

**Why abbreviated reduction varies dramatically (18.5% to 93.9%):**  
In `vite` (773 releases), full metadata contains huge historical `readme` / `_npmOperationalInternal` / maintainer blocks, so stripping them cuts 93.92%. In `next` (4,071 releases, heavy canary cadence) and `prisma` (9,458 releases), each version object carries substantial `dependencies`, `optionalDependencies`, `peerDependencies`, and `dist` blocks, which are *retained* in `install-v1+json` — keeping abbreviated payloads at 22–25 MiB uncompressed! **[Inferred from evidence]**

### 2.3 Wire Compression (`Accept-Encoding: gzip`) & Caching (`ETag` / `304`)

- **Gzip compression:** **[Verified through live API testing]**
  - `prisma` full packument: 44,286,043 B uncompressed → **5,702,523 B** (5.44 MiB) gzipped (**87.1% reduction**, 736.9 ms).
  - `next` full packument: 31,658,610 B → **2,415,566 B** (2.30 MiB) gzipped (**92.4% reduction**, 467.2 ms).
  - `react` full packument: 7,189,766 B → **1,398,298 B** gzipped (315.7 ms); abbreviated: 2,995,874 B → **1,193,230 B** gzipped (177.7 ms).
- **HTTP Caching & Conditional `304 Not Modified`:** **[Verified through live API testing]**
  - Cloudflare CDN sits in front of `registry.npmjs.org` (`server: cloudflare`, `cf-cache-status: HIT`, `cache-control: public, max-age=300`, `vary: accept-encoding, accept`).
  - `GET https://registry.npmjs.org/lodash` returned `ETag: "2bdf858b6e1437d04594699e85e5a67e"`. Re-querying with `If-None-Match` returned **`HTTP 304 Not Modified`** with **0 body bytes** in **59.4 ms**.

### 2.4 Field-Level Audit: Full vs. Abbreviated (`install-v1+json`)

Tested across all 26 packages (`0/26` exceptions): **[Verified through live API testing]**

| Field | Present in Full `GET /{pkg}` | Present in Abbreviated (`install-v1+json`) | Present in `GET /{pkg}/latest` |
|---|---|---|---|
| `name`, `dist-tags`, `versions` | Yes (26/26) | Yes (26/26) | Single version only |
| `time` (`created`, `modified`, per-version timestamps) | Yes (26/26) | **STRIPPED (0/26)** — only top-level `modified` remains | **NO** |
| `maintainers` | Yes (26/26) | **STRIPPED (0/26)** | Yes (version-level) |
| `repository` | Yes (25/26; missing on `nestjs`) | **STRIPPED (0/26)** | Yes (25/26) |
| `license` | Yes (26/26) | **STRIPPED (0/26)** | Yes (26/26) |
| `keywords` | Yes (where defined) | **STRIPPED (0/26)** | Yes (where defined) |
| `readme` | Yes (26/26, up to 64 KiB) | **STRIPPED (0/26)** | **NO** (`readmeFilename` only) |
| `deprecated` (inside version object) | Yes when deprecated (`angular@1.8.3`) | **PRESERVED** (`angular@1.8.3` retains `deprecated`) | Yes when deprecated |
| `dependencies`, `peerDependencies`, `optionalDependencies`, `engines`, `bin`, `dist` | Yes (inside version objects) | **PRESERVED** | Yes |

### 2.5 Downloads API Bulk Limitation Verification

- `GET https://api.npmjs.org/downloads/point/last-month/express,lodash,react` → **`HTTP 200`** (278 B, 1,033.8 ms). **[Verified through live API testing]**
- `GET https://api.npmjs.org/downloads/point/last-month/@angular/core,@nestjs/core` → **`HTTP 400`** (480.8 ms). Scoped packages MUST be fetched individually from `api.npmjs.org`. **[Verified through live API testing]**

---

## 3. Critical Package Anomalies Discovered in Proposed 24-Package npm List

1. **`angular` vs `@angular/core` (Legacy/Deprecated Trap):** **[Verified through live API testing]**
   - `GET https://registry.npmjs.org/angular` returns **AngularJS 1.8.3** (144 releases, `repository: angular/angular.js`), explicitly marked **`deprecated`**: *"For the actively supported Angular, see https://www.npmjs.com/package/@angular/core. AngularJS support has officially ended..."*. Monthly downloads: **2,738,965**.
   - `GET https://registry.npmjs.org/@angular/core` returns modern **Angular 22.3.2** (1,138 releases, `repository: angular/angular`, `directory: packages/core`), NOT deprecated. Monthly downloads: **36,742,446** (13.4× higher).
2. **`nestjs` vs `@nestjs/core` (Placeholder/Squatted Trap):** **[Verified through live API testing]**
   - `GET https://registry.npmjs.org/nestjs` returns an abandoned **2015-12-27** `0.0.1` package (1 release, 1,530 B packument, `readme: "ERROR: No README data found!"`, **no `repository`**, **no `homepage`**, description `"web framework"`). Monthly downloads: **76,277** (accidental installs).
   - `GET https://registry.npmjs.org/@nestjs/core` returns the real **NestJS 12.6.3** (490 releases, `repository: nestjs/nest`, `directory: packages/core`). Monthly downloads: **107,002,724** (1,403× higher).
3. **`next` Bare Repository Shorthand:** **[Verified through live API testing]**
   - `next@16.5.0` declares `"repository": {"type": "git", "url": "vercel/next.js"}` — bare `owner/repo` shorthand without `https://github.com/` or `github:` prefix. Naive URL regexes fail unless npm bare shorthand is supported.
4. **`react` GitHub Org Migration (`facebook/react` → `react/react`):** **[Verified through live API testing]**
   - `react@19.3.1` declares `"repository": {"url": "git+https://github.com/react/react.git", "directory": "packages/react"}`. Live `HEAD https://github.com/facebook/react` returns **`HTTP 301`** redirecting to `https://github.com/react/react` (`HTTP 200`).
5. **`prisma` RC-as-Latest & Repo Mapping:** **[Verified through live API testing]**
   - `prisma` currently tags **`8.0.0-rc.40`** as `dist-tags.latest` (with `prev: 7.10.1`), has 9,458 releases (44.29 MB packument), and points `repository.url` to `https://github.com/prisma/prisma-cli.git` (`directory: packages/prisma`), while `https://github.com/prisma/prisma` redirects `301` to `https://github.com/prisma/orm`.

---

## 4. Recommended Ingestion Architecture for npm

1. **Cohort Correction:** Replace `angular` → `@angular/core` and `nestjs` → `@nestjs/core`. **[Recommended design decision]**
2. **HTTP Transport:** Always send `Accept-Encoding: gzip` and persist `ETag` to issue `If-None-Match` conditional requests (`304 Not Modified` saves 100% of body bandwidth during daily polls). **[Recommended design decision]**
3. **Metadata Strategy:**
   - Do **NOT** rely solely on `application/vnd.npm.install-v1+json` for OpenSource Radar because it strips `time`, `repository`, `license`, and `maintainers`. **[Inferred from evidence]**
   - Use **two-tier ingestion**:
     - *Fast daily check:* `GET /{pkg}/latest` (1–16 KB) for version bumps, `deprecated`, `license`, `repository`, `dependencies`; or `GET /{pkg}` with `Accept-Encoding: gzip` + `If-None-Match` when full release history (`time`, `versions`, `dist-tags`) is needed (max ~5.7 MB compressed for `prisma`). **[Recommended design decision]**
4. **Downloads Ingestion:** Batch unscoped packages via `/downloads/point/last-month/{csv_list}` (up to 128 per call) and query scoped packages (`@angular/core`, `@nestjs/core`) individually. **[Recommended design decision]**
