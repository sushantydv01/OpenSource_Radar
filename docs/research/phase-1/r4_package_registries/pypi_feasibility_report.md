# PyPI JSON & Stats API Feasibility Report

**Research Stream:** R4 — Package Registries & Package Universe  
**Collection Date (UTC):** `2026-12-04T10:43:10Z` – `2026-12-04T10:45:20Z`  
**Authentication:** Unauthenticated public HTTP `GET` requests only (zero tokens/keys).  
**Sample Directory (retained outside Git):** `~/Desktop/OpenSource_Radar_Phase1_Evidence/04_package_registries/pypi/samples/`

---

## 1. Official Documentation & Endpoint Architecture

- **PyPI JSON API (`pypi.org`):** **[Verified through official documentation]** ([PyPI JSON API Docs](https://docs.pypi.org/api/json/))
  - `GET /pypi/{project}/json` returns `info` (metadata of latest version at upload time), `releases` (dict of all release versions → list of file objects with `digests` `md5`, `sha256`, `blake2b_256`, `upload_time_iso_8601`, `yanked`, `core-metadata`), `urls` (files for latest version), `vulnerabilities` (advisories for most recent release), `ownership` (`roles`, `organization`), and `last_serial`.
  - `GET /pypi/{project}/{version}/json` returns the identical schema for a specific version **minus the `releases` dictionary**.
  - **Official Deprecation Warnings in PyPI Docs:**
    - `releases` on `/pypi/{project}/json` is marked **deprecated** (PyPI recommends shifting to the PEP 691 Index API `/simple/{project}/` with `Accept: application/vnd.pypi.simple.v1+json` for file/version enumeration).
    - `downloads` (`{"last_day": -1, "last_month": -1, "last_week": -1}`) is **hardcoded `-1` and must NOT be used**.
    - `has_sig` (`false`) and `bugtrack_url` (`null`) are deprecated and may be removed.
- **PyPI Stats & Download Counts:** **[Verified through official documentation]**
  - PyPI's `/stats/` endpoint (`Accept: application/json`) only returns total repository storage size and top-100 packages by *byte size*, **not** download counts ([PyPI Stats API](https://docs.pypi.org/api/stats/)).
  - Real PyPI download statistics come from PyPI's **Linehaul** logs streamed to Google BigQuery (`bigquery-public-data.pypi.file_downloads`) or via the third-party **`pypistats.org/api/packages/{pkg}/recent`** REST wrapper.

---

## 2. Live API Testing: Project JSON vs. Version JSON vs. PEP 691 vs. `pypistats.org`

All 25 PyPI candidates (24 proposed + replacement candidate `torch`) returned **`HTTP 200`** on `/pypi/{project}/json`, `/pypi/{project}/{version}/json`, and `https://pypistats.org/api/packages/{pkg}/recent`. **[Verified through live API testing]**

### 2.1 Aggregate Size & Latency Measurements (25 Packages, Uncompressed `Accept-Encoding: identity`)

| Metric | `GET /pypi/{project}/json` | `GET /pypi/{project}/{version}/json` |
|---|---:|---:|
| **Minimum payload** | 4,107 B (`pytorch`) | 2,658 B (`pytorch`) |
| **Median payload** | 895,766 B (~875 KiB) | 25,414 B (~24.8 KiB) |
| **Maximum payload** | 6,247,289 B (5.96 MiB, `ruff`) | 147,543 B (~144 KiB, `pydantic`) |
| **Total across 25 pkgs** | 36,230,205 B (34.55 MiB) | 1,081,081 B (1.03 MiB) |
| **Aggregate reduction** | — | **97.02%** |
| **Latency (min / median / max)** | 71.5 / 359.3 / 1,214.5 ms | 42.0 / 334.2 / 1,098.1 ms |

**[Verified through live API testing]**

### 2.2 Top 5 Largest PyPI Project JSON Payloads

| Package | Releases | Project JSON Bytes | Version JSON Bytes | Reduction |
|---|---:|---:|---:|---:|
| `ruff` | 433 | 6,247,289 (5.96 MiB) | 37,173 | 99.40% |
| `sqlalchemy` | 344 | 6,063,658 (5.78 MiB) | 72,557 | 98.80% |
| `numpy` | 153 | 3,785,289 (3.61 MiB) | 63,184 | 98.33% |
| `matplotlib` | 143 | 2,499,685 (2.38 MiB) | 128,500 | 94.86% |
| `pandas` | 122 | 2,329,598 (2.22 MiB) | 66,124 | 97.16% |

**[Verified through live API testing]**

### 2.3 Wire Compression, PEP 691 Index API, & `ETag` / `304` Support

- **Gzip compression:** `ruff` project JSON drops from **6,247,289 B** uncompressed to **1,099,189 B** (1.05 MiB) on the wire (**82.4% reduction**, 461.6 ms). **[Verified through live API testing]**
- **PEP 691 JSON Index API (`/simple/ruff/` with `Accept: application/vnd.pypi.simple.v1+json`):** 4,606,769 B uncompressed / 809,378 B gzipped (143.4 ms) — slightly smaller than `/pypi/ruff/json` for file listings, but contains no `info` (`summary`, `license`, `project_urls`, `requires_dist`). **[Verified through live API testing]**
- **CDN Caching & `304 Not Modified`:** PyPI sits behind Fastly (`cache-control: max-age=900, public`, `x-pypi-last-serial`, `etag`). Re-querying `https://pypi.org/pypi/fastapi/json` with `If-None-Match: "U6dQCuf8HnWpE+TTIxdHrA"` returned **`HTTP 304 Not Modified`** with **0 body bytes**. **[Verified through live API testing]**

### 2.4 Core Metadata Field Audit (25 Packages)

- **`downloads: -1`:** **25/25** packages returned `info.downloads == {"last_day": -1, "last_month": -1, "last_week": -1}` and `downloads: -1` on every file entry. Confirmed completely unusable for popularity. **[Verified through live API testing]**
- **`pypistats.org` fallback:** **25/25** returned `HTTP 200` on `https://pypistats.org/api/packages/{pkg}/recent` with `last_day`, `last_week`, `last_month` integers (e.g., `requests`: 1,490,274,487/mo; `pydantic`: 1,235,271,682/mo; `numpy`: 1,163,905,095/mo). Note: `pypistats.org` is a third-party service over BigQuery Linehaul data and may impose stricter rate limits under bulk scraping. **[Verified through live API testing]**
- **`digests.sha256` & `upload_time_iso_8601`:** Present in **25/25** packages' `urls[]` objects. **[Verified through live API testing]**
- **`requires_dist`:** Non-null list on **23/25** packages; `null` on `numpy` (zero Python runtime deps), `ruff` (standalone Rust binary wheel), and `pytorch` (placeholder). **[Verified through live API testing]**
- **`yanked` historical releases:** Latest version `info.yanked` is `False` for **25/25**, while **15/25** packages contain at least 1 yanked historical release in `releases` (notably `polars`: 67/435 releases yanked; `transformers`: 6/258; `ruff`: 4/433; `sqlalchemy`: 3/344). **[Verified through live API testing]**
- **License metadata fragmentation (Critical Finding):** **[Verified through live API testing]**
  - **15/25** packages populate PEP 639 **`info.license_expression`** (SPDX string, e.g. `MIT`, `BSD-3-Clause`, `Apache-2.0`) while leaving `info.license == null`.
  - **4/25** (`scipy`, `polars`, `matplotlib`, `jupyterlab`) dump the **entire multi-line copyright + full license text** into `info.license`.
  - **4/25** (`tensorflow`, `requests`, `transformers`, `celery`) put short strings (some non-SPDX like `"Apache 2.0 License"`) into `info.license`.
  - **1/25** (`seaborn`) has **`info.license == null` AND `info.license_expression == null`**, exposing its license **only** via `info.classifiers` (`"License :: OSI Approved :: BSD License"`).
  - **1/25** (`pytorch`) has no license metadata at all.

---

## 3. Critical Package Anomalies Discovered in Proposed 24-Package PyPI List

1. **`pytorch` vs `torch` (Official Placeholder Trap):** **[Verified through live API testing]**
   - `GET https://pypi.org/pypi/pytorch/json` returns `pytorch@1.0.2` (2 releases: `0.1.2` and `1.0.2`, 4,107 B), whose `info.description` literally states: **`You tried to install "pytorch". The package named for PyTorch is "torch"`**. It has no `project_urls`, no `home_page`, no `license`, and no `requires_dist` — yet still receives **171,596 downloads/month** on `pypistats.org` AND triggers **`PYSEC-2026-1856`** in OSV.dev!
   - `GET https://pypi.org/pypi/torch/json` returns the real PyTorch **`2.15.0`** (52 releases, 895,766 B, `repository: pytorch/pytorch`, **55,299,020 downloads/month**).
2. **`tensorflow` `project_urls` Key Naming:** **[Verified through live API testing]**
   - `tensorflow` has only `{"Download": "https://github.com/tensorflow/tensorflow/tags", "Homepage": "https://www.tensorflow.org/"}`. There is no `Source` or `Repository` key; repository extraction must inspect all `project_urls` values and strip trailing `/tags`.
3. **Name Normalization (`SQLAlchemy`, `Django`, `Flask`):** **[Verified through live API testing]**
   - PyPI returns display casing in `info.name` (`SQLAlchemy`, `Django`, `Flask`), while URLs are case-insensitive/PEP-503 normalized (`sqlalchemy`, `django`, `flask`).

---

## 4. Recommended Ingestion Architecture for PyPI

1. **Cohort Correction:** Replace `pytorch` → `torch`. **[Recommended design decision]**
2. **Endpoint Strategy:** Use `GET /pypi/{project}/json` with `Accept-Encoding: gzip` + `If-None-Match` (`ETag`) when release history/upload timestamps are needed (max 1.1 MB gzipped across tested packages), or `GET /pypi/{project}/{version}/json` (~25 KB median) for lightweight latest-release refreshes once the latest version is known via PEP 691 `/simple/{project}/`. **[Recommended design decision]**
3. **License Extraction Cascade:** Parse in strict priority order: `info.license_expression` (PEP 639) → concise `info.license` (≤ 40 chars, normalized to SPDX) → `info.classifiers` (`License :: ...`). **[Recommended design decision]**
4. **Download Popularity:** **Never** read `info.downloads` (`-1`). Use `pypistats.org/api/packages/{pkg}/recent` with polite throttling/caching, or BigQuery `bigquery-public-data.pypi.file_downloads` for production batch refreshes. **[Recommended design decision]**
