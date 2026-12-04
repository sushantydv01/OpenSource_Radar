# Historical Data Availability & Snapshot Methodology

**Stream:** R5 — Senior Data Architect & Deployment Strategist  
**Date (UTC):** 2026-12-04  
**Evidence Basis:** Live unauthenticated API probes (`historical_api_probe_samples.json`, `00_remote_repository/github_repo_check.txt`, `01_github/samples/rate_limit_exhausted.json`) and official API documentation.

---

## 1. Evidence Classification Legend

Every factual conclusion in this report is explicitly labeled using one of:
- `Verified through live API testing`
- `Verified through official documentation`
- `Inferred from evidence`
- `Recommended design decision`
- `Not verified`

---

## 2. Historical Data Availability Across Target Sources

| Source | Endpoint / Surface | Historical Events Available | Current-State Only Metadata | Verified Limits & Constraints | Classification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **GitHub REST / GraphQL** | `api.github.com` | Commits, releases/tags, PRs/issues (with created/closed timestamps), stargazer timestamps (only with special media type pagination). | Current `stargazers_count`, `forks_count`, `open_issues_count`, `watchers_count`, `archived`, `disabled`, `pushed_at`, current license/topics. | Unauthenticated core quota is `60 req/hr` (observed `403` exhaustion in `github_repo_check.txt` and `remaining: 0` in `rate_limit_exhausted.json`); GraphQL limit is `0` unauthenticated. `GITHUB_TOKEN` in GitHub Actions gets `1,000 req/hr` per repo. | `Verified through live API testing` / `Verified through official documentation` |
| **deps.dev (v3)** | `api.deps.dev/v3/...` | Per-version publish timestamps (`publishedAt`) across historical versions (e.g., `lodash` returned `117` versions starting `2012-04-23T16:37:12Z`), plus version-level dependency snapshots (`:dependencies`). | `isDefault`, `isDeprecated`, `deprecatedReason`, current OpenSSF Scorecard attachment, current project links. | Dependency graph (`:dependencies`) reflects deps.dev's resolved graph for that version, not arbitrary historical re-resolutions across past dates. | `Verified through live API testing` / `Verified through official documentation` |
| **OSV.dev (v1)** | `api.osv.dev/v1/query`, `/v1/vulns/{id}` | Full advisory lifecycle: `published`, `modified`, `withdrawn` timestamps, affected version ranges, and aliases (CVE/GHSA). | Current advisory severity/triage state if mutated over time without retaining old advisory revisions. | Batch queries (`/v1/querybatch`) optimize polling; returns vulnerability IDs and `modified` timestamps requiring follow-up `/v1/vulns/{id}` fetch for new/changed IDs. | `Verified through live API testing` / `Verified through official documentation` |
| **npm Registry & Downloads API** | `registry.npmjs.org/{pkg}`, `api.npmjs.org/downloads/range/...` | Packument `time` dictionary records `created`, `modified`, and exact ISO-8601 publish timestamps per version (`119` entries for `lodash`). Downloads API provides daily download counts. | Current `dist-tags` (`latest`, `next`), current maintainers list, current deprecation strings on versions. | Full packument payloads can be large (`247,678` bytes for `lodash`). Downloads API (`/downloads/range`) enforces an **~18-month historical retention limit** and silently truncates longer ranges; counts include CI/mirror traffic. | `Verified through live API testing` / `Verified through official documentation` |
| **PyPI Simple JSON & pypistats.org** | `pypi.org/simple/{pkg}/`, `pypistats.org/api/...` | PEP 691/700 Simple JSON (`application/vnd.pypi.simple.v1+json`) provides per-artifact `upload-time` ISO-8601 timestamps (`744` files across `372` versions for `fastapi`, earliest `2018-12-08T08:14:13.103167Z`). `pypistats.org` provides daily downloads. | Current `yanked` boolean/reason, current `project-status`, current maintainers/classifiers (no history of when a file was yanked). | Legacy `/pypi/{pkg}/json` `releases` key is officially deprecated in favor of PEP 691/700 Simple JSON. `pypistats.org` retains only **180 days** of download history (observed earliest `2026-06-06` on `2026-12-04`); older PyPI download history exists only in Google BigQuery (`bigquery-public-data.pypi.file_downloads`). | `Verified through live API testing` / `Verified through official documentation` |

---

## 3. Strict Four-Layer Data Separation

To prevent analytical leakage (e.g., treating today's star count as if it existed 12 months ago, or conflating advisory publication dates with when our system observed exposure), OpenSource Radar **must** store and model four strictly separated data categories:

### Category 1: Source-Provided Historical Events
- **Definition:** Immutable or timestamped historical facts emitted natively by upstream systems with event timestamps independent of when our pipeline ran.
- **Examples:**
  - Package version release/upload timestamps (`npm.time[version]`, `pypi.files[].upload-time`, `depsdev.publishedAt`). (`Verified through live API testing`)
  - Security advisory `published`, `modified`, and `withdrawn` timestamps (`OSV.dev`). (`Verified through live API testing`)
  - Git commit author/committer timestamps and GitHub release `published_at` timestamps. (`Verified through official documentation`)
  - Upstream daily download time series (npm up to ~18 months, `pypistats.org` up to 180 days). (`Verified through live API testing` / `Verified through official documentation`)

### Category 2: Current-State Metadata
- **Definition:** Mutable point-in-time attributes returned by upstream APIs representing "right now" at `fetched_at_utc`, with no native change log.
- **Examples:**
  - GitHub `stargazers_count`, `forks_count`, `open_issues_count`, `archived`, `disabled`, default branch, license metadata. (`Verified through official documentation`)
  - npm `dist-tags.latest`, maintainer lists, `deprecated` messages. (`Verified through live API testing`)
  - PyPI `yanked` status and `project-status`. (`Verified through live API testing`)
  - deps.dev `isDefault`, `isDeprecated`, OpenSSF Scorecard latest checks. (`Verified through live API testing` / `Verified through official documentation`)

### Category 3: Our Own Collected Snapshots (Forward-Only from T0)
- **Definition:** Longitudinal time series created exclusively by storing Category 2 current-state observations repeatedly across scheduled pipeline runs (`snapshot_date`), starting from the first approved ingestion run (`T0`).
- **Examples:**
  - Daily/weekly snapshots of package `stars`, `forks`, `open_issues`, `latest_version`, `yanked_flag`, `direct_dependency_count`, `transitive_dependency_count`, and `active_cve_count` keyed by `(package_key, snapshot_date)`. (`Recommended design decision`)

### Category 4: Derived Historical Metrics
- **Definition:** Analytical metrics computed in Silver/Gold layers from Categories 1 and 3, tagged with `metric_version` / `scoring_model_version`.
- **Examples:**
  - From Category 1: release cadence (releases per 90 days), days since last release, historical CVE exposure duration (`fixed_release_time - advisory_published_time`), 180-day/365-day download trend. (`Inferred from evidence`)
  - From Category 3: 30-day star delta, open-issue backlog growth, dependency fan-out drift, historical OpenSource Radar Risk Score trajectory. (`Recommended design decision`)

---

## 4. Initial Baseline + Incremental Snapshot Methodology

### Phase A: Initial Baseline (`T0` Seed Run)
1. **Curated Seed Scope:** Start with a bounded, explicitly defined watchlist (e.g., 500–2,000 high-impact npm and PyPI packages + bounded depth-2 transitive dependencies) rather than attempting whole-registry mirrors, which are infeasible under 8 GB RAM and public rate limits. (`Recommended design decision`)
2. **Baseline Extraction:**
   - Fetch full version histories from `npm` packuments / `PyPI` Simple JSON (`PEP 691/700`) and `deps.dev` package summaries. (`Verified through live API testing`)
   - Fetch transitive dependency graphs for active/default versions via `deps.dev :dependencies`. (`Verified through live API testing`)
   - Batch-query `OSV.dev` (`/v1/querybatch`) in chunks (e.g., 100–500 queries/request) and hydrate unique `vuln_id` payloads via `/v1/vulns/{id}`. (`Verified through official documentation`)
   - Capture Category 1 download history back to source retention boundaries (up to 18 months for npm, 180 days for `pypistats.org`). (`Verified through official documentation`)
   - Fetch GitHub repo metadata strictly within rate budget (prioritizing ETag caching and authenticated `GITHUB_TOKEN` in CI, never unauthenticated loops on 60 req/hr). (`Inferred from evidence`)

### Phase B: Incremental Scheduled Snapshots (`T1 ... Tn`)
1. **Conditional HTTP & Delta Polling:**
   - Send `If-None-Match` using stored `etag` (verified present on PyPI Simple JSON and npm packuments in `historical_api_probe_samples.json`) to skip re-parsing unchanged `304 Not Modified` packages. (`Verified through live API testing`)
   - For `OSV.dev`, query `/v1/querybatch` and only re-fetch `/v1/vulns/{id}` when `modified` timestamp > last seen `modified` in Bronze/Silver. (`Recommended design decision`)
   - For `deps.dev`, only fetch `:dependencies` for newly observed `(ecosystem, package, version)` tuples or weekly refresh for `latest` tags. (`Recommended design decision`)
2. **Append-Only Snapshot Fact Emission:**
   - Each scheduled run emits a partitioned `snapshot_date=YYYY-MM-DD` record for every tracked entity, even if upstream returned `304 Not Modified` (recording `carried_forward_from_run_id` or `unchanged_etag=true` in lineage metadata so time-series continuity is preserved without gaps). (`Recommended design decision`)

---

## 5. Backfill vs. Non-Backfill Boundaries

| Data Domain | Backfillable Before `T0`? | Boundary & Rationale | Classification |
| :--- | :--- | :--- | :--- |
| **Package version publish timestamps** | **Yes (Full)** | `npm.time`, `PyPI` Simple JSON `upload-time`, and `deps.dev` `publishedAt` preserve historical release dates back to package creation. | `Verified through live API testing` |
| **Historical CVE/Advisory existence & affected ranges** | **Yes (Full)** | OSV retains historical advisories with `published`, `modified`, `withdrawn`, and `affected` ranges; we can reconstruct which past package versions were affected as of a past date `D` (caveat: based on *current* advisory knowledge as of `T0`, not what was known on date `D` unless filtering `published <= D`). | `Verified through live API testing` / `Inferred from evidence` |
| **Download volume time series** | **Partial (Windowed)** | Backfillable up to **~18 months** via `api.npmjs.org` and **180 days** via `pypistats.org`. Pre-window PyPI history requires BigQuery (out of scope for zero-auth/zero-cloud-billing Phase 1 baseline). | `Verified through live API testing` / `Verified through official documentation` |
| **Git commits & release tags** | **Yes (Rate-Limited)** | Backfillable if querying GitHub API with `GITHUB_TOKEN` or shallow/blobless git metadata for targeted repos, but unfeasible unauthenticated (`60 req/hr`). | `Verified through live API testing` / `Inferred from evidence` |
| **Daily GitHub stars, forks, open issues, watchers** | **No (Forward-Only)** | GitHub REST API exposes current counts only; `stargazers` timestamp pagination is prohibitively rate-expensive and omits unstars, forks history, and historical open issue counts. | `Verified through official documentation` / `Inferred from evidence` |
| **Historical transitive dependency drift (for floating semver ranges)** | **No (Forward-Only)** | `deps.dev` resolves a version's dependency graph at crawl time, not retroactively for arbitrary past timestamps when floating ranges resolved differently. | `Inferred from evidence` |
| **PyPI `yanked` / npm `deprecated` transition dates** | **No (Forward-Only)** | Registries expose current `yanked`/`deprecated` state without a change-event audit timestamp. | `Verified through live API testing` / `Inferred from evidence` |
| **Composite Radar Risk Score history** | **No (Forward-Only)** | Requires Category 3 current-state snapshots (stars, issues, maintainers, active alerts) unavailable retroactively. Never fabricate pre-`T0` risk scores. | `Recommended design decision` |
