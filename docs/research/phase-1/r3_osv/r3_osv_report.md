# Research Stream R3 — OSV.dev Security Data Research Report

**Project:** OpenSource Radar — Phase 1 Research  
**Stream:** R3 (OSV.dev Security Data Researcher)  
**Evidence Directory:** `/Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/`  
**Live API Test Window (UTC):** `2026-12-04T10:41:18Z` to `2026-12-04T10:44:10Z`  
**Authentication Used:** None (100% public unauthenticated requests)

> **Evidence Classification Legend**  
> Every factual conclusion in this report is explicitly tagged with one of the following classifications:  
> - `Verified through live API testing`  
> - `Verified through official documentation`  
> - `Inferred from evidence`  
> - `Recommended design decision`  
> - `Not verified`

---

## 1. Executive Summary

- **Unauthenticated, Zero-Key Access (`Verified through official documentation` & `Verified through live API testing`):** `https://api.osv.dev` requires no API keys, tokens, or sign-up. All 49 live HTTP probes (`POST /v1/query`, `POST /v1/querybatch`, `GET /v1/vulns/{id}`) succeeded unauthenticated with HTTP `200` (or expected `400`/`404` on negative test cases).
- **Rate Limits & Payload Limits (`Verified through official documentation`):** OSV.dev currently enforces **no rate limits** on the public API. Responses are capped at **32 MiB** over HTTP/1.1, with **no size limit** over HTTP/2 (`h2`/`h3` advertised via `alt-svc: h3=":443"` in live response headers).
- **Advisory Count Inflation on PyPI (`Verified through live API testing`):** Package-level queries without a version returned **both** `GHSA-*` and `PYSEC-*` records for the same underlying CVE. Specifically:
  - `PyPI/django`: **324** raw records collapsed to **162** unique alias clusters (**2.00x inflation**).
  - `PyPI/requests`: **16** raw records collapsed to **8** unique alias clusters (**2.00x inflation**).
  - `PyPI/fastapi`: **3** raw records collapsed to **2** unique alias clusters (**1.50x inflation**).
- **Missing Quantitative Severity (`Verified through live API testing`):** In `PyPI/django`, **127 of 324** records (**39.2%**) lack both `severity[]` (CVSS) and `database_specific.severity`. In `PyPI/requests`, **5 of 16** (**31.3%**) lack both. In `npm/axios`, **1 of 56** records lacks all severity fields (`MAL-2026-2307` has neither `severity[]` nor `database_specific.severity`, while `GHSA-8hc4-vh64-cxmj` lacks `severity[]` but has `database_specific.severity: "HIGH"`).
- **Historical vs. Patched Versions (`Verified through live API testing`):** Querying without a version returns full historical baggage, whereas querying specific patched releases cleanly drops exposure to `0` (`npm/axios@1.20.0`, `npm/lodash@4.18.1`, `PyPI/django@6.0.8`, `PyPI/requests@2.33.1`, `PyPI/fastapi@0.115.12` all returned `0` advisories).
- **Pagination Behavior (`Verified through live API testing` & `Verified through official documentation`):** Triggered live on `Debian/linux`. Observed **3,000** records/page on `POST /v1/query` (`7.15 MB` page 1, `7.90 MB` page 2, `0` overlapping IDs) and **1,000** records/page on `POST /v1/querybatch`.

---

## 2. Verified API Endpoints & Live Testing Results

All endpoint behaviors below were verified against `https://google.github.io/osv.dev/api/` (`post-v1-query`, `post-v1-querybatch`, `get-v1-vulns`) and tested live using Python 3 `urllib.request` in `~/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/run_osv_tests.py` and `run_osv_followup.py`. Full details are tabulated in [osv_endpoint_matrix.csv](osv_endpoint_matrix.csv).

### 2.1 `POST /v1/query` — Package-Level vs. Version-Specific Queries

- **Endpoint & Inputs (`Verified through official documentation`):** Accepts JSON body with either `package: {name, ecosystem}` or `package: {purl}` (mutually exclusive), plus optional `version` or `commit` (mutually exclusive), plus optional `page_token`.
- **Case Sensitivity & Normalization (`Verified through official documentation` & `Verified through live API testing`):** Ecosystem strings are strictly case-sensitive (`PyPI`, `npm`). Sending `"ecosystem": "pypi"` returned HTTP `400` with `{"code": 3, "message": "invalid ecosystem"}` ([edge_case_sensitivity_pypi_lowercase.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/edge_case_sensitivity_pypi_lowercase.json)). Package names are matched exactly except PyPI (PEP 503 normalized), NuGet (case-insensitive), and crates.io (case-insensitive, `-` = `_`).
- **Dual-Version Rejection (`Verified through live API testing`):** Specifying a version in both `package.purl` and top-level `version` returned HTTP `400` with `{"code": 3, "message": "version specified in params and PURL query"}` ([edge_400_both_version_and_purl_version.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/edge_400_both_version_and_purl_version.json)).
- **PURL Equivalence (`Verified through live API testing`):** `{"package": {"purl": "pkg:pypi/requests@2.25.0"}}` returned identical byte length (`29,232` bytes) and `8` advisories as `{"package": {"name": "requests", "ecosystem": "PyPI"}, "version": "2.25.0"}` ([edge_purl_pypi_requests.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/edge_purl_pypi_requests.json)).

#### Live `POST /v1/query` Comparison Table (`Verified through live API testing`)

| Ecosystem / Package | Version Queried | HTTP Status | Latency (ms) | Payload (bytes) | Raw Advisories Returned | Representative Advisory IDs / Sample Link |
|---|---|---:|---:|---:|---:|---|
| `npm/lodash` | *(none — package-wide)* | 200 | 598.82 | 43,381 | 10 | `GHSA-29mw-wpgm-hmr9` … ([npm_lodash_pkg.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_lodash_pkg.json)) |
| `npm/lodash` | `4.17.20` | 200 | 774.33 | 22,476 | 4 | `GHSA-29mw-wpgm-hmr9`, `GHSA-35jh-r3h4-6jhm`, `GHSA-r5fr-rjxr-66jc`, `GHSA-xxjr-mmjv-4gpg` ([npm_lodash_4_17_20.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_lodash_4_17_20.json)) |
| `npm/lodash` | `4.17.21` | 200 | 480.90 | 13,450 | 2 | `GHSA-r5fr-rjxr-66jc`, `GHSA-xxjr-mmjv-4gpg` ([npm_lodash_4_17_21.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_lodash_4_17_21.json)) |
| `npm/lodash` | `4.17.23` | 200 | 547.35 | 7,999 | 2 | `GHSA-f23m-r3pf-42rh`, `GHSA-r5fr-rjxr-66jc` ([npm_lodash_4_17_23.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_lodash_4_17_23.json)) |
| `npm/lodash` | `4.18.0` | 200 | 796.18 | 4,295 | 1 | `GHSA-f23m-r3pf-42rh` (fixed in `4.18.1`) ([npm_lodash_4_18_0.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_lodash_4_18_0.json)) |
| `npm/lodash` | `4.18.1` | 200 | 511.01 | 2 | 0 | `{}` ([npm_lodash_4_18_1.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_lodash_4_18_1.json)) |
| `npm/axios` | *(none — package-wide)* | 200 | 1,402.53 | 521,829 | 56 | 55 `GHSA-*`, 1 `MAL-2026-2307` ([npm_axios_pkg.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_axios_pkg.json)) |
| `npm/axios` | `0.21.1` | 200 | 1,145.41 | 206,368 | 24 | `GHSA-cph5-m8f7-6c5x` … ([npm_axios_0_21_1.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_axios_0_21_1.json)) |
| `npm/axios` | `1.8.4` | 200 | 1,218.40 | 303,617 | 32 | `GHSA-35jp-ww65-95wh` … ([npm_axios_1_8_4.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_axios_1_8_4.json)) |
| `npm/axios` | `1.18.0` | 200 | 882.31 | 124,047 | 12 | All 12 fixed in `1.20.0` ([npm_axios_1_18_0.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_axios_1_18_0.json)) |
| `npm/axios` | `1.20.0` | 200 | 508.82 | 2 | 0 | `{}` ([npm_axios_1_20_0.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/npm_axios_1_20_0.json)) |
| `PyPI/django` | *(none — package-wide)* | 200 | 2,453.13 | 917,422 | 324 | 162 `GHSA-*` + 162 `PYSEC-*` ([pypi_django_pkg.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_django_pkg.json)) |
| `PyPI/django` | `3.2.0` | 200 | 1,266.63 | 239,175 | 66 | `GHSA-2gwj-7jmv-h26r` … ([pypi_django_3_2_0.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_django_3_2_0.json)) |
| `PyPI/django` | `5.1.8` | 200 | 1,022.12 | 123,566 | 28 | `GHSA-3h9f-r86x-qvjx` … ([pypi_django_5_1_8.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_django_5_1_8.json)) |
| `PyPI/django` | `5.2.9` | 200 | 1,110.14 | 159,931 | 52 | `GHSA-2mcm-79hx-8fxw` … ([pypi_django_5_2_9.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_django_5_2_9.json)) |
| `PyPI/django` | `6.0.3` | 200 | 910.05 | 120,421 | 36 | `GHSA-3h9f-r86x-qvjx` … ([pypi_django_6_0_3.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_django_6_0_3.json)) |
| `PyPI/django` | `6.0.8` | 200 | 562.67 | 2 | 0 | `{}` ([pypi_django_6_0_8.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_django_6_0_8.json)) |
| `PyPI/requests` | *(none — package-wide)* | 200 | 673.97 | 49,191 | 16 | 8 `GHSA-*` + 8 `PYSEC-*` ([pypi_requests_pkg.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_requests_pkg.json)) |
| `PyPI/requests` | `2.25.0` | 200 | 600.08 | 29,232 | 8 | 4 `GHSA-*` + 4 `PYSEC-*` ([pypi_requests_2_25_0.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_requests_2_25_0.json)) |
| `PyPI/requests` | `2.32.3` | 200 | 613.89 | 14,055 | 4 | 2 `GHSA-*` + 2 `PYSEC-*` ([pypi_requests_2_32_3.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_requests_2_32_3.json)) |
| `PyPI/requests` | `2.33.1` | 200 | 567.18 | 2 | 0 | `{}` ([pypi_requests_2_33_1.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_requests_2_33_1.json)) |
| `PyPI/fastapi` | *(none — package-wide)* | 200 | 620.08 | 11,421 | 3 | `GHSA-8h2j-cgx8-6xv7`, `PYSEC-2021-100`, `PYSEC-2024-38` ([pypi_fastapi_pkg.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_fastapi_pkg.json)) |
| `PyPI/fastapi` | `0.100.0` | 200 | 504.83 | 3,441 | 1 | `PYSEC-2024-38` ([pypi_fastapi_0_100_0.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_fastapi_0_100_0.json)) |
| `PyPI/fastapi` | `0.115.12` | 200 | 488.25 | 2 | 0 | `{}` ([pypi_fastapi_0_115_12.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pypi_fastapi_0_115_12.json)) |

> **Latency Note (`Verified through live API testing` & `Verified through official documentation`):** Official SLOs for `POST /v1/query` target `P50 <= 300ms, P90 <= 500ms, P95 <= 1s`. Our single-request round-trip measurements from macOS over HTTPS (including TCP/TLS handshake per unpooled `urllib.request` call) ranged from `480.90 ms` (`lodash@4.17.21`) to `2,453.13 ms` (`django` package-wide, 917 KB) and `5,207.44 ms` (`tensorflow` package-wide, 861 vulns, 4.41 MB). Connection reuse (HTTP/2 keep-alive) is expected to substantially reduce per-request TLS overhead (`Inferred from evidence`).

### 2.2 `GET /v1/vulns/{id}` — Full Advisory Retrieval

- **Behavior (`Verified through official documentation` & `Verified through live API testing`):** Returns the complete OSV JSON record for a case-sensitive ID (`GHSA-*`, `PYSEC-*`, `CVE-*`, `MAL-*`, `ALEA-*`, etc.). Missing IDs return HTTP `404` with `{"code": 5, "message": "Vulnerability not found"}` ([edge_404_vuln_not_found.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/edge_404_vuln_not_found.json)).
- **Withdrawn Records (`Verified through official documentation` & `Verified through live API testing`):** `POST /v1/query` excludes records with a `withdrawn` timestamp, whereas `GET /v1/vulns/{id}` still returns them with `"withdrawn": "<RFC3339-UTC>"`. Verified live on `ALEA-2021:4152` (HTTP `200`, `451` bytes, `"withdrawn": "2026-05-06T09:12:32.087522Z"`, [vuln_withdrawn_ALEA-2021:4152.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/vuln_withdrawn_ALEA-2021:4152.json)).
- **CVE Records vs. Ecosystem Records (`Verified through live API testing`):** Querying `GET /v1/vulns/CVE-2020-28500`, `CVE-2021-23337`, and `CVE-2026-4800` returned HTTP `200` with NVD/CVEListV5-converted OSV records (~10 KB each), which omit `database_specific.severity` (unlike their `GHSA-*` counterparts) and carry `aliases: ["GHSA-..."]`.

---

## 3. Batch Query Experiment & Pagination Deep-Dive

### 3.1 `POST /v1/querybatch` Experiment (`Verified through live API testing`)

- **Capacity & Ordering (`Verified through official documentation` & `Verified through live API testing`):** Accepts up to **1,000** queries per `POST /v1/querybatch` request. The `results[]` array strictly preserves input ordering.
- **Minimal Payload Schema (`Verified through live API testing`):** Each item in `results[i].vulns[]` contains **only two fields**: `id` (string) and `modified` (UTC RFC3339 string), e.g., `{"id": "GHSA-29mw-wpgm-hmr9", "modified": "2025-09-29T21:12:31.102523Z"}`. No `summary`, `severity`, `aliases`, `published`, or `affected` fields are returned ([querybatch_mixed.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/querybatch_mixed.json)).
- **Mixed 8-Query Experiment (`Verified through live API testing`):** Batching 7 versioned npm/PyPI queries + 1 package-wide `PyPI/tensorflow` query completed in `7,007.09 ms` (`65,860` bytes total), returning exact per-index counts `[4, 2, 24, 66, 8, 4, 1, 861]` matching individual `/v1/query` calls with **zero** `next_page_token` flags (because `tensorflow` had 861 < 1,000 and total was 970 < 3,000).
- **Bandwidth Savings (`Inferred from evidence`):** For `PyPI/tensorflow` (861 advisories), `POST /v1/query` returned `4,406,240` bytes (`~4.41 MB`), whereas the equivalent `querybatch` slice returned ~`58 KB` (`~76x` smaller), making `querybatch` ideal for watchlist screening and cache-freshness checks via `modified`.

### 3.2 Pagination Verification (`Verified through live API testing` & `Verified through official documentation`)

Official docs state that pagination triggers when `POST /v1/query` exceeds **1,000** vulnerabilities (or **20 seconds**) and when `POST /v1/querybatch` has any single query > **1,000** vulnerabilities or total queryset > **3,000** vulnerabilities (noting page sizes may vary due to threading).

- **`POST /v1/query` Pagination (`Debian/linux`, [pagination_linux_page1.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pagination_linux_page1.json) & [pagination_linux_page2.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/pagination_linux_page2.json)):**
  - Page 1: HTTP `200`, `7,603.76 ms`, `7,148,855` bytes, **3,000** vulnerabilities, `next_page_token` present.
  - Page 2 (passing `page_token` from Page 1): HTTP `200`, `12,161.26 ms`, `7,903,745` bytes, **3,000** vulnerabilities, `next_page_token` present, **0 overlapping IDs** with Page 1.
- **`POST /v1/querybatch` Pagination ([querybatch_pagination_page1.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/querybatch_pagination_page1.json) & [querybatch_pagination_page2.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/querybatch_pagination_page2.json)):**
  - Page 1 (`[npm/lodash@4.17.20, Debian/linux, PyPI/fastapi@0.100.0]`): HTTP `200`, `5,403.08 ms`, `71,877` bytes. Item 0 returned `4` vulns (no token); Item 1 (`Debian/linux`) returned **1,000** vulns + per-item `next_page_token`; Item 2 returned `1` vuln (no token).
  - Page 2 (resubmitting only Item 1 with its `page_token`): HTTP `200`, `5,644.02 ms`, `71,992` bytes, returned next **1,000** vulns + new `next_page_token`.

---

## 4. OSV Security Data Dictionary & Live Field Analysis

### 4.1 Core Fields (`Verified through official documentation` & `Verified through live API testing`)

| Field | Type / Format | Semantics & Live Observations |
|---|---|---|
| `id` | `string` | Primary advisory identifier. Prefix indicates upstream source: `GHSA-*` (GitHub Advisory Database), `PYSEC-*` (PyPI Advisory Database), `CVE-*` (NVD/CVEListV5 conversion), `MAL-*` (OpenSSF Malicious Packages), `OSV-*` (OSS-Fuzz), `ALEA-*` (AlmaLinux), etc. |
| `aliases` | `string[]` | Cross-database identifiers for the *same* underlying vulnerability (e.g., `CVE-2024-47081`, `PYSEC-2026-1872`, `GHSA-9hjg-9r4m-mvj7`). **Critical observation:** OSV.dev continuously recomputes aliases in batches; whenever `aliases` changes, `modified` is updated (`Verified through official documentation`). |
| `upstream` / `related` | `string[]` | Schema supports distinguishing upstream root-cause IDs vs. related non-identical issues (`Verified through official documentation`). |
| `published` | `string` (RFC3339 UTC) | Timestamp when the advisory was first published. |
| `modified` | `string` (RFC3339 UTC) | Last modification timestamp (changes on range updates, severity edits, alias enrichment, or withdrawal). Used in `querybatch` and GCS `modified_id.csv` for incremental cache invalidation. |
| `withdrawn` | `string` (RFC3339 UTC, optional) | Present only if retracted/invalidated (e.g., `ALEA-2021:4152`). Excluded from `POST /v1/query` & `POST /v1/querybatch`; still returned by `GET /v1/vulns/{id}` and GCS dumps. |
| `severity[]` | `[{type, score, source?}]` | Quantitative CVSS vector strings: `CVSS_V2`, `CVSS_V3` (`>=3.0 <4.0`), `CVSS_V4` (`>=4.0 <5.0`). Can appear at top level OR per `affected[]` entry (schema forbids both simultaneously). **Live finding:** `GHSA-2gwj-7jmv-h26r` carries *both* `CVSS_V3` and `CVSS_V4` vectors simultaneously ([vuln_GHSA-2gwj-7jmv-h26r.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/vuln_GHSA-2gwj-7jmv-h26r.json)). |
| `database_specific.severity` | `string` (non-standard, optional) | Source-specific qualitative label such as `"LOW"`, `"MODERATE"`, `"HIGH"`, `"CRITICAL"` emitted by GHSA records. Absent on `PYSEC-*`, `CVE-*`, and `MAL-*` records tested. |
| `affected[].ranges[]` | `[{type, repo?, events[]}]` | Version intervals defined by `events`: `introduced` (`"0"` = earliest possible version), `fixed` (exclusive upper bound), `last_affected` (inclusive upper bound), `limit` (`"*"` = infinity). `type` is `SEMVER`, `ECOSYSTEM`, or `GIT`. |
| `affected[].versions[]` | `string[]` (optional) | Explicit enumerated affected version strings. Omitted when empty in API output (present but empty in GCS exports). Essential when no range exists (e.g., `MAL-2026-2307` lists `["0.30.4", "1.14.1"]` with no `ranges[]`, [vuln_MAL-2026-2307.json](file:///Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/vuln_MAL-2026-2307.json)). |

### 4.2 Live Field Coverage Across 5 Test Packages (`Verified through live API testing`)

| Package | Raw Records | Deduped Alias Clusters | ID Prefixes | Has `severity[]` | Has `CVSS_V3` | Has `CVSS_V4` | Has `database_specific.severity` | Missing ALL Severity | Has `affected[].versions` | Range Types Observed |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|
| `npm/lodash` | 10 | 10 | GHSA: 10 | 9 (90%) | 9 | 1 | 10 (100%) | **0 (0%)** | 8 (80%) | `SEMVER` (38), `ECOSYSTEM` (7) |
| `npm/axios` | 56 | 56 | GHSA: 55, MAL: 1 | 54 (96%) | 30 | 26 | 55 (98%) | **1 (1.8%)** | 2 (3.6%) | `SEMVER` (86) |
| `PyPI/django` | 324 | 162 | GHSA: 162, PYSEC: 162 | 193 (60%) | 179 | 144 | 162 (50%) | **127 (39.2%)** | 322 (99.4%) | `ECOSYSTEM` (590), `GIT` (10), `SEMVER` (1) |
| `PyPI/requests` | 16 | 8 | GHSA: 8, PYSEC: 8 | 10 (63%) | 9 | 2 | 8 (50%) | **5 (31.3%)** | 16 (100%) | `ECOSYSTEM` (16), `GIT` (3) |
| `PyPI/fastapi` | 3 | 2 | GHSA: 1, PYSEC: 2 | 2 (67%) | 2 | 1 | 1 (33%) | **1 (33.3%)** | 3 (100%) | `ECOSYSTEM` (3), `GIT` (2) |

**Key Takeaway (`Inferred from evidence`):** Because `PYSEC-*` records frequently omit `severity[]` and `database_specific.severity` (e.g., `PYSEC-2023-74` and `PYSEC-2021-100` both have `severity: null` and `db_severity: null`), merging alias clusters (`PYSEC-*` + `GHSA-*`) recovers CVSS severity from the sibling `GHSA-*` record in almost all cases!

---

## 5. Version Matching Semantics (`npm` vs. `PyPI` vs. `GIT`)

- **`npm` (`SEMVER`) (`Verified through official documentation` & `Verified through live API testing`):**
  - `npm` packages predominantly use `ranges[].type = "SEMVER"`, ordered strictly by **SemVer 2.0.0 section 11** (no leading `v`).
  - Because SemVer 2.0.0 is a strict mathematical total order, OSV.dev can evaluate `[introduced, fixed)` intervals **without** enumerating every version in `affected[].versions`. Indeed, `54/56` `npm/axios` records omit `affected[].versions` completely, and `GHSA-f23m-r3pf-42rh` (`npm/lodash`) lists only `versions: ["4.17.23"]` while its `SEMVER` range `[4.17.23, 4.18.1)` still correctly matched `4.18.0` in our live query!
- **`PyPI` (`ECOSYSTEM` / PEP 440) (`Verified through official documentation` & `Verified through live API testing`):**
  - Python packages follow **PEP 440** (epochs, pre-releases like `5.0a1`, `5.2a1`, post-releases, `.dev` releases — directly observed in `PyPI/django` `GHSA-6w2r-r2m5-xq5w`), which violates SemVer 2.0.0. Therefore, PyPI advisories use `ranges[].type = "ECOSYSTEM"`.
  - Per the OSV Schema, ecosystem-independent consumers cannot evaluate arbitrary `ECOSYSTEM` ranges without ecosystem-specific version comparators (e.g., `packaging.version` for PEP 440). To mitigate this, OSV.dev's ingestion pipeline runs version enumeration against PyPI and populates `affected[].versions[]` (`99.4%`–`100%` populated across `django`, `requests`, `fastapi`).
  - Note: When querying `POST /v1/query` with a `version`, OSV.dev itself performs server-side matching (`Verified through official documentation`: *"A fuzzy match is done against upstream versions"*).
- **`GIT` Ranges (`Verified through official documentation` & `Verified through live API testing`):**
  - Used in `PYSEC-*` records (`PYSEC-2023-74`, `PYSEC-2024-38`, `PYSEC-2021-100`) alongside `ECOSYSTEM` ranges to encode upstream commit hashes (`introduced`/`fixed` full SHA-1 hashes) from `ranges[].repo`. Evaluating `GIT` ranges requires the repository's commit DAG unless queried by `commit` hash on `api.osv.dev` or using enumerated tags.

---

## 6. Coverage Limitations & Why Advisory Count Is NOT a Security Score

1. **Multi-Source Record Duplication (`Verified through live API testing`):** Raw OSV record counts double-count PyPI vulnerabilities (`PyPI/django`: 324 records for 162 issues; `PyPI/requests`: 16 records for 8 issues) because both `GHSA-*` and `PYSEC-*` publish separate records for the same CVE.
2. **Historical Baggage vs. Current Risk (`Verified through live API testing`):** `PyPI/django` has 162 historical unique advisories over ~20 years, yet `django@6.0.8` and `django@6.0.10` have **0** known advisories. Penalizing a mature, long-lived framework for its lifetime historical advisory count falsely ranks mature maintained packages below brand-new unvetted packages.
3. **Scrutiny / Popularity Bias (`Inferred from evidence`):** Widely adopted packages (`django`, `axios`, `linux`) receive continuous security auditing, CNA coverage, and bug-bounty attention, generating more advisories than obscure packages with zero audits. Low/zero advisory count ≠ absence of vulnerabilities.
4. **Upstream Coverage Gaps (`Verified through official documentation` & `Inferred from evidence`):** OSV.dev only knows vulnerabilities published by its upstream feeds (GHSA, PyPA, NVD/CVEListV5, OpenSSF Malicious Packages, etc.). Zero-days, unreported bugs, or vulnerabilities in unmonitored transitive dependencies are absent.
5. **Severity Completeness & Versionless CVSS Limits (`Verified through live API testing` & `Inferred from evidence`):** `39.2%` of `PyPI/django` raw records lack severity fields; even when CVSS v3/v4 is present, base CVSS ignores runtime reachability, feature-flag usage (e.g., HTTP/2 adapter vs. HTTP/1.1 in `axios`), and deployment context.
6. **Point-in-Time Supply Chain Attacks (`Verified through live API testing`):** `MAL-2026-2307` (`axios`) compromised *only* `0.30.4` and `1.14.1` — treating all `axios` versions as compromised because of 1 `MAL-*` record would be a severe false positive.

---

## 7. Conceptual, Explainable Security Exposure Methodology (Deterministic, No AI)

`Recommended design decision` — OpenSource Radar should **never** collapse OSV data into an opaque 0–100 "universal security score" based on advisory count. Instead, it should compute two **separate, deterministic, fully explainable dimensions**:

### Dimension A: Version-Specific Active Exposure (Primary Signal when a target version `v` is known)
1. **Query & Hydrate:** Run `POST /v1/query` (single) or `POST /v1/querybatch` + `GET /v1/vulns/{id}` (watchlist/SBOM) for exact `(ecosystem, name, version)`. Exclude any record where `withdrawn` is set.
2. **Alias Cluster Deduplication:** Build an undirected graph over returned records linking each `id` to every entry in `aliases[]`. Compute connected components; each connected component = **1 unique vulnerability**.
3. **Deterministic Severity Resolution per Cluster:** Across all records in a cluster, select the highest-priority severity using a fixed deterministic hierarchy:
   - Tier 1: `CVSS_V4` base score (if present) or `CVSS_V3` base score (compute deterministically from CVSS vector string using standard FIRST.org equations — no AI/LLM).
   - Tier 2: `database_specific.severity` mapped to ordinal bands (`CRITICAL`, `HIGH`, `MODERATE`/`MEDIUM`, `LOW`).
   - Tier 3: `UNKNOWN` (explicitly surfaced as unrated, never silently treated as `LOW` or `0`).
   - Special Flag: Any `MAL-*` (OpenSSF Malicious Packages) match triggers an immediate `MALICIOUS_RELEASE` alert independent of CVSS.
4. **Exposure Tier Output (Deterministic Rules):**
   - `CRITICAL_EXPOSURE`: >= 1 active `MAL-*` match OR >= 1 active cluster with `CVSS >= 9.0` / `CRITICAL`.
   - `HIGH_EXPOSURE`: 0 `CRITICAL`, >= 1 active cluster with `CVSS 7.0–8.9` / `HIGH`.
   - `MODERATE_LOW_EXPOSURE`: Only `MEDIUM`/`LOW` (`CVSS < 7.0`) active clusters.
   - `UNSCORED_EXPOSURE`: >= 1 active cluster where all sibling records lack severity (`UNKNOWN`).
   - `NO_KNOWN_ADVISORIES`: 0 active clusters for `(ecosystem, name, version)` *(explicitly labeled: "No known advisories in OSV.dev as of `<UTC timestamp>`; does not guarantee zero vulnerabilities")*.
5. **Actionable Remediation Output:** Deterministically compute the minimum safe upgrade version from `affected[].ranges[].events[].fixed` across active clusters (e.g., `axios@1.18.0` -> `1.20.0`).

### Dimension B: Package Historical Advisory Profile (Informational Context when no version is pinned, or alongside Dimension A)
- Report **deduplicated unique cluster counts** (never raw record counts), split into:
  - **Recent (<= 24 months by `published`)** vs. **Historical (> 24 months)**
  - **Patch Availability Ratio:** `%` of unique clusters that have a `fixed` event vs. unfixed/open advisories
  - **Latest-Version Check:** Query the package's latest registry release (from Phase 1 R1/R2 npm/PyPI metadata) against OSV.dev to distinguish *"actively maintained and patched on latest release"* (`django@6.0.8`: 0 active) from *"unpatched on latest release"*.

### Explicit Methodology Limitations
- Cannot assess runtime call-graph reachability or exploitability in the user's codebase.
- Bounded by OSV.dev upstream coverage and advisory publication lag.
- Package-level historical counts remain correlated with package age and popularity; Dimension B must be presented strictly as **context**, never as a penalty ranking.

---

## 8. Licensing, Attribution & Bulk Data / Rate-Limit Policies

- **No Single Global License (`Verified through official documentation`):** OSV.dev aggregates multiple databases, so licensing is **per-source**:
  - **CC-BY 4.0:** GitHub Advisory Database (`GHSA-*`), PyPI Advisory Database (`PYSEC-*`), Go Vulnerability Database, OSS-Fuzz, Python Software Foundation Database, NVD/CVEListV5 conversions, Debian conversions, Android, Red Hat, SUSE, etc.
  - **CC0 1.0:** RustSec, GSD, Haskell, opam.
  - **Apache 2.0:** OpenSSF Malicious Packages (`MAL-*`), RConsortium, Bitnami, V8/Chromium.
  - **MIT / BSD / CC-BY-SA 4.0 / CC-BY-NC-ND 4.0:** Curl/AlmaLinux/Azure Linux (MIT), Rocky Linux (BSD), Ubuntu/Alpine (CC-BY-SA 4.0), Chainguard/Wolfi (CC-BY-NC-ND 4.0 / Commercial Scanners license).
- **Attribution Requirement (`Verified through official documentation` & `Recommended design decision`):** For OpenSource Radar (`npm` + `PyPI`), records primarily originate from GitHub Advisory Database (`CC-BY 4.0`), PyPI Advisory Database (`CC-BY 4.0`), NVD/CVEListV5 (`CC-BY 4.0`), and OpenSSF Malicious Packages (`Apache 2.0`). UI/API exports should display attribution such as *"Vulnerability data aggregated via OSV.dev (upstream sources including GitHub Advisory Database & PyPI Advisory Database, CC-BY 4.0; OpenSSF Malicious Packages, Apache 2.0)"* with advisory IDs and direct `https://osv.dev/vulnerability/<ID>` links.
- **Bulk Data & Incremental Sync (`Verified through official documentation`):** Public GCS bucket `gs://osv-vulnerabilities` (`https://storage.googleapis.com/osv-vulnerabilities/`) provides `all.zip`, per-ecosystem `{ECOSYSTEM}/all.zip` (e.g., `npm/all.zip`, `PyPI/all.zip`), and reverse-chronological `modified_id.csv` files (`<iso_modified>,<id>`) for incremental sync. Note: GCS prefix listing was verified live via HTTP `200` (`https://storage.googleapis.com/osv-vulnerabilities?prefix=%5BEMPTY%5D/&max-keys=5`), while `all.zip` download was not executed (`Not verified` for archive byte size).
- **Rate Limits & SLOs (`Verified through official documentation`):** No rate limits enforced; 32 MiB cap on HTTP/1.1 (unlimited on HTTP/2). Target SLOs: 99.9% availability (7-day rolling), freshness <= 15 min 99.5% of the time; latency P95 <= 500ms (`GET /v1/vulns/{id}`), <= 1s (`POST /v1/query`), <= 6s (`POST /v1/querybatch`).

---

## 9. Recommended Integration Strategy for OpenSource Radar

1. **`Recommended design decision` — Two-Stage Batch + Cache Architecture:**
   - Use `POST /v1/querybatch` (over HTTP/2 connection pool, up to 1,000 queries/call) for bulk dependency/watchlist checks, storing `{id, modified}` hits.
   - Cache full advisory JSON from `GET /v1/vulns/{id}` keyed by `id`; only re-fetch when `querybatch` returns a newer `modified` timestamp.
   - For single-package interactive lookups where full details are needed immediately (and package advisory count is moderate), `POST /v1/query` avoids N+1 follow-up calls.
2. **`Recommended design decision` — Deduplicate & Enrich Before Display:** Always cluster by `aliases` connected components, resolve CVSS from sibling `GHSA-*` records when `PYSEC-*` lacks severity, and preserve `fixed` events to display exact safe upgrade targets.
3. **`Recommended design decision` — Optional Phase 2 Mirror:** If query volume scales beyond interactive lookups, ingest `PyPI/all.zip` and `npm/all.zip` and poll `PyPI/modified_id.csv` + `npm/modified_id.csv` on a schedule for zero-latency local evaluation.

---

## 10. Evidence Artifacts Index

- Report: [r3_osv_report.md](r3_osv_report.md)
- Endpoint Matrix: [osv_endpoint_matrix.csv](osv_endpoint_matrix.csv)
- Temporary Test Scripts (retained outside Git in `~/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/`): `run_osv_tests.py`, `run_osv_followup.py`
- Sample API Responses (49 JSON files retained outside Git in `~/Desktop/OpenSource_Radar_Phase1_Evidence/03_osv/samples/`, each recording `endpoint`, `url`, `method`, `collection_timestamp_utc`, `http_status`, `elapsed_ms`, `response_bytes`, `sanitised_headers`, `response_schema_summary`, `known_limitations`):
  - Package-level queries: `npm_lodash_pkg.json`, `npm_axios_pkg.json`, `pypi_django_pkg.json`, `pypi_requests_pkg.json`, `pypi_fastapi_pkg.json`
  - Version-specific queries (historical vs. patched): `npm_lodash_4_17_20.json`..`4_18_1.json`, `npm_axios_0_21_1.json`..`1_20_0.json`, `pypi_django_3_2_0.json`..`6_0_10.json`, `pypi_requests_2_25_0.json`..`2_33_1.json`, `pypi_fastapi_0_100_0.json`, `pypi_fastapi_0_115_12.json`
  - Batch & Pagination: `querybatch_mixed.json`, `querybatch_pagination_page1.json`, `querybatch_pagination_page2.json`, `pagination_linux_page1.json`, `pagination_linux_page2.json`
  - Individual `GET /v1/vulns/{id}` records: `vuln_GHSA-*.json`, `vuln_PYSEC-*.json`, `vuln_CVE-*.json`, `vuln_MAL-2026-2307.json`, `vuln_withdrawn_ALEA-2021:4152.json`
  - Edge / Error cases: `edge_purl_pypi_requests.json`, `edge_case_sensitivity_pypi_lowercase.json`, `edge_400_both_version_and_purl_version.json`, `edge_404_vuln_not_found.json`
