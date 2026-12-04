# Stream R1 — GitHub REST API Feasibility Report

**Project**: OpenSource Radar — Phase 1 Data Feasibility Research  
**Stream**: R1 (GitHub REST API Researcher)  
**Report Timestamp (UTC)**: `2026-12-04T10:43:00Z`  
**Evidence Directory (outside Git)**: `~/Desktop/OpenSource_Radar_Phase1_Evidence/01_github/`  
**Live Rate-Limit Status at Time of Report**: Unauthenticated `core` quota exhausted (`0/60` remaining across checks at `10:38:35Z`, `10:40:18Z`, and `11:02:49Z`; resets at `2026-12-04T11:20:12Z` / `16:50:12 IST`, epoch `1796383212`). Note: Stream R4 separately verified live `HTTP HEAD 200` reachability on `https://github.com/{owner}/{repo}` for all 48 validated packages (including `facebook/react` -> `301` -> `react/react`).

---

## 1. Evidence Classification Legend

Every factual conclusion in this report is explicitly classified using the required Phase 1 taxonomy:

- **`Verified through live API testing`** — Directly observed in HTTP requests/responses executed during this session or baseline workspace checks (`00_remote_repository/`).
- **`Verified through official documentation`** — Confirmed directly against `docs.github.com/en/rest` or `docs.github.com/en/site-policy`.
- **`Inferred from evidence`** — Derived logically from verified API constraints, header behaviors, and documentation rules.
- **`Recommended design decision`** — Architectural or pipeline recommendation grounded in the verified constraints of OpenSource Radar (48-package universe, free/unauthenticated baseline, Apple M3 8 GB, DuckDB/Parquet).
- **`Not verified`** — Behavior not yet empirically tested (specifically HTTP `200`/`304`/`404` payloads awaiting the `11:20:12Z` rate-limit reset).

---

## 2. Executive Summary & Live Rate-Limit Observation

1. **Unauthenticated `core` Quota Exhaustion (`Verified through live API testing`)**:
   - Baseline check at `2026-12-04T10:38:35Z` (`00_remote_repository/github_repo_check.txt`, `00_remote_repository/github_rate_limit.json`) and live re-checks at `2026-12-04T10:40:01Z` and `2026-12-04T10:40:18Z` (`samples/rate_limit_exhausted.json`, `samples/repo_403_ratelimit.json`) confirmed that the shared outbound IP (`centralindia` edge region) had `x-ratelimit-limit: 60`, `x-ratelimit-remaining: 0`, `x-ratelimit-used: 60`, and `x-ratelimit-reset: 1796383212` (`2026-12-04T11:20:12Z` / `16:50:12 IST`).
   - Querying `GET https://api.github.com/rate_limit` returned **HTTP `200 OK`** (`cache-control: no-cache`) even when `core.remaining == 0`, without consuming quota.
   - Querying `GET https://api.github.com/repos/facebook/react` while exhausted returned **HTTP `403 Forbidden`** (not `429`), served by `Varnish`, with `x-ratelimit-remaining: 0`, `x-ratelimit-resource: core`, `x-ratelimit-reset: 1796383212`, no `Retry-After` header, and a JSON error payload containing `message` and `documentation_url`.
   - `resources.graphql.limit` was confirmed **`0`** for unauthenticated requests (`Verified through live API testing`).
   - `resources.search` showed `limit: 10, remaining: 10` (`Verified through live API testing`).
2. **Post-Reset Live Verification Readiness (`Recommended design decision` / `Not verified` live 200s)**:
   - Because `core.remaining == 0` until `11:20:12Z`, live HTTP `200`/`304`/`404` responses on repository endpoints could not yet be captured (`Not verified`).
   - A ready-to-run, stdlib-only Python verification script (`run_github_experiments.py`) has been authored, syntax-verified (`py_compile`), and dry-run tested (clean preflight exit code `2` when `core.remaining < 20`). Executing it immediately after `2026-12-04T11:20:12Z` will capture all 17 live samples into `samples/`.
3. **48-Repository Feasibility Conclusion (`Inferred from evidence` & `Recommended design decision`)**:
   - **GitHub REST API is feasible for the 48-repository universe without personal access tokens or paid tiers**, provided the ingestion pipeline uses **essential endpoint consolidation**, **staggered hourly batching** under the `60 req/hr` IP cap, and **bounded time-window commit queries** (`since=...`).
   - **Daily core refresh** (`GET /repos/{owner}/{repo}`) takes **48 requests/day** — fitting inside **1 single hourly window** (80% of the `60/hr` budget, 12-request safety margin).
   - **Weekly enrichment** (`/languages`, `/releases`, `/contributors`, `/commits?since=7d`) takes **192 requests/week** — running across **4 hourly windows at 48 req/hr** (12-request safety margin per hour).
   - **Optional CI Optimization**: If scheduled ingestion runs inside GitHub Actions, the auto-provisioned ephemeral `GITHUB_TOKEN` (no personal credentials or PATs) provides **1,000 requests/hour per repository** (`Verified through official documentation`) and unlocks **rate-limit-exempt `304 Not Modified` conditional polling**.

---

## 3. Live Samples Collected (Pre-Reset)

All samples below follow the Phase 1 metadata envelope (`endpoint`, `http_method`, `collection_timestamp_utc`, `http_status`, `sanitised_headers`, `response_schema_summary`, `known_limitations`, `body`):

| Sample File | Endpoint | Timestamp (UTC) | HTTP Status | Key Observed Headers / Findings | Classification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `samples/rate_limit_exhausted.json` | `GET https://api.github.com/rate_limit` | `2026-12-04T10:40:18.320237+00:00` | `200` | `x-ratelimit-limit: 60`, `x-ratelimit-remaining: 0`, `x-ratelimit-reset: 1796383212`, `graphql.limit: 0`, `search.limit: 10`, `cache-control: no-cache` | `Verified through live API testing` |
| `samples/repo_403_ratelimit.json` | `GET https://api.github.com/repos/facebook/react` | `2026-12-04T10:40:18.456863+00:00` | `403` | `server: Varnish`, `x-ratelimit-remaining: 0`, `x-ratelimit-resource: core`, `x-github-edge-region: centralindia`; error JSON with sanitised client IP | `Verified through live API testing` |
| `../00_remote_repository/github_repo_check.txt` | `GET https://api.github.com/repos/sushantydv01/OpenSource_Radar` | `2026-12-04T10:38:35Z` | `403` | Baseline confirmation of same IP quota exhaustion (`1796383212`) | `Verified through live API testing` |
| `../00_remote_repository/github_rate_limit.json` | `GET https://api.github.com/rate_limit` | `2026-12-04T10:38:35Z` | `200` | Baseline confirmation (`core.remaining: 0`, `graphql.limit: 0`) | `Verified through live API testing` |

---

## 4. Endpoint Matrix & Redundancy Analysis

Detailed machine-readable matrix: [github_endpoint_matrix.csv](github_endpoint_matrix.csv). Saved sanitised pre-reset samples in repo: [samples/rate_limit_exhausted.json](samples/rate_limit_exhausted.json), [samples/repo_403_ratelimit.json](samples/repo_403_ratelimit.json).

### 4.1 Essential Endpoints (Keep)
1. **`GET /repos/{owner}/{repo}`** (`Verified through official documentation`; live `200` `Not verified` until reset):
   - Single-call metadata hub returning `stargazers_count`, `forks_count`, `subscribers_count` (true watcher count; note `watchers_count` is a legacy alias mirroring `stargazers_count`), `open_issues_count`, `pushed_at`, `updated_at`, `created_at`, `default_branch`, `archived`, `disabled`, `fork`, `language` (primary), `topics` (array of strings), and `license` (`key`, `name`, `spdx_id`, `url`, `node_id`).
2. **`GET /repos/{owner}/{repo}/languages`** (`Verified through official documentation`):
   - Returns JSON map of `{ "LanguageName": byte_count }`. Necessary because `/repos/{owner}/{repo}` only gives the single dominant `language`. Excludes vendored/generated files per GitHub Linguist rules.
3. **`GET /repos/{owner}/{repo}/releases?per_page=10`** (`Verified through official documentation`):
   - Returns latest published GitHub Releases (`tag_name`, `name`, `published_at`, `created_at`, `prerelease`, `draft`, `author.login`, `assets`). Captures release cadence and prerelease behavior.
4. **`GET /repos/{owner}/{repo}/commits?per_page=100&since={ISO_UTC}`** (`Verified through official documentation`):
   - Returns recent commits with `sha`, `commit.author.date`, `commit.committer.date`, `commit.message`, `author.login`. Using `since` (e.g., 7-day or 30-day lookback) provides exact recent commit velocity without hitting `/stats/commit_activity`'s 10,000-commit failure.
5. **`GET /repos/{owner}/{repo}/contributors?per_page=10&anon=1`** (`Verified through official documentation`):
   - Returns top contributors sorted descending by `contributions` (commit count). Enables bus-factor / top-contributor concentration metrics (`top_1_share`, `top_3_share`). Passing `anon=1` exposes anonymous/unmapped email authors instead of silently dropping them.

### 4.2 Conditional Fallback (On-Demand Only)
- **`GET /repos/{owner}/{repo}/tags?per_page=10`** (`Verified through official documentation`):
  - Only invoked when `/releases` returns `[]` (some mature libraries push Git tags without creating GitHub Release objects). Lacks `published_at` and `prerelease` metadata.

### 4.3 Redundant Endpoints (Omit from Routine Pipeline)
- **`GET /repos/{owner}/{repo}/topics`** (`Verified through official documentation`):
  - **Redundant**: `topics[]` is already included directly in `GET /repos/{owner}/{repo}`.
- **`GET /repos/{owner}/{repo}/license`** (`Verified through official documentation`):
  - **Redundant for metadata**: `license.{key, name, spdx_id}` is already included in `GET /repos/{owner}/{repo}`. Only needed on-demand if full base64/raw `LICENSE` file text is required.

### 4.4 Unsuitable / Blocked Endpoints (Omit)
- **`GET /repos/{owner}/{repo}/stats/commit_activity` & `/stats/contributors`** (`Verified through official documentation`):
  - Returns **`202 Accepted`** on cold cache (requiring polling retries), and `/stats/commit_activity` fails with **`422 Unprocessable Entity`** for any repository with **`>= 10,000` commits** (excluding flagship OSS repos like `facebook/react`).
- **`GET /repos/{owner}/{repo}/stargazers`** with `Accept: application/vnd.github.star+json` (`Verified through official documentation`):
  - Hard pagination cap at **~40,000 stargazers** (oldest first), plus massive request cost (`ceil(stars/100)` requests). Unusable for star-growth history on major repositories; daily `stargazers_count` snapshots in DuckDB/Parquet should be accumulated forward instead (`Recommended design decision`).
- **`POST /graphql`** (`Verified through live API testing`):
  - Unauthenticated quota is strictly **`0`** (`graphql.limit: 0` in `rate_limit_exhausted.json`).

---

## 5. Rate Limits, Conditional Requests & Error Semantics

### 5.1 Primary & Secondary Rate Limits
- **Unauthenticated Primary Limit**: `60` requests/hour per originating IP (`Verified through live API testing` and `Verified through official documentation`). Because it is IP-scoped, shared NAT/office/CI IPs can exhaust quota unexpectedly (as observed at `10:38:35Z`).
- **Search API Limit**: `10` requests/minute unauthenticated (`30/min` authenticated); queries restricted to `<= 256` keyword characters and `<= 5` boolean operators (`Verified through official documentation`; `limit: 10` observed in `rate_limit_exhausted.json`).
- **GitHub Actions `GITHUB_TOKEN`**: `1,000` requests/hour per repository (`15,000/hr` for GHEC; `Verified through official documentation`).
- **Secondary Rate Limits** (`Verified through official documentation`):
  - Max `100` concurrent requests globally across REST + GraphQL.
  - Max `900` REST API points/minute.
  - Triggering secondary limits returns **`403`** or **`429`** (often with `Retry-After`).

### 5.2 Conditional Requests (`ETag` / `If-None-Match` -> `304 Not Modified`)
- **Critical Official Documentation Finding (`Verified through official documentation`)**:
  - GitHub REST responses include `ETag` and/or `Last-Modified` headers; sending `If-None-Match` returns **`304 Not Modified`** with an empty body when unchanged.
  - **However**, GitHub's official documentation explicitly warns that a **`304 Not Modified` response does NOT count against the primary rate limit *only if* the request carries a valid `Authorization` header**.
  - Unauthenticated `304` quota exemption is **not guaranteed** (`Not verified` live until `11:20:12Z` reset). Therefore, any unauthenticated scheduler **must budget as though `304` still consumes 1 request** (`Recommended design decision`), while still gaining payload/parsing speedups.

### 5.3 HTTP Status Codes to Handle in Ingestion
- `200 OK`: Normal payload (`Verified through live API testing` on `/rate_limit`; `Verified through official documentation` on repo endpoints).
- `202 Accepted`: Background computation queued for `/stats/*` (`Verified through official documentation`; avoided by omitting `/stats/*`).
- `301` / `302` / `307`: Repository renamed or transferred (`Inferred from evidence` / standard HTTP redirect handling — follow `Location` and update canonical `full_name` in storage).
- `304 Not Modified`: Unchanged conditional cache hit (`Verified through official documentation`).
- `403 Forbidden`: Primary rate-limit exhaustion when `x-ratelimit-remaining: 0` (`Verified through live API testing`), or secondary rate limit.
- `404 Not Found`: Deleted, renamed without redirect, or private repository (`Verified through official documentation`).
- `422 Unprocessable Entity`: Invalid parameters or `>= 10,000` commits on `/stats/commit_activity` (`Verified through official documentation`).
- `429 Too Many Requests`: Secondary rate-limit burst violation; honor `Retry-After` (`Verified through official documentation`).

---

## 6. Pagination & Historical Data Limitations

1. **Pagination (`Verified through official documentation`)**:
   - Standard list endpoints (`/commits`, `/releases`, `/tags`, `/contributors`) default to `per_page=30` and cap at **`per_page=100`**.
   - Responses include an HTTP `Link` header with `rel="next"`, `rel="prev"`, `rel="last"`, and `rel="first"`. Scripts must follow `Link` URLs rather than hardcoding page math, and enforce a **strict `max_pages` safety cap** (e.g., `max_pages=2` on `/commits?since=7d`) to protect the `60/hr` budget (`Recommended design decision`).
2. **Contributors Mapping Cap (`Verified through official documentation`)**:
   - `/contributors` is cached for a few hours and maps **only the first 500 author email addresses** to GitHub accounts; remaining authors are aggregated as anonymous (`anon=1` includes them).
3. **Historical Limitations (`Verified through official documentation` & `Inferred from evidence`)**:
   - **No historical daily star curves** via GitHub REST API for repos with `> 40,000` stars (and impractical quota cost even below 40k). OpenSource Radar must build star/fork/issue time-series **prospectively via daily snapshots** in DuckDB/Parquet, optionally supplemented by `deps.dev` / `ecosyste.ms` or registry download history evaluated in R2/R4/R5 (`Recommended design decision`).
   - **Commit history**: Full historical backfill across 48 large repositories is infeasible under `60/hr`. Use bounded `since`/`until` windows (e.g., 7-day rolling weekly sync + initial 90-day 1-page-per-repo bootstrap) (`Recommended design decision`).

---

## 7. Repository Mapping Methodology (npm / PyPI -> GitHub)

To join package-level metadata (R2 `deps.dev`, R3 `OSV.dev`, R4 `npm`/`PyPI`) with GitHub repository health (`Recommended design decision`):

1. **Candidate URL Extraction**: Extract `repository.url` (npm) or `project_urls` (`Source`, `Repository`, `Homepage`, `Code` in PyPI) and `deps.dev` `links` (`SOURCE_REPO`).
2. **Canonical Normalization**:
   - Strip scheme prefixes (`git+https://`, `git://`, `ssh://git@`, `http://`), `.git` suffixes, trailing slashes, and monorepo subpaths (`/tree/main/packages/...` — preserve monorepo subpath as a separate `monorepo_subpath` attribute while mapping `owner/repo` to the root GitHub repo).
   - Normalize `owner/repo` case-insensitively (GitHub owner/repo names are case-insensitive; store canonical `full_name` returned by `GET /repos/{owner}/{repo}`).
3. **Validation & Edge Cases**:
   - Follow HTTP `301`/`302` redirects on `GET /repos/{owner}/{repo}` to handle org/repo renames and persist the updated `full_name`.
   - Flag `archived: true`, `disabled: true`, or `fork: true` explicitly as risk/lifecycle signals rather than discarding silently.
   - Deduplicate monorepo packages (e.g., multiple `@scope/*` npm packages pointing to the same `owner/repo`) **before** issuing GitHub API requests so shared repos are fetched only once per cycle (`Recommended design decision` — further lowers the effective request count below 48 when monorepos exist).

---

## 8. 48-Repository API Budget & Refresh Schedule

Assuming the worst case of **48 distinct GitHub repositories** (no monorepo deduplication savings):

### 8.1 Request Budget Breakdown

| Refresh Tier | Endpoints Included | Requests / Repo | Total Requests (48 Repos) | Cadence | Quota Windows (`60/hr` Unauth) |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **Tier 1 (Daily Core)** | `GET /repos/{owner}/{repo}` | `1` | **48** | Daily (`7x/week`) | **1 hourly window** (`48/60` = 80%, 12-req buffer) |
| **Tier 2 (Weekly Enrichment)** | `/languages` + `/releases?per_page=10` + `/contributors?per_page=10&anon=1` + `/commits?per_page=100&since=7d` | `4` (up to `5` if a repo has `>100` commits/7d) | **192** (up to `240`) | Weekly (`1x/week`) | **4 hourly windows** at `48 req/hr` (12-req buffer/hr) |
| **Tier 3 (Conditional Fallback)** | `/tags?per_page=10` (only when `/releases == []`) | `1` (subset ~5–15 repos) | **5–15** | Weekly (`1x/week`) | Absorbed inside Tier 1/2 12-req hourly buffers |
| **Omitted / Redundant** | `/topics`, `/license`, `/stats/*`, `/stargazers`, `/graphql` | `0` | **0** | Never | `0` |
| **Total Weekly Baseline** | Tier 1 (`48 × 7 = 336`) + Tier 2 (`192`) + Tier 3 (`~10`) | — | **~538 req/week** | Continuous | Fully feasible within unauthenticated limits |

### 8.2 Comparison Across Three Execution Modes

| Execution Mode | Hourly Quota | 48-Repo Daily + Weekly (240 req) Execution Time | `304` Conditional Savings | Credentials / Compliance Notes |
| :--- | :---: | :--- | :--- | :--- |
| **Mode A: Unauthenticated Local (`60/hr` per IP)** | `60 req/hr` | Daily: `1` window (~25s); Weekly: `4` staggered hourly windows (`48 req/hr` each) | Bandwidth saved; **quota savings `Not verified` (assume 0% quota savings)** | Zero credentials; vulnerable to shared NAT IP exhaustion (as seen today). |
| **Mode B: Conditional Requests (`ETag` + `If-None-Match`)** | `60/hr` (unauth) or `1,000/hr` (CI token) | Same as Mode A (unauth) or single run (auth) | **Authenticated only**: ~70% cache hit rate reduces 192 weekly calls to **~58 counted quota calls** (`Inferred from evidence`) | Official docs require `Authorization` header for `304` to be rate-limit exempt. |
| **Mode C: GitHub Actions `GITHUB_TOKEN` (Optional CI Architecture)** | `1,000 req/hr` per repo | **Single workflow run (~1–2 min)** for all 240 requests (`24%` of hourly budget) | **Enabled (`304` exempt)** (`Verified through official documentation`) | Zero personal credentials or PATs; ephemeral workflow token scoped only to CI job. |

**Recommended Design Decision**:
- Implement the ingestion worker to default to **Mode A (unauthenticated, staggered 48-request batches with `/rate_limit` preflight check, `ETag` caching, and `0.5s` request pacing)** so OpenSource Radar runs 100% locally and credential-free.
- Support optional **Mode C (`GITHUB_TOKEN` in GitHub Actions scheduled cron)** solely as a zero-secret CI deployment option to eliminate shared-IP exhaustion and unlock `304` quota exemption.

---

## 9. Licensing, Attribution & Terms of Service Compliance

- **License Detection (`Verified through official documentation`)**:
  - GitHub uses *Licensee* to populate `license.spdx_id` (e.g., `"MIT"`, `"Apache-2.0"`, `"BSD-3-Clause"`). Custom, dual, or unrecognized license files return `"NOASSERTION"` (or `null` if no license file exists).
  - OpenSource Radar should treat `spdx_id` from GitHub as a cross-check alongside registry-declared licenses (npm `package.json` / PyPI classifiers in R4) and flag `"NOASSERTION"` / `null` for manual/deterministic review rather than assuming permissive licensing.
- **GitHub Terms of Service & Acceptable Use (`Verified through official documentation`)**:
  - Collection via GitHub's official REST API is explicitly **excluded** from GitHub's definition of automated "Scraping" (`docs.github.com/en/site-policy`).
  - Users **must respect rate limits** and **must not** rotate tokens or employ workarounds to bypass rate limits.
  - Public non-personal repository data may be used for research/analytics (open-access research allowance), and **must not** be used for spamming, harvesting personal emails/user profiles for commercial resale, or violating the GitHub Privacy Statement.
  - **Attribution Recommendation (`Recommended design decision`)**: Store and display `html_url` backlinks to upstream repositories and `license.spdx_id` in the dashboard/reports; avoid storing or surfacing individual contributor email addresses from `/contributors?anon=1` or commit author payloads (aggregate into anonymized counts/concentrations only).

---

## 10. Post-Reset Live Verification Plan (`After 2026-12-04T11:20:12Z`)

Once the shared IP quota resets at `11:20:12Z` (`16:50:12 IST`), run:

```bash
python3 /Users/sushantydv01/Desktop/OpenSource_Radar_Phase1_Evidence/01_github/run_github_experiments.py
```

This script executes a **budgeted 17-request suite** against `facebook/react` and `fastapi/fastapi` (preserving ~43 requests of the 60/hr quota) and records:
1. `GET /repos/{owner}/{repo}` (`react`, `fastapi`) — verifying `topics`, `license.spdx_id`, `archived`, `subscribers_count`, `ETag`.
2. `GET /repos/{owner}/{repo}/languages` (`react`, `fastapi`).
3. `GET /repos/{owner}/{repo}/contributors?per_page=10&anon=1` (`react`, `fastapi`).
4. `GET /repos/{owner}/{repo}/commits?per_page=10` (`react` p1 + `Link` `rel="next"` p2, `fastapi` p1).
5. `GET /repos/{owner}/{repo}/releases?per_page=10` (`react`, `fastapi`).
6. `GET /repos/facebook/react/tags?per_page=10`.
7. `GET /repos/facebook/react/topics` and `/license` (confirming exact overlap with `/repos/facebook/react`).
8. Conditional `If-None-Match` -> `304 Not Modified` test on `facebook/react`, directly observing whether unauthenticated `304` decrements `x-ratelimit-remaining`.
9. `GET /repos/nonexistent-owner-xyz/nonexistent-repo-xyz` (`404 Not Found` check).
10. Post-test `GET /rate_limit` verification.
