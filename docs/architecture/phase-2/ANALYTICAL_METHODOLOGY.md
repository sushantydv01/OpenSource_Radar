# OpenSource Radar — Analytical & Risk Methodology Specification

**Phase:** Phase 2 — Architecture Design & Technical Contracts  
**Stream:** A4 — Analytical & Risk Methodology Architect  
**Metric Model Version:** `scoring_model_version = "1.0.0"`  
**Date (UTC):** `2026-12-04`  
**Scope:** 48 Validated Packages (`24 npm` + `24 PyPI`) — Strictly Deterministic, Zero AI / Zero LLM, Zero Paid APIs

---

## 1. Governing Principles & Phase 1 Evidence Guardrails

This specification defines the mathematical, logical, and operational contracts for all **five analytical engines** of OpenSource Radar. Every formula is **100% deterministic, auditable, and explainable**—using zero AI/LLM inference, zero proprietary scoring black boxes, and zero paid APIs or mandatory personal access tokens (PATs).

### 1.1 Binding Phase 1 Facts & Operational Constraints

All engine inputs, missing-data rules, and caveats strictly enforce verified Phase 1 findings:

1. **Validated 48-Package Universe (`24 npm` + `24 PyPI`):**
   - Defined in `validated_package_universe.csv` and `repository_mapping.csv`.
   - Excludes the 3 verified misleading/placeholder packages (`npm:angular` EOL AngularJS 1.8.3, `npm:nestjs` abandoned 0.0.1 placeholder, `pypi:pytorch` official placeholder 1.0.2) and includes their verified replacements (`npm:@angular/core`, `npm:@nestjs/core`, `pypi:torch`).
2. **Strict Four-Layer Historical Data Separation (R5 `historical_data_methodology.md`):**
   - **Category 1 (Source-Provided Historical Events):** Immutable upstream event histories (`npm.time`, PyPI PEP 691 `upload-time`, OSV `published`/`modified`/`withdrawn`, Git commits/releases, windowed downloads).
   - **Category 2 (Current-State Metadata):** Point-in-time mutable upstream attributes (`stargazers_count`, `forks_count`, `open_issues_count`, `archived`, `deprecated`, `yanked`, `isDefault`, Scorecard).
   - **Category 3 (Forward-Only Collected Snapshots from `T0`):** Longitudinal series built exclusively from scheduled runs (`snapshot_date >= T0`). **Never backfill Category 3 metrics prior to `T0`.**
   - **Category 4 (Derived Historical Metrics):** Analytical outputs of Engines 1–5 tagged with `scoring_model_version = "1.0.0"`.
3. **GitHub REST API Constraints (R1 `r1_github_report.md`):**
   - **Unverified Live `200`/`304` Payload Caveat:** Live HTTP `200`/`304` repo responses were **NOT verified** during Phase 1 because unauthenticated core quota was exhausted (`0/60`, resetting `2026-12-04T11:20:12Z`). All scheduled GitHub collection in production/CI must run in GitHub Actions using ephemeral `GITHUB_TOKEN` (`1,000 req/hr` per repo, `304 Not Modified` rate-limit exempt, zero personal PATs).
   - **Rejected Endpoints:** `/graphql` (`limit: 0` unauthenticated), `/stats/commit_activity` & `/stats/contributors` (`202` polling + `422` failure on `>= 10,000` commits), and `/stargazers` (`~40,000` pagination cap).
   - **Contributor Mapping & Monorepo Caveats:** `/contributors?per_page=10&anon=1` maps only the first **500** author email addresses to GitHub accounts (remaining authors aggregate as anonymous). Additionally, **10 of 24 npm packages** (`react`, `@angular/core`, `svelte`, `nuxt`, `@nestjs/core`, `vite`, `prisma`, `jest`, `vitest`, `tailwindcss`) reside in monorepos, so GitHub repo metrics reflect the **monorepo root**, not solely `packages/{pkg}`.
4. **Package Registry & Downloads Constraints (R4):**
   - PyPI `/pypi/{pkg}/json` `info.downloads = -1` is **REJECTED**. PyPI downloads come from `pypistats.org/api/packages/{pkg}/recent` (**180-day** history window).
   - npm downloads come from `api.npmjs.org/downloads/{point,range}` (**~18-month** window, **1–3 day** S3 map-reduce lag; bulk comma-separated endpoint fails with HTTP `400` on scoped packages like `@angular/core` and `@nestjs/core`).
   - npm packument `prisma` tags `8.0.0-rc.40` as `dist-tags.latest` (`prev: 7.10.1`); PyPI `15/24` packages have historical `yanked` releases (`polars`: `67/435`). Stable cadence metrics must exclude pre-releases and `yanked` releases.
5. **deps.dev Dependency Constraints (R2 `r2_deps_dev_report.md`):**
   - `:dependencies` exhibited a **~3+ week (`~24`-day) freshness lag** during Phase 1 (every tested release published after `2026-11-10` returned `HTTP 404 dependencies not found` on `2026-12-04`, while `:requirements` returned `HTTP 200`).
   - **Hard Rule:** Never treat `:dependencies` `HTTP 404` as `0` dependencies, and **never silently substitute `:requirements` for resolved graphs**.
   - `:dependencies` resolves npm `dependencies` + `optionalDependencies` (excluding `devDependencies` and `peerDependencies`) and PyPI unconditional non-extra dependencies on generic 64-bit Linux (excluding `extra == "..."` gated deps). Bundled npm dependencies carry `bundled: true` and `>`-encoded containment names.
6. **OSV.dev Security Constraints (R3 `r3_osv_report.md`):**
   - Ecosystem names are strictly case-sensitive: `"npm"` and `"PyPI"`.
   - Package-level queries return duplicated `GHSA-*` + `PYSEC-*` records (`2.00x` inflation on `PyPI/django` `324 -> 162` and `PyPI/requests` `16 -> 8`). **Alias connected-component clustering is mandatory.**
   - `39.2%` of `PyPI/django` and `31.3%` of `PyPI/requests` raw records lack all severity fields; `MAL-2026-2307` (`npm/axios`) also lacks CVSS. **Missing severity must remain `UNKNOWN`, never `0` risk.**
7. **Hardware & Deployment Guardrails (R5 `recommended_architecture_constraints.md`):**
   - Local Apple M3 (8 GB RAM): DuckDB pinned to `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`; Python `3.12`/`3.13` pinned via `uv`; no Spark, Kafka, or Kubernetes.
   - Public read-only demo must function when the developer's MacBook is switched off (static-first Gold Parquet / compact JSON UI marts / pre-built `.xlsx` via GitHub Actions -> Cloudflare Pages / GitHub Releases).

---

## 2. Canonical Table & Polarity Contract

All five engines read from and write to the canonical Silver and Gold tables below:

| Layer / Role | Canonical Table Names | Primary Analytical Consumers |
|---|---|---|
| **Core Dimensions** | `dim_ecosystem`, `dim_package`, `dim_technology_category`, `dim_benchmark_group`, `dim_repository`, `dim_vulnerability`, `dim_data_source`, `dim_ingestion_run` | All 5 Engines |
| **Decision Dimensions** | `dim_selection_criteria`, `dim_selection_scenario` | Engine 5 |
| **Silver Event & Graph Facts** | `fact_package_release`, `fact_dependency_declaration`, `fact_resolved_dependency_edge`, `fact_dependency_graph_snapshot`, `bridge_package_advisory`, `fact_data_quality_result` | Engines 1, 2, 3, 4 |
| **Snapshot & Daily Facts** | `fact_repository_snapshot`, `fact_package_snapshot`, `fact_adoption_metrics_daily` | Engines 1, 2, 3 |
| **Gold Engine Output Marts** | `fact_ecosystem_health_snapshot` (Engine 2), `fact_dependency_risk_snapshot` (Engine 3), `fact_benchmark_ranking_snapshot` (Engine 4), `fact_selection_evaluation` (Engine 5) | Engines 4, 5, UI/Excel Exports |

*(Note: Engine 1 daily download metrics persist in `fact_adoption_metrics_daily` and rolling adoption signals materialize in `fact_package_snapshot` / `fact_benchmark_ranking_snapshot`.)*

### 2.1 Score Polarity Convention (Zero-Ambiguity Rule)

| Engine | Primary Composite Output | Scale | Polarity |
|---|---|---|---|
| **Engine 1** | `adoption_signal_score` | `[0, 100]` | **Higher = Stronger Adoption** |
| **Engine 2** | `ecosystem_health_score` | `[0, 100]` | **Higher = Healthier / Better Maintained** |
| **Engine 3** | `dependency_risk_score` | `[0, 100]` | **Higher = Higher Risk** (Safety transform: `dependency_safety_score = 100 - dependency_risk_score`) |
| **Engine 4** | `benchmark_composite_score` | `[0, 100]` | **Higher = Stronger Peer-Normalized Profile** |
| **Engine 5** | `mcda_utility_score` | `[0, 100]` | **Higher = Preferred Selection Candidate** |

---

## 3. Engine 1 — Technology Adoption Intelligence

### 3.1 Business Question
> *"Within a single package ecosystem (`npm` or `PyPI`), which libraries exhibit strong, sustained runtime download adoption and developer community attention today and over recent windows—without misleading cross-ecosystem download comparisons or mistaking GitHub stars for enterprise deployment?"*

### 3.2 Inputs (Canonical Tables & Data Categories)

| Source Table | Columns Used | Category | Upstream Source & Constraints |
|---|---|---|---|
| `dim_ecosystem` | `ecosystem_id`, `ecosystem_code` (`npm` / `pypi`) | Static | Registry taxonomy |
| `dim_package` | `package_key`, `ecosystem_id`, `package_name`, `repo_key` | Static/SCD | Validated 48-package cohort |
| `dim_repository` | `repo_key`, `owner_repo`, `monorepo_directory`, `is_monorepo_shared` | Static/SCD | `10/24` npm packages share monorepo roots |
| `fact_adoption_metrics_daily` | `package_key`, `metric_date`, `downloads_1d`, `source_lag_days` | **Category 1** | `api.npmjs.org` (`18-mo`, `1–3d` lag) or `pypistats.org` (`180-day`). PyPI `info.downloads = -1` rejected. |
| `fact_package_snapshot` | `package_key`, `snapshot_date`, `latest_version`, `latest_stable_version` | **Category 3** | Registry daily snapshot from `T0` |
| `fact_repository_snapshot` | `repo_key`, `snapshot_date`, `stargazers_count`, `forks_count`, `subscribers_count` | **Category 3** | GitHub REST `/repos/{owner}/{repo}` (`GITHUB_TOKEN` in CI; live `200`/`304` unverified in Phase 1) |
| `fact_package_release` | `package_key`, `version`, `published_at_utc`, `is_prerelease`, `is_yanked` | **Category 1** | Registry release history |

### 3.3 Exact Metric Definitions & Deterministic Formulas

Let $p$ be a package in ecosystem $E \in \{\text{npm}, \text{pypi}\}$, evaluated on snapshot date $t$, and let $t_{\text{avail}}(p, t) = \max \{ d \le t : \text{downloads\_1d}(p, d) \text{ is non-null} \}$ account for `api.npmjs.org` `1–3` day reporting lag.

1. **Trailing 7-Day Downloads (`downloads_7d`):**
   $$\text{downloads\_7d}(p, t) = \sum_{d = t_{\text{avail}} - 6}^{t_{\text{avail}}} \text{downloads\_1d}(p, d)$$
   *(Requires $7$ valid daily rows in $[t_{\text{avail}}-6, t_{\text{avail}}]$; otherwise `NULL`.)*

2. **Trailing 30-Day Downloads (`downloads_30d`):**
   $$\text{downloads\_30d}(p, t) = \sum_{d = t_{\text{avail}} - 29}^{t_{\text{avail}}} \text{downloads\_1d}(p, d)$$
   *(Requires $30$ valid daily rows in $[t_{\text{avail}}-29, t_{\text{avail}}]$; valid immediately at $T_0$ via Category 1 backfill.)*

3. **30-Day Rolling Download Growth (`download_growth_30d_pct`):**
   Let $\text{downloads\_30d\_prev}(p, t) = \sum_{d = t_{\text{avail}} - 59}^{t_{\text{avail}} - 30} \text{downloads\_1d}(p, d)$.
   $$\text{download\_growth\_30d\_pct}(p, t) = \begin{cases} \frac{\text{downloads\_30d}(p, t) - \text{downloads\_30d\_prev}(p, t)}{\text{downloads\_30d\_prev}(p, t)} \times 100 & \text{if } \text{downloads\_30d\_prev}(p, t) > 0 \\ \text{NULL} & \text{otherwise} \end{cases}$$

4. **7d-vs-30d Daily Pace Ratio (`download_pace_ratio`):**
   $$\text{download\_pace\_ratio}(p, t) = \begin{cases} \frac{\text{downloads\_7d}(p, t) / 7}{\text{downloads\_30d}(p, t) / 30} & \text{if } \text{downloads\_30d}(p, t) > 0 \\ \text{NULL} & \text{otherwise} \end{cases}$$
   Values $> 1.05$ indicate short-term acceleration; $< 0.95$ indicate deceleration.

5. **Ecosystem-Normalized Percentile Rank (`adoption_eco_pctl`):**
   Computed **strictly within ecosystem $E$** ($N_E \le 24$), **never pooled across `npm` and `PyPI`**. For all active cohort packages in $E$ with non-null `downloads_30d`:
   $$\text{pctl}_E(x_p) = \begin{cases} 100.0 & \text{if } N_E = 1 \\ \frac{c_{<}(x_p) + 0.5 \cdot (c_{=}(x_p) - 1)}{N_E - 1} \times 100 & \text{if } N_E > 1 \end{cases}$$
   where $c_{<}(x_p) = |\{q \in E : x_q < x_p\}|$ and $c_{=}(x_p) = |\{q \in E : x_q = x_p\}|$.
   Apply the identical mid-rank operator within ecosystem $E$ to obtain `stars_eco_pctl` and `forks_eco_pctl` from `fact_repository_snapshot`.

6. **Category 3 Snapshot Attention Deltas (`stars_delta_7d`, `stars_growth_7d_pct`, `stars_delta_30d`, `stars_growth_30d_pct`):**
   Let $K(r, t)$ be the count of distinct `snapshot_date` observations $\le t$ in `fact_repository_snapshot` for repository $r$.
   - **7-Day Delta:** Suppressed (`NULL`, status `INSUFFICIENT_HISTORY`) if $K(r, t) < 7$ or no snapshot exists in $[t-8, t-6]$. Once met (selecting closest snapshot $t_{-7}$ in $[t-8, t-6]$):
     $$\text{stars\_delta\_7d}(r, t) = \text{stars}(r, t) - \text{stars}(r, t_{-7}), \quad \text{stars\_growth\_7d\_pct} = \frac{\text{stars\_delta\_7d}(r, t)}{\max(\text{stars}(r, t_{-7}), 1)} \times 100$$
   - **30-Day Delta:** Suppressed (`NULL`, status `INSUFFICIENT_HISTORY`) if $K(r, t) < 30$ or no snapshot exists in $[t-32, t-28]$. Computed analogously against $t_{-30}$.

7. **Release Adoption Velocity (`release_adoption_velocity`):**
   Because neither `pypistats.org/recent` nor `api.npmjs.org/downloads/point` provides historical per-version download series (npm `/versions/{pkg}/last-week` covers only 7 days; PyPI lacks a public per-version REST endpoint), release adoption velocity is defined deterministically as a **paired bivariate metric** from Category 1:
   - `stable_releases_90d(p, t)`: count of non-prerelease, non-yanked releases in $(t-90\text{d}, t]$.
   - `post_release_download_lift_pct(p, t)`: for the most recent stable release date $t_{\text{rel}} \in [t-60\text{d}, t-7\text{d}]$, compare mean daily downloads in $[t_{\text{rel}}, \min(t_{\text{avail}}, t_{\text{rel}}+6)]$ against mean daily downloads in $[t_{\text{rel}}-7, t_{\text{rel}}-1]$:
     $$\text{post\_release\_download\_lift\_pct} = \frac{\bar{d}_{\text{post}, 7\text{d}} - \bar{d}_{\text{pre}, 7\text{d}}}{\max(\bar{d}_{\text{pre}, 7\text{d}}, 1)} \times 100$$
   *(Returns `NULL` with status `NO_RECENT_STABLE_RELEASE_IN_WINDOW` if no stable release occurred in $[t-60\text{d}, t-7\text{d}]$.)*

8. **Composite Adoption Signal Score (`adoption_signal_score`, within ecosystem $E$, `[0, 100]`):**
   $$\text{adoption\_signal\_score}(p, t) = 0.65 \cdot \text{adoption\_eco\_pctl}(p, t) + 0.20 \cdot \text{stars\_eco\_pctl}(p, t) + 0.15 \cdot \text{forks\_eco\_pctl}(p, t)$$
   - `forks_to_stars_ratio` $= \text{forks\_count} / \text{NULLIF}(\text{stargazers\_count}, 0)$ is exposed alongside as an engagement-vs-bookmarking diagnostic.

### 3.4 Required Observations & Minimum Data Requirements

| Metric | Lineage Category | Valid at `T0`? | Minimum Observations | Status if Below Threshold |
|---|---|---|---|---|
| `downloads_7d` | Category 1 | **Yes** | `>= 7` daily rows in trailing window | `INSUFFICIENT_HISTORY` (`NULL`) |
| `downloads_30d`, `adoption_eco_pctl` | Category 1 | **Yes** | `>= 30` daily rows | `INSUFFICIENT_HISTORY` (`NULL`) |
| `download_growth_30d_pct` | Category 1 | **Yes** | `>= 60` daily rows (`180d` PyPI / `18mo` npm available) | `INSUFFICIENT_HISTORY` (`NULL`) |
| `stars_delta_7d`, `forks_delta_7d` | Category 3 | **No** | `>= 7` snapshots across `>= 7` days from `T0` | `INSUFFICIENT_HISTORY` (`NULL`) |
| `stars_delta_30d`, `forks_delta_30d` | Category 3 | **No** | `>= 30` snapshots across `>= 30` days from `T0` | `INSUFFICIENT_HISTORY` (`NULL`) |

### 3.5 Missing-Data Behavior
- If `fact_repository_snapshot` is unavailable (e.g., GitHub API quota exhaustion or transient `403`/`5xx`), `stars_eco_pctl` and `forks_eco_pctl` are `NULL`, `adoption_signal_score` falls back to `adoption_eco_pctl` only, and `adoption_completeness_flag` is set to `'REGISTRY_DOWNLOADS_ONLY'` (never imputing `stars = 0`).
- If `pypistats.org` fails for a package, `downloads_30d` stays `NULL` (never reading PyPI JSON `downloads = -1`).

### 3.6 Known Biases & Critical Conceptual Distinctions
1. **Why GitHub Stars Are Popularity/Attention, NOT Enterprise Adoption:**
   - Stars measure developer bookmarking, social media virality, and tutorial visibility—not production deployments. Many enterprises vendor or mirror internal artifacts without starring upstream repositories.
   - Stars are cumulative monotonic stock variables (users rarely un-star), biasing older libraries over newer ones.
   - **Monorepo Inflation (`10/24` npm packages):** `react` (`react/react`), `@angular/core` (`angular/angular`), `@nestjs/core` (`nestjs/nest`), `vite` (`vitejs/vite`), `prisma` (`prisma/prisma-cli`), `jest`, `vitest`, `svelte`, `nuxt`, and `tailwindcss` inherit stars/forks for their **entire monorepo** (including sibling packages, docs, and CLIs).
2. **Why Raw npm vs. PyPI Download Counts Are Incommensurable:**
   - **Source & Window Asymmetry:** `api.npmjs.org` retains ~18 months with a 1–3 day lag, whereas `pypistats.org` retains 180 days derived from BigQuery Linehaul logs.
   - **Resolver & Caching Behavior:** CI/CD pipelines, ephemeral Docker builds, `pip` vs `npm`/`pnpm` cache hit rates, corporate Artifactory/Verdaccio mirrors, and transitive pull depth (`express` pulled transitively vs `django` installed explicitly) inflate or deflate raw download counts differently across ecosystems.
   - **Accidental Traffic Trap:** Even excluded placeholders (`nestjs`: `76,277/mo`; `pytorch`: `171,596/mo`) receive tens of thousands of automated/typo downloads.
   - **Rule:** Never compare `npm_pkg.downloads_30d` directly against `pypi_pkg.downloads_30d`. Always compare via `adoption_eco_pctl` within each ecosystem.

### 3.7 Interpretation Guidance & Validation Strategy
- **Interpretation:** Prioritize `downloads_30d` + `download_growth_30d_pct` + `adoption_eco_pctl` for operational adoption; treat `stars_count` as community awareness context, always checking `is_monorepo_shared`.
- **Validation Strategy:**
  1. Invariant test: `0.0 <= adoption_eco_pctl <= 100.0`, median of 24-package ecosystem $= 50.0$.
  2. Strict gate test: Inject 6 daily snapshots in `fact_repository_snapshot` -> assert `stars_delta_7d IS NULL` and `trend_status = 'INSUFFICIENT_HISTORY'`; inject 7th snapshot -> assert non-null delta.
  3. Cross-ecosystem guard test: Assert SQL/model layer rejects any attempt to compute `adoption_eco_pctl` across pooled `npm + pypi` rows.
  4. PyPI sentinel test: Assert pipeline rejects `downloads_1d < 0` (`-1`).

### 3.8 Hypothetical Worked Example (Engine 1)
> **Note:** All values below are **hypothetical** for illustration.

Consider hypothetical `npm:pkg_beta` evaluated at `T0 + 3` (`2026-12-07`, only 4 Category 3 snapshots collected) and `T0 + 35` (`2027-01-08`, 36 Category 3 snapshots collected):
- **Category 1 Downloads (valid immediately at `T0 + 3`):**
  - `downloads_30d` = `120,000,000`; prior 30d (`downloads_30d_prev`) = `100,000,000`; `downloads_7d` = `32,200,000`.
  - `download_growth_30d_pct` = $\frac{120{,}000{,}000 - 100{,}000{,}000}{100{,}000{,}000} \times 100 = +20.00\%$.
  - `download_pace_ratio` = $\frac{32{,}200{,}000 / 7}{120{,}000{,}000 / 30} = \frac{4{,}600{,}000}{4{,}000{,}000} = 1.15$ (accelerating).
  - Among $N_{\text{npm}} = 24$ npm packages, `17` have strictly lower `downloads_30d` and `0` tie:
    $$\text{adoption\_eco\_pctl} = \frac{17 + 0.5(1 - 1)}{24 - 1} \times 100 = \frac{17}{23} \times 100 = 73.91$$
- **Category 3 Repo Attention:**
  - `stars_count` ranks above `15` npm peers (`stars_eco_pctl` = $\frac{15}{23} \times 100 = 65.22$); `forks_count` ranks above `14` npm peers (`forks_eco_pctl` = $\frac{14}{23} \times 100 = 60.87$).
  - At `T0 + 3` (`K = 4 < 7`): `stars_delta_7d = NULL` (`INSUFFICIENT_HISTORY`), `stars_delta_30d = NULL` (`INSUFFICIENT_HISTORY`).
  - At `T0 + 35` (`K = 36 >= 30`): if `stars(T0+5) = 40,000`, `stars(T0+28) = 40,900`, `stars(T0+35) = 41,200`, then `stars_delta_7d = +300 (+0.73%)`, `stars_delta_30d = +1,200 (+3.00%)`.
- **Composite Score:**
  $$\text{adoption\_signal\_score} = 0.65(73.91) + 0.20(65.22) + 0.15(60.87) = 48.04 + 13.04 + 9.13 = 70.22$$

---

## 4. Engine 2 — Ecosystem Health Intelligence

### 4.1 Business Question
> *"Is a package actively maintained with healthy release hygiene and distributed maintainer resilience, or does it exhibit abandonment, release stagnation, excessive yanked churn, or single-maintainer bus-factor concentration?"*

### 4.2 Inputs (Canonical Tables & Data Categories)

| Source Table | Columns Used | Category | Upstream Source & Caveats |
|---|---|---|---|
| `dim_package` | `package_key`, `ecosystem_id`, `repo_key` | Static/SCD | Validated 48-package cohort |
| `dim_repository` | `repo_key`, `owner_repo`, `monorepo_directory`, `is_monorepo_shared` | Static/SCD | `10/24` npm packages share monorepo roots |
| `fact_package_release` | `package_key`, `version`, `published_at_utc`, `is_prerelease`, `is_yanked`, `is_deprecated` | **Category 1 & 2** | npm packument `time` + `deprecated`; PyPI JSON/PEP 691 `upload_time` + `yanked` |
| `fact_package_snapshot` | `package_key`, `snapshot_date`, `is_deprecated_latest`, `pypi_project_status` | **Category 3** | Registry latest/project-status snapshot |
| `fact_repository_snapshot` | `repo_key`, `snapshot_date`, `pushed_at_utc`, `commits_30d`, `commits_30d_is_lower_bound`, `archived_flag`, `disabled_flag`, `top10_contributor_commits_json`, `mapped_contributor_cap_hit` | **Category 3** | GitHub REST `/repos/{owner}/{repo}`, `/commits?per_page=100&since=30d`, `/contributors?per_page=10&anon=1`. **Phase 1 caveat:** live `200`/`304` repo payloads not verified under `0/60` quota exhaustion; CI uses `GITHUB_TOKEN`. |
| **Output:** `fact_ecosystem_health_snapshot` | `package_key`, `snapshot_date`, `ecosystem_health_score`, `health_tier`, subscores, flags | **Category 4** | Gold mart |

### 4.3 Exact Metric Definitions & Deterministic Formulas

Let $R(p)$ be all recorded releases of package $p$, and define the **active stable release set** as:
$$R_{\text{stable}}(p) = \{ r \in R(p) : r.\text{is\_prerelease} = \text{FALSE} \;\land\; r.\text{is\_yanked} = \text{FALSE} \;\land\; r.\text{is\_deprecated} = \text{FALSE} \}$$
*(This ensures pre-releases tagged as `latest` such as `prisma@8.0.0-rc.40` and historical yanked releases such as `polars` `67/435` do not distort stable maintenance cadence.)*

1. **Maintenance Cadence (`days_since_last_stable_release`, `releases_90d`):**
   - `days_since_last_stable_release(p, t)` $= \max\left(0, \left\lfloor \frac{t_{\text{utc}} - \max_{r \in R_{\text{stable}}(p)} r.\text{published\_at\_utc}}{86{,}400\text{ s}} \right\rfloor\right)$
   - `releases_90d(p, t)` $= |\{ r \in R_{\text{stable}}(p) : t_{\text{utc}} - 90\text{d} < r.\text{published\_at\_utc} \le t_{\text{utc}} \}|$

2. **Commit Recency & Activity (`days_since_last_push`, `commits_30d`):**
   - `days_since_last_push(r, t)` $= \max\left(0, \left\lfloor \frac{t_{\text{utc}} - r.\text{pushed\_at\_utc}}{86{,}400\text{ s}} \right\rfloor\right)$
   - `commits_30d(r, t)`: Count of commits returned by `GET /repos/{owner}/{repo}/commits?per_page=100&since={t - 30d}` across up to `max_pages = 3` (max `300` commits counted; if `Link rel="next"` persists after page 3, record `commits_30d = 300` and set `commits_30d_is_lower_bound = TRUE` to bound API budget).

3. **Contributor Bus Factor (`top_1_share`, `top_3_share`, `contributor_hhi_top10`, `effective_top10_bus_factor`):**
   From `GET /repos/{owner}/{repo}/contributors?per_page=10&anon=1`, let $c_1 \ge c_2 \ge \dots \ge c_k$ ($1 \le k \le 10$) be the descending `contributions` counts of the top $k$ contributors, and $C_{\text{top10}} = \sum_{i=1}^{k} c_i > 0$:
   $$\text{top\_1\_share} = \frac{c_1}{C_{\text{top10}}}, \qquad \text{top\_3\_share} = \frac{\sum_{i=1}^{\min(3, k)} c_i}{C_{\text{top10}}}$$
   $$\text{HHI}_{\text{top10}} = \sum_{i=1}^{k} \left(\frac{c_i}{C_{\text{top10}}}\right)^2, \qquad \text{effective\_top10\_bus\_factor} = \frac{1}{\text{HHI}_{\text{top10}}}$$
   - **Mandatory Scope & Cap Caveats:**
     1. GitHub's `/contributors` endpoint maps only the **first 500 author email addresses** to GitHub logins; remaining authors appear as anonymous aggregated records when `anon=1` is passed.
     2. Shares and HHI are normalized over the **top-10 contributor pool** $C_{\text{top10}}$ (not unobservable global commits beyond page 1), so `top_1_share` is an **upper-bound concentration indicator among top maintainers**.
     3. For the `10/24` monorepo npm packages, contributor concentration reflects the **entire monorepo** (`metric_scope = 'MONOREPO_ROOT'`).

4. **Archive, Deprecation & Yanked Hygiene (`archived`, `deprecated`, `yanked_ratio`):**
   - `archived_flag`: `TRUE` if GitHub `archived = true` or `disabled = true`.
   - `deprecated_flag`: `TRUE` if npm latest/default version has `deprecated` string non-empty, or PyPI PEP 792 `project_status` is `'archived'`/`'deprecated'`.
   - `yanked_ratio`: $\frac{|\{r \in R(p) : r.\text{is\_yanked} = \text{TRUE}\}|}{\max(|R(p)|, 1)}$ (`0.0` for npm where `is_yanked` is inapplicable).

5. **Deterministic Subscores (`[0, 100]`, higher = healthier) & Composite `ecosystem_health_score`:**
   - **Release Cadence Subscore (`S_release_cadence`, weight `0.30`):**
     $$S_{\text{days}}(d) = \begin{cases} 100 & d \le 14 \\ \max\left(0,\; 100 \cdot \left(1 - \frac{d - 14}{351}\right)\right) & d > 14 \end{cases}, \qquad S_{\text{rel}}(n_{90}) = \min\left(100,\; \frac{n_{90}}{4} \times 100\right)$$
     $$S_{\text{release\_cadence}} = 0.70 \cdot S_{\text{days}}(\text{days\_since\_last\_stable\_release}) + 0.30 \cdot S_{\text{rel}}(\text{releases\_90d})$$
   - **Commit Activity Subscore (`S_commit_activity`, weight `0.30`):**
     $$S_{\text{push}}(d_p) = \begin{cases} 100 & d_p \le 7 \\ \max\left(0,\; 100 \cdot \left(1 - \frac{d_p - 7}{173}\right)\right) & d_p > 7 \end{cases}, \qquad S_{\text{comm}}(c_{30}) = \min\left(100,\; \frac{\ln(1 + c_{30})}{\ln(1 + 60)} \times 100\right)$$
     $$S_{\text{commit\_activity}} = 0.50 \cdot S_{\text{push}}(\text{days\_since\_last\_push}) + 0.50 \cdot S_{\text{comm}}(\text{commits\_30d})$$
   - **Bus Factor Subscore (`S_bus_factor`, weight `0.25`):**
     $$S_{\text{bus\_factor}} = \begin{cases} 0.0 & \text{if } k \le 1 \text{ or } C_{\text{top10}} = 0 \\ \frac{1 - \text{HHI}_{\text{top10}}}{1 - 1/k} \times 100 \times \left(\mathbb{I}[\text{top\_1\_share} \le 0.70] + 0.75 \cdot \mathbb{I}[\text{top\_1\_share} > 0.70]\right) & \text{if } k > 1 \end{cases}$$
   - **Release Hygiene Subscore (`S_release_hygiene`, weight `0.15`):**
     $$S_{\text{release\_hygiene}} = 100 \times \left(1 - \min\left(1.0,\; \frac{\text{yanked\_ratio}}{0.25}\right)\right)$$
   - **Composite Score & Hard Lifecycle Gate:**
     $$H_{\text{raw}} = 0.30 \cdot S_{\text{release\_cadence}} + 0.30 \cdot S_{\text{commit\_activity}} + 0.25 \cdot S_{\text{bus\_factor}} + 0.15 \cdot S_{\text{release\_hygiene}}$$
     $$\text{ecosystem\_health\_score} = \begin{cases} \min(H_{\text{raw}}, 15.0) & \text{if } \text{archived\_flag} = \text{TRUE} \lor \text{deprecated\_flag} = \text{TRUE} \\ H_{\text{raw}} & \text{otherwise} \end{cases}$$
   - **Deterministic Health Tiers:** `EOL_OR_ARCHIVED` (if archived/deprecated gate triggered), else `HEALTHY` ($\ge 75.0$), `MODERATE` ($50.0–74.99$), `AT_RISK` ($25.0–49.99$), `STAGNANT_OR_CONCENTRATED` ($< 25.0$).

### 4.4 Required Observations, Minimum Data & Missing-Data Behavior
- **Minimum Data:** At least `1` non-prerelease release in `fact_package_release` (for `days_since_last_stable_release`; if a package has *only* pre-releases, set `days_since_last_stable_release = NULL` and `S_release_cadence = 25.0` with flag `NO_STABLE_RELEASE_FOUND`).
- **Missing GitHub Repo Data:** If `fact_repository_snapshot` is missing for run $t$ (e.g., quota limit), do **not** impute `commits_30d = 0` or `HHI = 1.0`. Re-normalize over observed registry subscores (`0.30 + 0.15 = 0.45`) AND flag `health_completeness_status = 'REGISTRY_ONLY_NO_GITHUB'` (`S_commit_activity = NULL`, `S_bus_factor = NULL`).
- **Empty `/releases` vs Git Tags:** As documented in R1, some repos push Git tags without GitHub Releases; therefore Engine 2 derives release cadence from **package registry release timestamps** (`fact_package_release` Category 1), avoiding GitHub `/releases` omissions.

### 4.5 Known Biases, Interpretation Guidance & Validation Strategy
- **Biases:** (1) Mature "done" utilities (`lodash`, `seaborn`) may have long release intervals despite active security maintenance; pairing `days_since_last_stable_release` with `days_since_last_push` prevents false abandonment alarms. (2) Monorepo roots (`10/24` npm packages) inflate `commits_30d` and dilute apparent bus-factor concentration relative to the individual package directory. (3) Historical commit counts in `/contributors` weight old commits equally with recent commits (a maintainer who left 4 years ago may still dominate `top_1_share`—mitigated by inspecting `commits_30d` alongside HHI).
- **Validation Strategy:** Assert `HHI_top10` stays in $[1/k, 1.0]$; verify `archived_flag = TRUE` always caps `ecosystem_health_score <= 15.0`; test `prisma`-like pre-release `latest` tag filtering so `-rc` versions are excluded from `R_stable`.

### 4.6 Hypothetical Worked Example (Engine 2)
> **Note:** All values below are **hypothetical** for illustration.

Consider hypothetical `pypi:pkg_gamma` with:
- `days_since_last_stable_release = 14`, `releases_90d = 3`, `yanked = 2` out of `120` total releases (`yanked_ratio = 2/120 = 0.0167`).
- `days_since_last_push = 2`, `commits_30d = 45`, `archived_flag = FALSE`, `deprecated_flag = FALSE`.
- Top-10 contributor commit counts from `/contributors?per_page=10&anon=1`: `[420, 180, 110, 80, 60, 50, 40, 30, 20, 10]` ($k = 10$, $C_{\text{top10}} = 1{,}000$).

Step-by-step deterministic calculation:
1. $S_{\text{release\_cadence}}$: $S_{\text{days}}(14) = 100.0$; $S_{\text{rel}}(3) = (3/4)\times 100 = 75.0 \implies S_{\text{release\_cadence}} = 0.70(100.0) + 0.30(75.0) = 92.50$.
2. $S_{\text{commit\_activity}}$: $S_{\text{push}}(2) = 100.0$; $S_{\text{comm}}(45) = \frac{\ln(46)}{\ln(61)} \times 100 = \frac{3.8286}{4.1109} \times 100 = 93.13 \implies S_{\text{commit\_activity}} = 0.50(100.0) + 0.50(93.13) = 96.57$.
3. Bus Factor:
   - $\text{top\_1\_share} = 420 / 1{,}000 = 0.4200$ (`42.0%`, $\le 0.70$).
   - $\text{top\_3\_share} = (420 + 180 + 110) / 1{,}000 = 0.7100$ (`71.0%`).
   - $\text{HHI}_{\text{top10}} = 0.42^2 + 0.18^2 + 0.11^2 + 0.08^2 + 0.06^2 + 0.05^2 + 0.04^2 + 0.03^2 + 0.02^2 + 0.01^2 = 0.2364$.
   - $\text{effective\_top10\_bus\_factor} = 1 / 0.2364 = 4.23$.
   - $S_{\text{bus\_factor}} = \frac{1 - 0.2364}{1 - 0.10} \times 100 = \frac{0.7636}{0.90} \times 100 = 84.84$.
4. $S_{\text{release\_hygiene}} = 100 \times (1 - 0.01667 / 0.25) = 93.33$.
5. **Composite:**
   $$\text{ecosystem\_health\_score} = 0.30(92.50) + 0.30(96.57) + 0.25(84.84) + 0.15(93.33) = 27.75 + 28.97 + 21.21 + 14.00 = 91.93 \quad (\text{Tier: } \texttt{HEALTHY})$$

---

## 5. Engine 3 — Dependency Risk Intelligence

### 5.1 Business Question
> *"For a target package version, what is its resolved vs. declared dependency blast radius, active version-specific security exposure (after OSV alias deduplication), historical advisory maintenance context, and license compliance risk—explicitly accounting for deps.dev graph lag and missing severity ratings?"*

### 5.2 Inputs (Canonical Tables & Data Categories)

| Source Table | Columns Used | Category | Upstream Source & Caveats |
|---|---|---|---|
| `dim_package` | `package_key`, `ecosystem_id`, `package_name`, `license_spdx_normalized`, `license_source` | Static/SCD | PyPI cascade (`license_expression` -> concise `license` -> `classifiers`) |
| `fact_dependency_graph_snapshot` | `package_key`, `target_version`, `resolved_version`, `graph_completeness_status`, `resolution_lag_days`, `snapshot_date` | **Category 3** | `deps.dev v3 :dependencies` (~3+ wk lag observed after `2026-11-10`) + `:requirements` |
| `fact_resolved_dependency_edge` | `graph_snapshot_id`, `from_node_id`, `to_node_id`, `relation` (`SELF`/`DIRECT`/`INDIRECT`), `is_bundled`, `depth` | **Category 3** | `deps.dev :dependencies` (`SELF` excluded from counts; `>` bundled names flagged) |
| `fact_dependency_declaration` | `package_key`, `version`, `dep_scope` (`runtime`/`peer`/`dev`/`optional`/`extra_gated`), `extra_name`, `dep_count` | **Category 1/2** | `deps.dev :requirements` (always available even when `:dependencies` returns `404`) |
| `dim_vulnerability` | `vuln_id`, `aliases_json`, `cvss_v4_vector`, `cvss_v4_score`, `cvss_v3_vector`, `cvss_v3_score`, `db_specific_severity`, `is_malicious_pkg`, `published_at_utc`, `withdrawn_at_utc` | **Category 1/2** | OSV.dev `/v1/query`, `/v1/querybatch`, `/v1/vulns/{id}`. Case-sensitive `"npm"` and `"PyPI"`. |
| `bridge_package_advisory` | `package_key`, `version`, `vuln_id`, `alias_cluster_id`, `fixed_version`, `is_active_on_target` | **Category 3** | Version-specific & package-wide OSV evaluation |
| **Output:** `fact_dependency_risk_snapshot` | `package_key`, `target_version`, `snapshot_date`, `dependency_risk_score`, `exposure_tier`, `graph_completeness_status`, `license_risk_tier`, etc. | **Category 4** | Gold mart |

### 5.3 Sub-Model 3A: Structural Dependency & `deps.dev` Lag-Aware Completeness

#### 5.3.1 Three-State `graph_completeness_status` (Never Silent Substitution!)
When resolving target version $v_{\text{target}}$:
1. **`RESOLVED_EXACT`**: `deps.dev :dependencies` returned `HTTP 200` for `(ecosystem, pkg, v_target)`.
2. **`RESOLVED_PRIOR_VERSION`**: `:dependencies` returned `HTTP 404` for $v_{\text{target}}$ (verified `~24`-day lag in Phase 1), so the pipeline resolved the most recent prior version $v_{\text{prior}}$ with `:dependencies == 200`. Record `resolved_version = v_prior` and `resolution_lag_days = (v_target.published_at - v_prior.published_at)` explicitly.
3. **`DECLARED_ONLY_FALLBACK`**: No version has `:dependencies == 200`; only `:requirements` is available. Resolved graph metrics (`direct_dep_count`, `transitive_dep_count`, `max_graph_depth`, `bundled_dep_count`) remain **`NULL`**—**never** copy `:requirements` counts into resolved fields or set `transitive_dep_count = 0`.

#### 5.3.2 Structural Metrics
From `:dependencies` (when `graph_completeness_status IN ('RESOLVED_EXACT', 'RESOLVED_PRIOR_VERSION')`):
- `direct_dep_count`: Count of distinct non-`SELF` nodes with `relation == 'DIRECT'`. *(Note: `nodes.length == 1` (`SELF` only, e.g., `zod@4.6.7`, `react@19.3.1`) is a legitimate `0` resolved dependencies—distinct from `404`!)*
- `transitive_dep_count`: Count of distinct nodes with `relation == 'INDIRECT'`.
- `max_graph_depth`: Maximum shortest-path hop distance from `SELF` node (`0`) computed via Breadth-First Search (BFS) over `edges[]` with visited-set cycle protection (bounded traversal depth `<= 2,500` nodes/root per R5 hardware guardrails).
- `bundled_dep_count`: Count of nodes where `bundled == true` (note `>`-encoded names like `npm>12.2.1>@npmcli/agent>agent-base` must be flagged/stripped before downstream `GetVersion` calls).
- `optional_platform_dep_count`: Count of resolved nodes declared under npm `optionalDependencies` or matching OS/CPU platform suffixes (e.g., `@img/sharp-darwin-arm64`), reflecting deps.dev's cross-platform npm retention behavior.

From `:requirements` (`fact_dependency_declaration`, always available even on `:dependencies` `404`):
- `declared_runtime_dep_count` (npm `dependencies`; PyPI unconditional `requires_dist`)
- `peer_dep_count` (npm `peerDependencies`; `0` for PyPI)
- `dev_dep_count` (npm `devDependencies`; PyPI dev/test extras if identified)
- `extra_gated_count` (PyPI `extra == "..."` conditional dependencies, e.g., `transformers` `68` extra-gated deps; `0` for npm)

#### 5.3.3 Structural Blast Radius Risk Subscore (`S_blast_radius` $\in [0, 100]$, higher = higher risk)
When `RESOLVED_EXACT` or `RESOLVED_PRIOR_VERSION`:
$$N_{\text{tot}} = \text{direct\_dep\_count} + \text{transitive\_dep\_count}$$
$$S_{\text{nodes}} = \min\left(100,\; \frac{\ln(1 + N_{\text{tot}})}{\ln(1 + 200)} \times 100\right), \quad S_{\text{depth}} = \min\left(100,\; \frac{\text{max\_graph\_depth}}{8} \times 100\right)$$
$$S_{\text{opt\_bun}} = \min\left(100,\; \frac{\text{bundled\_dep\_count} + 0.5 \cdot \text{optional\_platform\_dep\_count}}{20} \times 100\right)$$
$$S_{\text{blast\_radius}} = 0.45 \cdot S_{\text{nodes}} + 0.35 \cdot S_{\text{depth}} + 0.20 \cdot S_{\text{opt\_bun}}$$
When `DECLARED_ONLY_FALLBACK` (no resolved graph exists anywhere in history):
- Compute conservative fallback proxy using declared manifest complexity (`declared_runtime_dep_count + 0.5 * peer_dep_count + 0.25 * extra_gated_count`) scaled via $\min(100, \frac{\ln(1 + N_{\text{decl\_eff}})}{\ln(1 + 40)} \times 100)$, and set `graph_risk_confidence = 'LOW_DECLARED_ONLY'`.

### 5.4 Sub-Model 3B: Security Exposure via OSV.dev Two-Dimension Model

1. **Pre-Processing & Alias Connected-Component Clustering:**
   - Filter out any advisory with `withdrawn_at_utc IS NOT NULL` (via `GET /v1/vulns/{id}` cache).
   - Over all active returned records $V$, construct an undirected graph connecting each advisory `id` to every identifier in its `aliases[]` array. Compute **connected components** $C_1, \dots, C_m$. Each connected component $C_j$ equals **1 unique vulnerability** (eliminating `2.00x` `GHSA-*` + `PYSEC-*` duplication).

2. **Deterministic Severity Resolution Hierarchy per Cluster $C_j$:**
   Across all member records $v \in C_j$:
   - **Check Malicious Package Flag:** If any $v \in C_j$ has `id` starting with `"MAL-"`, set `cluster_is_malicious = TRUE` (critical supply-chain override).
   - **Tier 1 (Quantitative CVSS):** Compute deterministic FIRST.org base score from `CVSS_V4` (preferred if valid vector present) or `CVSS_V3` (`severity[]` array across all sibling records in $C_j$, recovering CVSS from `GHSA-*` when `PYSEC-*` lacks it). Take $\max_{v \in C_j} \text{cvss\_score}(v)$.
   - **Tier 2 (Qualitative Fallback):** If zero CVSS vectors exist in $C_j$, map `database_specific.severity` deterministically: `CRITICAL -> 9.5`, `HIGH -> 7.5`, `MODERATE`/`MEDIUM -> 5.0`, `LOW -> 2.0`, marking `severity_source = 'DATABASE_SPECIFIC_BAND'`.
   - **Tier 3 (`UNKNOWN` Preservation):** If **no** record in $C_j$ contains CVSS or `database_specific.severity`, set `cluster_cvss = NULL`, `cluster_severity_band = 'UNKNOWN'`. **NEVER convert `UNKNOWN` to `0` or `LOW`.**

3. **Dimension A — Version-Specific Active Exposure (Primary Risk Signal for $v_{\text{target}}$):**
   Query OSV for exact `(ecosystem, package_name, v_target)` (and optionally across resolved dependency nodes when `:dependencies` is available, tracked separately as `transitive_active_cluster_count`).
   - **Deterministic `exposure_tier` Classification:**
     - `CRITICAL_EXPOSURE`: `has_malicious_release = TRUE` OR $\ge 1$ active cluster with `CVSS >= 9.0` / `CRITICAL`.
     - `HIGH_EXPOSURE`: `0` Critical, $\ge 1$ active cluster with `CVSS 7.0–8.9` / `HIGH`.
     - `MODERATE_LOW_EXPOSURE`: `0` Critical/High, $\ge 1$ active cluster with `CVSS < 7.0` / `MODERATE` / `LOW`.
     - `UNSCORED_EXPOSURE`: `0` scored clusters, $\ge 1$ active cluster with `cluster_severity_band = 'UNKNOWN'`.
     - `NO_KNOWN_ADVISORIES`: `0` active clusters for `(ecosystem, package_name, v_target)` as of `fetched_at_utc` *(always paired with mandatory disclaimer: "No known advisories in OSV.dev as of `<UTC>`; does not guarantee zero vulnerabilities")*.
   - **Minimum Safe Upgrade Version (`min_safe_upgrade_version`):**
     For each active cluster $C_j$ on $(p, v_{\text{target}})$, extract the lowest `fixed` event $> v_{\text{target}}$ matching ecosystem ordering (`SemVer 2.0.0` for npm; `PEP 440` `packaging.version` for PyPI). If every active cluster has a `fixed` version, `min_safe_upgrade_version` $= \max_{j} v_{\text{fixed}, j}^{\min}$; if any active cluster lacks a `fixed` event, emit `'NO_UNIFIED_FIX_AVAILABLE'`.
   - **Security Exposure Risk Subscore (`S_security` $\in [0, 100]$, higher = higher risk):**
     Let $n_{\text{act}}$ be total active clusters on $v_{\text{target}}$, $n_{\text{unk}}$ be active `UNKNOWN` clusters, and $c_{\max}$ be max resolved CVSS (or Tier 2 ordinal score) across scored clusters:
     - If `has_malicious_release = TRUE`: $S_{\text{security}} = 100.0$.
     - Else if $n_{\text{act}} == 0$: $S_{\text{security}} = 0.0$.
     - Else if $n_{\text{act}} == n_{\text{unk}}$ (`UNSCORED_EXPOSURE` only):
       $$S_{\text{security}} = \min(60.0,\; 35.0 + 5.0 \cdot (n_{\text{unk}} - 1))$$
       *(Explicit uncertainty floor `>= 35.0`—`UNKNOWN` severity NEVER collapses to `0` risk!)*
     - Else ($\ge 1$ scored cluster):
       $$S_{\text{security}} = \min\left(100.0,\; 10.0 \cdot c_{\max} + \min\left(10.0,\; 4.0 \cdot (n_{\text{act}} - 1)\right)\right)$$
     *(If resolved transitive nodes contain active critical/high clusters when direct version has 0, surface `transitive_exposure_tier` and add a bounded `0.25 * S_sec_transitive` surcharge capped at `100.0`.)*

4. **Dimension B — Historical Advisory Context (Informational Context ONLY):**
   Computed from package-wide OSV query (deduplicated into alias clusters):
   - `hist_clusters_recent_24m`: unique clusters with `published >= t - 24 months`.
   - `hist_clusters_older_gt24m`: unique clusters with `published < t - 24 months`.
   - `patch_availability_ratio`: fraction of historical clusters having at least one `fixed` version event.
   - `latest_version_vuln_count`: active cluster count on registry `latest_stable_version`.
   - **Strict Rule:** Dimension B is NEVER added as a penalty to `S_security` or `dependency_risk_score` (avoiding false penalties against mature 20-year packages like `django` that actively patch CVEs).

### 5.5 Sub-Model 3C: License Risk Indicators
- **Deterministic Extraction Cascade:**
  - `npm`: `package.license` (24/24 clean SPDX).
  - `PyPI`: `info.license_expression` (PEP 639) $\rightarrow$ normalized short `info.license` ($\le 40$ chars) $\rightarrow$ `info.classifiers` (`License :: OSI Approved :: ...`) $\rightarrow$ `UNKNOWN`.
  - Cross-check against GitHub `license.spdx_id` (`NOASSERTION` / `null` flags `license_cross_check_mismatch = TRUE` without overwriting valid SPDX).
- **License Risk Tiers & Subscore (`S_license` $\in [0, 100]$, higher = higher risk):**
  - `PERMISSIVE_OSI` (`MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `ISC`, `0BSD`, `Zlib`, `CC0-1.0`, `PSF-2.0`, and pure `AND` compounds like `numpy`, `torch`): $S_{\text{license}} = 0.0$.
  - `WEAK_COPYLEFT` (`MPL-2.0`, `LGPL-*`, `EPL-*`): $S_{\text{license}} = 40.0$.
  - `UNKNOWN_OR_NONSTANDARD` (`NOASSERTION`, `non-standard`, `UNKNOWN`, unparsed custom): $S_{\text{license}} = 50.0$ (`license_review_required = TRUE`; **never `0.0`**).
  - `STRONG_COPYLEFT` (`GPL-*`, `AGPL-*`, `SSPL-*`): $S_{\text{license}} = 85.0$ (`copyleft_propagation_flag = TRUE`).
- **Mandatory Legal Disclaimer:** *"License classifications are automated SPDX metadata indicators for engineering triage and do NOT constitute legal advice."*

### 5.6 Composite `dependency_risk_score` (`[0, 100]`, higher = higher risk)
$$\text{dependency\_risk\_score} = 0.55 \cdot S_{\text{security}} + 0.30 \cdot S_{\text{blast\_radius}} + 0.15 \cdot S_{\text{license}}$$
- **Critical Supply-Chain Override:** If `has_malicious_release = TRUE` or `exposure_tier = 'CRITICAL_EXPOSURE'`, enforce `dependency_risk_score = max(dependency_risk_score, 80.0)`.
- **Safety Transform for Engines 4 & 5:** `dependency_safety_score = 100.0 - dependency_risk_score`.

### 5.7 Known Biases, Interpretation Guidance & Validation Strategy
- **Biases:** (1) OSV scrutiny bias—popular packages (`django`, `axios`) have more published advisories than unaudited packages; zero advisories $\ne$ bug-free. (2) `deps.dev` assumes generic 64-bit Linux without PyPI `[extras]`, under-counting extra-heavy stacks like `transformers[torch]` (`9` resolved vs `68` extra-gated). (3) `deps.dev` `:dependencies` `~3+`-week lag affects newly released versions; always surface `graph_completeness_status` and `resolved_version`.
- **Validation Strategy:**
  1. Test OSV alias clustering on `PyPI/django` fixture (`324` raw records -> exactly `162` clusters).
  2. Test `UNKNOWN` severity preservation (`MAL-2026-2307` and unrated `PYSEC-*` without `GHSA` sibling -> must NOT yield `S_security == 0`).
  3. Test `:dependencies` `404` fallback (`fastapi@0.165.1` -> `404` falls back to `0.162.4` with `graph_completeness_status = 'RESOLVED_PRIOR_VERSION'`, never `0` deps).

### 5.8 Hypothetical Worked Example (Engine 3)
> **Note:** All values below are **hypothetical** for illustration.

Consider hypothetical `npm:pkg_delta@4.2.0` published 2 days ago (`deps.dev :dependencies` returns `404`, prior version `4.1.9` returns `200`):
1. **Structural Graph (`RESOLVED_PRIOR_VERSION` via `4.1.9`, lag `18` days):**
   - `direct_dep_count = 10`, `transitive_dep_count = 35` ($N_{\text{tot}} = 45$), `max_graph_depth = 4`, `bundled_dep_count = 0`, `optional_platform_dep_count = 2`.
   - $S_{\text{nodes}} = \min(100, \frac{\ln(46)}{\ln(201)} \times 100) = \frac{3.8286}{5.3033} \times 100 = 72.19$.
   - $S_{\text{depth}} = (4/8) \times 100 = 50.00$.
   - $S_{\text{opt\_bun}} = \frac{0 + 0.5(2)}{20} \times 100 = 5.00$.
   - $S_{\text{blast\_radius}} = 0.45(72.19) + 0.35(50.00) + 0.20(5.00) = 32.49 + 17.50 + 1.00 = 50.99$.
2. **OSV.dev Security Exposure on `4.2.0`:**
   - Raw query returns `3` records: `GHSA-aaaa-1111` (CVSS v3 `7.8`, aliases `["CVE-2026-9999"]`, fixed in `4.2.1`), `CVE-2026-9999` (no `database_specific`, aliases `["GHSA-aaaa-1111"]`), and `GHSA-bbbb-2222` (no CVSS, no `database_specific`, no aliases).
   - Alias clustering collapses `3` records into **`2` unique clusters**: Cluster 1 (`HIGH`, CVSS `7.8`, fix `4.2.1`), Cluster 2 (`UNKNOWN`).
   - `exposure_tier = 'HIGH_EXPOSURE'`; `has_unscored_exposure = TRUE`; `min_safe_upgrade_version = '4.2.1'`.
   - $S_{\text{security}} = \min(100.0,\; 10.0 \times 7.8 + 4.0 \times (2 - 1)) = 78.0 + 4.0 = 82.00$.
3. **License Risk:** `MIT` -> `PERMISSIVE_OSI` -> $S_{\text{license}} = 0.00$.
4. **Composite Risk:**
   $$\text{dependency\_risk\_score} = 0.55(82.00) + 0.30(50.99) + 0.15(0.00) = 45.10 + 15.30 + 0.00 = 60.40$$
   (`dependency_safety_score = 100.0 - 60.40 = 39.60`; completeness flagged `'RESOLVED_PRIOR_VERSION'`).

---

## 6. Engine 4 — Technology Benchmarking

### 6.1 Business Question
> *"How does a package compare strictly against functional peers within the same ecosystem across adoption, ecosystem health, and dependency safety—with transparent peer-group normalization and explicit data-completeness confidence?"*

### 6.2 Defensible Peer Taxonomy Across All 48 Validated Packages (`dim_benchmark_group`)

To enforce apples-to-apples comparisons (never comparing `lodash` to `torch`, and never pooling raw `npm` and `PyPI` download volumes), all 48 validated packages partition cleanly into **11 ecosystem-pure functional benchmark groups**, each having **$n_g \ge 3$** (zero singleton `n=1` groups!):

| `benchmark_group_id` | Ecosystem | Peer Group Name | $n_g$ | Exact Validated Packages (`48/48` Covered) |
|---|---|---|---:|---|
| `NPM_FRONTEND_UI_META` | `npm` | Frontend UI, Meta-Frameworks & UI State/CSS | 8 | `react`, `vue`, `@angular/core`, `svelte`, `next`, `nuxt`, `tailwindcss`, `redux` |
| `NPM_BACKEND_WEB` | `npm` | Node.js Backend Web Frameworks | 3 | `express`, `fastify`, `@nestjs/core` |
| `NPM_CORE_DATA_IO` | `npm` | Node.js ORMs, HTTP, Validation & Core Utilities | 5 | `prisma`, `mongoose`, `axios`, `zod`, `lodash` |
| `NPM_BUILD_LINT_LANG` | `npm` | JS/TS Build Tools, Language & Code Quality | 5 | `vite`, `webpack`, `typescript`, `eslint`, `prettier` |
| `NPM_TESTING` | `npm` | JS/TS Testing & Browser Automation | 3 | `playwright`, `jest`, `vitest` |
| `PYPI_BACKEND_WEB` | `pypi` | Python Backend Web Frameworks | 3 | `fastapi`, `django`, `flask` |
| `PYPI_HTTP_VALIDATION_ORM` | `pypi` | Python HTTP, Schema Validation & ORM | 4 | `requests`, `httpx`, `pydantic`, `sqlalchemy` |
| `PYPI_DATA_SCI_VIS` | `pypi` | Dataframes, Scientific Computing & Visualization | 6 | `numpy`, `pandas`, `polars`, `scipy`, `matplotlib`, `seaborn` |
| `PYPI_ML_DL_AI` | `pypi` | ML, Deep Learning & AI Frameworks | 5 | `scikit-learn`, `torch`, `tensorflow`, `transformers`, `xgboost` |
| `PYPI_DEV_TOOLING_TEST` | `pypi` | Python Testing, Linting & Formatting | 3 | `pytest`, `ruff`, `black` |
| `PYPI_APP_NOTEBOOK_TASK` | `pypi` | Data Apps, Notebooks & Distributed Tasks | 3 | `streamlit`, `jupyterlab`, `celery` |

- **Optional Cross-Ecosystem Comparison View (Engine 5 Shortlists Only):** For cross-stack architecture decisions (e.g., `XECO_BACKEND_WEB`: `express`, `fastify`, `@nestjs/core`, `fastapi`, `django`, `flask`; `XECO_TESTING`: `playwright`, `jest`, `vitest`, `pytest`; `XECO_LINT_FORMAT`: `eslint`, `prettier`, `ruff`, `black`), Engine 4 exposes cross-ecosystem views using **within-ecosystem percentile rank `adoption_eco_pctl` ONLY**—never raw download counts—and sets `is_cross_ecosystem_view = TRUE`.

### 6.3 Inputs, Exact Metric Definitions & Deterministic Formulas

- **Inputs:** `dim_package`, `dim_technology_category`, `dim_benchmark_group`, `fact_package_snapshot` (Engine 1 metrics), `fact_ecosystem_health_snapshot` (Engine 2), `fact_dependency_risk_snapshot` (Engine 3), `fact_data_quality_result`.
- **Output:** `fact_benchmark_ranking_snapshot` (`package_key`, `benchmark_group_id`, `snapshot_date`, within-group percentiles, z-scores, `data_completeness_pct`, `confidence_tier`, `benchmark_composite_score`, `group_rank`).

Let group $G$ have $n_g \ge 2$ peers with observed non-null values $\{x_1, \dots, x_{n_g}\}$ on dimension $d \in \{\text{adoption}, \text{health}, \text{safety}\}$, where `safety = 100.0 - dependency_risk_score` (so all three dimensions share **higher = better** polarity):

1. **Primary Normalization — Within-Group Percentile Rank (`pctl_in_group` $\in [0, 100]$):**
   $$\text{pctl}_{G}(x_p) = \begin{cases} 100.0 & \text{if } n_g = 1 \\ \frac{c_{<}(x_p) + 0.5 \cdot (c_{=}(x_p) - 1)}{n_g - 1} \times 100 & \text{if } n_g \ge 2 \end{cases}$$

2. **Diagnostic Dispersion — Within-Group Z-Score (`z_in_group`):**
   $$\mu_G = \frac{1}{n_g} \sum_{q \in G} x_q, \qquad \sigma_G = \sqrt{\frac{1}{n_g} \sum_{q \in G} (x_q - \mu_G)^2}$$
   $$z_G(x_p) = \begin{cases} \frac{x_p - \mu_G}{\sigma_G} & \text{if } \sigma_G > 10^{-9} \\ 0.0 & \text{otherwise} \end{cases}$$
   *(Flagged `z_reliability_flag = 'SMALL_SAMPLE_N_LT_5'` whenever $n_g < 5$, because standard deviations over $n=3$ or $n=4$ peers are sensitive to single outliers. Primary ranking always uses `pctl_in_group`.)*

3. **Data Completeness & Confidence Score (`data_completeness_pct` $\in [0, 100]$):**
   Deterministic weighted checklist summing to `100%`:

   | Signal Domain | Weight | Full Credit Condition | Partial Credit Rule |
   |---|---:|---|---|
   | Registry Core + SPDX License | `15%` | Valid HTTP 200 + normalized OSI/copyleft SPDX | `8%` if license is `UNKNOWN`/`NOASSERTION` |
   | Category 1 Downloads (`>= 30d`) | `20%` | `>= 30` daily download observations | `10%` if `7–29d`; `0%` if `< 7d` |
   | GitHub Repo Core + Commits 30d | `20%` | Fresh `fact_repository_snapshot` (`HTTP 200`/`304`) | `0%` if missing/quota-exhausted |
   | GitHub Top-10 Contributors | `10%` | Valid `/contributors?per_page=10&anon=1` | `0%` if missing |
   | `deps.dev` Dependency Graph | `20%` | `RESOLVED_EXACT` (`:dependencies` 200) | `12%` if `RESOLVED_PRIOR_VERSION`; `5%` if `DECLARED_ONLY_FALLBACK` |
   | OSV.dev Active Query + Severity | `15%` | Active query succeeded + `0` unscored active clusters | `8%` if `UNSCORED_EXPOSURE` clusters exist; `0%` if query failed |

   **Confidence Tiers:** `HIGH` ($\ge 85.0\%$), `MEDIUM` ($60.0–84.99\%$), `LOW` ($< 60.0\%$).

4. **Composite Benchmark Score (`benchmark_composite_score` $\in [0, 100]$):**
   $$\text{benchmark\_composite\_score}(p, G) = 0.35 \cdot \text{pctl}_{G}(\text{adoption}) + 0.35 \cdot \text{pctl}_{G}(\text{health}) + 0.30 \cdot \text{pctl}_{G}(\text{safety})$$
   Rank `group_rank` descending (`1` = highest; ties broken deterministically by higher `data_completeness_pct`, then higher `safety`, then lexicographical `package_name`).

### 6.4 Minimum Data, Missing-Data Behavior, Biases & Validation
- **Minimum Data:** Peer percentile requires $n_g \ge 2$ non-null peers (`n_g < 2` emits `SINGLETON_NO_PEER_RANK`).
- **Missing-Data Behavior:** If one dimension is `NULL` for package $p$, exclude $p$ from that dimension's peer denominator ($n_g$ adjusted), compute `benchmark_composite_score` over observed dimensions via proportional re-weighting, and reflect the gap directly in `data_completeness_pct`.
- **Biases & Interpretation:** Group size $n_g \in [3, 8]$ means percentiles move in coarse steps ($50$-point steps for $n=3$, $14.3$-point steps for $n=8$). Always inspect raw Engine 1–3 scores alongside `pctl_in_group`.
- **Validation:** Verify all 48 packages map to exactly 1 primary `benchmark_group_id` (coverage = `48/48`, `0` duplicates, `0` singletons).

### 6.5 Hypothetical Worked Example (Engine 4)
> **Note:** All values below are **hypothetical** for illustration.

Benchmarking hypothetical `PYPI_BACKEND_WEB` ($n_g = 3$: `P1`, `P2`, `P3`):
- Raw Scores:
  - `P1`: `adoption = 88.0`, `health = 85.0`, `safety = 82.0` (`risk = 18.0`), `data_completeness = 100%` (`HIGH`)
  - `P2`: `adoption = 72.0`, `health = 90.0`, `safety = 92.0` (`risk = 8.0`), `data_completeness = 92%` (`HIGH`)
  - `P3`: `adoption = 60.0`, `health = 76.0`, `safety = 88.0` (`risk = 12.0`), `data_completeness = 85%` (`HIGH`)
- Within-Group Percentiles (`denom = 3 - 1 = 2`) & Diagnostic Z-Scores (`SMALL_SAMPLE_N_LT_5`):
  - **Adoption** ($\mu = 73.33$, $\sigma = 11.47$): `P1` (`pctl = 100.0`, $z = +1.279$), `P2` (`pctl = 50.0`, $z = -0.116$), `P3` (`pctl = 0.0`, $z = -1.162$).
  - **Health** ($\mu = 83.67$, $\sigma = 5.79$): `P1` (`pctl = 50.0`, $z = +0.230$), `P2` (`pctl = 100.0`, $z = +1.093$), `P3` (`pctl = 0.0`, $z = -1.324$).
  - **Safety** ($\mu = 87.33$, $\sigma = 4.11$): `P1` (`pctl = 0.0`, $z = -1.298$), `P2` (`pctl = 100.0`, $z = +1.136$), `P3` (`pctl = 50.0`, $z = +0.162$).
- **Composite Benchmark Scores & Ranks:**
  - `P2`: $0.35(50.0) + 0.35(100.0) + 0.30(100.0) = 17.50 + 35.00 + 30.00 = \mathbf{82.50}$ (**Rank 1**)
  - `P1`: $0.35(100.0) + 0.35(50.0) + 0.30(0.0) = 35.00 + 17.50 + 0.00 = \mathbf{52.50}$ (**Rank 2**)
  - `P3`: $0.35(0.0) + 0.35(0.0) + 0.30(50.0) = 0.00 + 0.00 + 15.00 = \mathbf{15.00}$ (**Rank 3**)

---

## 7. Engine 5 — Technology Selection Decision Model

### 7.1 Business Question
> *"Given an engineering team's candidate shortlist within a comparable category and explicit priority weights across adoption, maintenance health, security, dependency simplicity, and license clarity, which candidate delivers the highest deterministic multi-criteria utility—and how robust is that choice under alternative scenarios and weight perturbations?"*

### 7.2 Inputs, Criteria & Scenario Presets

- **Inputs:** `dim_selection_criteria` ($m = 5$ criteria), `dim_selection_scenario` (`5` preset scenarios + custom user weights), `fact_benchmark_ranking_snapshot`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`.
- **Output:** `fact_selection_evaluation` (`scenario_id`, `package_key`, `target_version`, `mcda_utility_score`, `selection_rank`, `eligibility_status`, `missing_penalty_applied`, `oat_rank_stability_pct`, `min_crossover_weight_delta`).

#### Five Core Selection Criteria (`dim_selection_criteria`, all scaled `[0, 100]`, higher = preferred)
1. $C_1$ **Adoption (`adoption_momentum`)**: `adoption_eco_pctl` (if cross-ecosystem) or `adoption_signal_score` (if single-ecosystem).
2. $C_2$ **Maintenance Health (`maintenance_health`)**: `ecosystem_health_score` (Engine 2).
3. $C_3$ **Security Safety (`security_posture`)**: $100.0 - S_{\text{security}}$ (Engine 3).
4. $C_4$ **Dependency Simplicity (`dependency_hygiene`)**: $100.0 - S_{\text{blast\_radius}}$ (Engine 3).
5. $C_5$ **License Clarity (`license_clarity`)**: $100.0 - S_{\text{license}}$ (Engine 3).

#### Scenario Presets (`dim_selection_scenario`)
| Scenario ID | $w_1$ (Adoption) | $w_2$ (Health) | $w_3$ (Security) | $w_4$ (Simplicity) | $w_5$ (License) | Sum |
|---|---:|---:|---:|---:|---:|---:|
| `BALANCED` | `0.20` | `0.25` | `0.25` | `0.15` | `0.15` | `1.00` |
| `SECURITY_FIRST` | `0.10` | `0.20` | `0.40` | `0.15` | `0.15` | `1.00` |
| `ADOPTION_FIRST` | `0.45` | `0.20` | `0.15` | `0.10` | `0.10` | `1.00` |
| `MAINTENANCE_FIRST` | `0.15` | `0.45` | `0.20` | `0.10` | `0.10` | `1.00` |
| `ENTERPRISE_COMPLIANCE` | `0.10` | `0.20` | `0.35` | `0.15` | `0.20` | `1.00` |

### 7.3 Deterministic Formulas (WSM, Normalization, Missing Policy & Sensitivity)

1. **Automatic Weight Normalization:**
   Given raw non-negative user weights $\tilde{w}_1, \dots, \tilde{w}_5 \ge 0$ with $\sum_{k=1}^{5} \tilde{w}_k > 0$:
   $$w_j = \frac{\tilde{w}_j}{\sum_{k=1}^{5} \tilde{w}_k} \quad \implies \quad \sum_{j=1}^{5} w_j = 1.0$$
   *(If $\sum \tilde{w}_k = 0$ or any $\tilde{w}_j < 0$, reject with `INVALID_WEIGHT_VECTOR`—never silently substitute defaults.)*

2. **Criterion Scaling Modes:**
   - **`ABSOLUTE_DOMAIN_0_100` (Default):** Uses $s_{i, j} = c_{i, j} \in [0, 100]$ directly, preserving absolute quality gaps even when $|\mathcal{P}| = 2$.
   - **`SHORTLIST_MIN_MAX` (Optional Contrast Mode):** For shortlist $\mathcal{P}$ ($|\mathcal{P}| \ge 2$), stretches observed spread:
     $$s_{i, j}^{\text{minmax}} = \begin{cases} 50.0 & \text{if } \max_{k \in \mathcal{P}} c_{k, j} = \min_{k \in \mathcal{P}} c_{k, j} \\ \frac{c_{i, j} - \min_{k \in \mathcal{P}} c_{k, j}}{\max_{k \in \mathcal{P}} c_{k, j} - \min_{k \in \mathcal{P}} c_{k, j}} \times 100 & \text{otherwise} \end{cases}$$

3. **Explicit Missing-Criterion Handling (Never Silent Zero!):**
   Let $\mathcal{O}_i = \{j : s_{i,j} \text{ is non-null}\}$ and $\mathcal{M}_i = \{1,\dots,5\} \setminus \mathcal{O}_i$. Require $\sum_{j \in \mathcal{O}_i} w_j \ge 0.50$; otherwise fail candidate as `INSUFFICIENT_CRITERIA_COVERAGE`.
   - **Policy 1 — `PROPORTIONAL_REWEIGHT_WITH_PENALTY` (Default):**
     Re-normalize observed weights $w'_{i, j} = \frac{w_j}{\sum_{k \in \mathcal{O}_i} w_k}$ and deduct an explicit uncertainty penalty ($\lambda_{\text{miss}} = 25.0$ points per unit of missing weight):
     $$U_i = \max\left(0.0,\; \left(\sum_{j \in \mathcal{O}_i} w'_{i,j} \cdot s_{i,j}\right) - 25.0 \cdot \sum_{k \in \mathcal{M}_i} w_k\right)$$
   - **Policy 2 — `CONSERVATIVE_FLOOR_25` (Optional Strict Mode):**
     Impute $s_{i, k} = 25.0$ for $k \in \mathcal{M}_i$, compute $\sum_{j=1}^{5} w_j s_{i,j}$, and list `imputed_criteria_list` explicitly in `fact_selection_evaluation`.

4. **Hard Eligibility Gate Flags:**
   If a candidate has `archived_flag = TRUE`, `deprecated_flag = TRUE`, or active `CRITICAL_EXPOSURE` (`MAL-*` or `CVSS >= 9.0`), set `eligibility_status = 'FAIL_CRITICAL_GATE'` (preventing automatic Top-1 recommendation while retaining score for trade-off visibility).

5. **Sensitivity Analysis (Scenario Matrix + One-at-a-Time + Analytic Crossover Threshold):**
   - **Scenario Matrix Stability:** Evaluate every candidate under all 5 presets (`BALANCED`, `SECURITY_FIRST`, `ADOPTION_FIRST`, `MAINTENANCE_FIRST`, `ENTERPRISE_COMPLIANCE`). Report `rank_min`, `rank_max`, `rank_spread = rank_max - rank_min`, and `preset_win_count`.
   - **One-at-a-Time (OAT) Weight Perturbation ($\pm \delta$, $\delta = 0.10$):**
     For each criterion $j \in \{1,\dots,5\}$ and perturbation $\Delta \in \{-0.10, +0.10\}$ ($2m = 10$ runs):
     $$w_j^{(\text{new})} = \text{clamp}(w_j + \Delta, 0.0, 1.0), \qquad w_{k \ne j}^{(\text{new})} = w_k \cdot \frac{1.0 - w_j^{(\text{new})}}{1.0 - w_j}$$
     Compute `oat_rank_stability_pct` $= \frac{\text{count}(\text{winner}_{\text{pert}} == \text{winner}_{\text{base}})}{10} \times 100$.
   - **Exact Analytic Crossover Weight ($w_j^*$):**
     For the base Rank-1 candidate $a$ and Rank-2 candidate $b$ (with complete criteria), let $\Delta_j = s_{a,j} - s_{b,j}$ and $\bar{\Delta}_{-j} = \sum_{k \ne j} \frac{w_k}{1 - w_j} (s_{a,k} - s_{b,k})$. Setting $U_a(w_j^*) = U_b(w_j^*)$ yields the exact linear tipping point:
     $$w_j^* = \frac{-\bar{\Delta}_{-j}}{\Delta_j - \bar{\Delta}_{-j}} \quad \text{valid when } \Delta_j \ne \bar{\Delta}_{-j} \;\land\; w_j^* \in [0, 1]$$
     *(Compatible with Excel `INDEX`/`MATCH` + `SUMIFS` Scenario Matrix evaluation per R5 `excel_feasibility_report.md`.)*

### 7.4 Biases, Interpretation Guidance & Validation Strategy
- **Known Biases:** (1) Linear additive WSM assumes partial compensability (e.g., high adoption can partially offset weaker simplicity)—mitigated by the **Hard Eligibility Gate** and Trade-Off Table. (2) `SHORTLIST_MIN_MAX` magnifies tiny absolute differences (`90` vs `88` becomes `100` vs `0`); therefore `ABSOLUTE_DOMAIN_0_100` is the default.
- **Validation Strategy:** (1) Assert $\sum w_j = 1.0 \pm 10^{-9}$ after normalization; (2) verify Rank-1 vs Rank-2 utilities are strictly equal ($|U_a(w_j^*) - U_b(w_j^*)| < 10^{-6}$) at every reported crossover threshold $w_j^*$; (3) verify missing-criterion penalty strictly reduces utility below `PROPORTIONAL_REWEIGHT` without penalty.

### 7.5 Hypothetical Worked Example (Engine 5)
> **Note:** All values below are **hypothetical** for illustration.

Suppose a team evaluates 3 peer backend frameworks (`Cand_A`, `Cand_B`, `Cand_C`) using raw user weights `(2, 2.5, 2.5, 1.5, 1.5)` $\rightarrow$ normalized automatically (`sum = 10.0`) to `BALANCED` `(0.20, 0.25, 0.25, 0.15, 0.15)`. `Cand_B` is on a brand-new release whose `deps.dev :dependencies` is `404` (`DECLARED_ONLY_FALLBACK`), so $C_4$ is `NULL` (`missing_weight = 0.15`):

#### Trade-Off Input Table (`ABSOLUTE_DOMAIN_0_100`)
| Candidate | $C_1$ Adoption | $C_2$ Health | $C_3$ Security | $C_4$ Simplicity | $C_5$ License | Eligibility |
|---|---:|---:|---:|---:|---:|---|
| `Cand_A` | `82.0` | `88.0` | `90.0` | `60.0` | `100.0` | `PASS` |
| `Cand_B` | `76.0` | `74.0` | `75.0` | `NULL` (`missing`) | `100.0` | `PASS` (`PARTIAL_DATA`) |
| `Cand_C` | `55.0` | `80.0` | `95.0` | `92.0` | `100.0` | `PASS` |

#### Step 1: `BALANCED` Utility Calculation
- **`Cand_A`:** $0.20(82) + 0.25(88) + 0.25(90) + 0.15(60) + 0.15(100) = 16.40 + 22.00 + 22.50 + 9.00 + 15.00 = \mathbf{84.90}$ (**Rank 1**)
- **`Cand_C`:** $0.20(55) + 0.25(80) + 0.25(95) + 0.15(92) + 0.15(100) = 11.00 + 20.00 + 23.75 + 13.80 + 15.00 = \mathbf{83.55}$ (**Rank 2**)
- **`Cand_B` (`PROPORTIONAL_REWEIGHT_WITH_PENALTY`):**
  Observed weights sum $= 1.00 - 0.15 = 0.85$. Reweighted sum $= \frac{0.20(76) + 0.25(74) + 0.25(75) + 0.15(100)}{0.85} = \frac{67.45}{0.85} = 79.35$.
  Uncertainty penalty $= 25.0 \times 0.15 = 3.75$.
  $$U_{\text{Cand\_B}} = 79.35 - 3.75 = \mathbf{75.60} \quad (\text{Rank 3})$$

#### Step 2: 4-Scenario Sensitivity Matrix
| Candidate | `BALANCED` | `SECURITY_FIRST` | `ADOPTION_FIRST` | `MAINTENANCE_FIRST` | Rank Range | `preset_win_count` |
|---|---:|---:|---:|---:|---|---:|
| `Cand_A` | **84.90 (#1)** | 85.80 (#2) | **84.00 (#1)** | **85.90 (#1)** | `#1 – #2` | `3 / 4` |
| `Cand_C` | 83.55 (#2) | **88.30 (#1)** | 74.20 (#3) | 82.45 (#2) | `#1 – #3` | `1 / 4` |
| `Cand_B` | 75.60 (#3) | 75.54 (#3) | 75.56 (#2) | 74.94 (#3) | `#2 – #3` | `0 / 4` |

#### Step 3: OAT ($\pm 0.10$) & Analytic Crossover Thresholds (`Cand_A` vs `Cand_C`)
- Across the `10` OAT perturbations on `BALANCED`, `Cand_A` wins **`8/10`** (`oat_rank_stability_pct = 80.0%`); `Cand_C` wins **`2/10`** (`w_1 - 0.10` and `w_4 + 0.10`):
  - **Adoption ($w_1$, base `0.20`):** $\Delta_1 = 27.0$, $\bar{\Delta}_{-1} = -5.0625 \implies w_1^* = \frac{5.0625}{27.0 + 5.0625} = \mathbf{15.79\%}$ (`Cand_C` overtakes `Cand_A` if Adoption weight drops below `15.79%`).
  - **Security ($w_3$, base `0.25`):** $\Delta_3 = -5.0$, $\bar{\Delta}_{-3} = +3.4667 \implies w_3^* = \frac{-3.4667}{-5.0 - 3.4667} = \mathbf{40.94\%}$ (`Cand_C` overtakes `Cand_A` if Security weight exceeds `40.94%`).
  - **Simplicity ($w_4$, base `0.15`):** $\Delta_4 = -32.0$, $\bar{\Delta}_{-4} = +7.2353 \implies w_4^* = \frac{-7.2353}{-32.0 - 7.2353} = \mathbf{18.44\%}$ (`Cand_C` overtakes `Cand_A` if Simplicity weight exceeds `18.44%`).

---

## 8. Operational Execution & Hardware-Bounded Contract

1. **DuckDB Execution Budget (8 GB Apple M3 & CI Runners):**
   - Every analytical SQL batch executes inside DuckDB configured with `SET memory_limit='1GB'; SET threads=4; SET preserve_insertion_order=false;`.
   - All five engines run over ZSTD-compressed Silver/Gold Parquet partitions (`hive_partitioning=true, union_by_name=true`). At 48 packages, daily Gold snapshots remain well under a few megabytes per year.
2. **MacBook-Off Public Read-Only Operation:**
   - GitHub Actions scheduled workflows (using ephemeral `GITHUB_TOKEN`, zero personal PATs) compute all five engines and publish static JSON UI marts (`< 25 MiB` per file) + pre-built `.xlsx` scenario workbooks (with LibreOffice headless formula validation) to Cloudflare Pages / GitHub Releases.
3. **Contract Versioning:**
   - Every Gold output row persists `scoring_model_version = "1.0.0"` and `pipeline_run_id` (`dim_ingestion_run`) so historical metric trajectories remain reproducible if formulas evolve in future `1.1.0+` releases.
