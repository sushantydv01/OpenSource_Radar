# OpenSource Radar — Phase 2: Formula-Driven Excel Analytics Specification

**Architecture Stream:** A5 — SQL, EDA & Excel Architecture Specialist  
**Date (UTC):** `2026-12-04`  
**Status:** Phase 2 Architecture & Technical Contract (Specification Only)  
**Target Generator:** `openpyxl` (`3.1.5`, pure-Python `py2.py3-none-any.whl`)  
**Target Recalculation & Verification Engine:** LibreOffice Calc `24.8+` (`soffice` headless + `python3-uno` `calculateAll()`) in Ubuntu GitHub Actions CI  
**Source Data:** DuckDB Gold & Silver Parquet Marts (`48` validated packages: `24 npm + 24 PyPI`)

---

## 1. Verified Library Boundaries & Explicit Architectural Decisions

### 1.1 `openpyxl 3.1.5` Capabilities & Constraints
Verified through official `openpyxl` documentation and Phase 1 feasibility testing:
1. **No Formula Calculation Engine:** `openpyxl` writes formulas strictly as literal strings starting with `=`. It **never** evaluates formulas or writes cached results. All formula cells saved by `openpyxl` have empty (`None`) cached values until opened and saved by Excel or LibreOffice Calc.
2. **The `data_only=True` & Previewer Trap:** Reading an un-evaluated `openpyxl` workbook with `load_workbook(..., data_only=True)` returns `None` for every formula cell; Apple QuickLook, GitHub/browser previewers, and `pandas.read_excel()` display blank or zero values when caches are missing. Furthermore, opening and re-saving a template with `openpyxl` clears cached values on modified cells.
3. **Standard Charts (`openpyxl.chart`) Supported:** `BarChart`, `LineChart`, and `ScatterChart` bound to explicit `openpyxl.chart.Reference` coordinate ranges serialize cleanly to OOXML and render in Microsoft Excel, LibreOffice Calc, and Google Sheets.

### 1.2 Explicit PivotTable & PivotChart Decision
- **DECISION: Native Excel PivotTables and PivotCharts SHALL NOT be generated programmatically via `openpyxl`.**
- **Evidence & Justification:** Official `openpyxl` (`3.1.x`) documentation explicitly confirms that `openpyxl` **has no creation API for PivotTables or PivotCharts**—it only provides read-preservation (`ws._pivots`) when modifying pre-built templates and cannot compute or populate `CacheDefinition` / `CacheSource` XML records from new data rows. Setting `pivot.cache.refreshOnLoad = True` defers calculation to an interactive desktop Excel open event, leaving headless/static downloads empty or stale.
- **Superior Deterministic Alternative Adopted:**
  1. Python + DuckDB populate **clean, typed, normalized 48-row tables** on `Ecosystem Health`, `Dependency Risk`, and `Data Quality` directly from Gold Parquet marts.
  2. Summary, benchmarking, selection, and sensitivity sheets compute all aggregations dynamically using **standard cross-sheet OOXML formulas** (`SUMIFS`, `AVERAGEIFS`, `COUNTIFS`, `INDEX`/`MATCH`, `PERCENTRANK.INC`, `SUMPRODUCT`).
  3. Visualizations use **standard `openpyxl.chart` charts** (`BarChart`, `ScatterChart`, `LineChart`) bound to deterministic formula summary ranges.
  4. Ubuntu CI executes **LibreOffice Calc headless UNO `calculateAll()`** to populate 100% of cached formula values prior to publishing the downloadable `.xlsx` artifact.

### 1.3 Cross-Engine Formula Compatibility Policy
- **Permitted Universal Functions:** `INDEX`, `MATCH`, `SUMIFS`, `AVERAGEIFS`, `COUNTIFS`, `PERCENTRANK.INC`, `IFERROR`, `SUMPRODUCT`, `SUM`, `AVERAGE`, `MEDIAN`, `RANK`, `COUNTIF`, `COUNTA`, `LARGE`, `SMALL`, `MIN`, `MAX`, `IF`, `AND`, `OR`, `ISNUMBER`, `ROUND`, `ABS`.
- **Prohibited Functions & Constructs:**
  - Unprefixed `XLOOKUP` (requires `_xlfn.XLOOKUP` in OOXML and LibreOffice `24.8+`; fails with `#NAME?` in LibreOffice `< 24.8` and Excel `< 2021`). All lookups use `INDEX`/`MATCH`.
  - Dynamic-array/spill functions (`FILTER`, `UNIQUE`, `SORT`, `XMATCH`) and `MAXIFS`/`MINIFS` (require `_xlfn.` and spill metadata not evaluated uniformly across engines).
  - Native Excel `<f t="dataTable">` elements (`DataTableFormula`) and Scenario Manager metadata (LibreOffice rewrites `<f t="dataTable">` into legacy `TABLE()` formulas, and `openpyxl` cannot evaluate them). All sensitivity modeling uses an explicit **formula-driven 2D Scenario Matrix**.
  - CSE array formulas (e.g., `{=MEDIAN(IF(...))}`) — avoided by sorting ecosystem blocks cleanly (`rows 11:34` npm, `rows 35:58` PyPI) and using direct range `MEDIAN(...)` alongside `AVERAGEIFS`/`COUNTIFS`.

---

## 2. Workbook Structure & Visual Styling Contract

### 2.1 Strictly 7 Sheets
| Order | Exact Sheet Tab Name | Primary Role | Freeze Pane | Tab Color (Hex) |
|---|---|---|---|---|
| 1 | `Executive Summary` | Portfolio KPIs, normalized npm vs PyPI comparison, Top-5 Healthiest/Riskiest, 2 charts | `A5` | `#1E3A8A` (Navy) |
| 2 | `Technology Benchmarking` | Interactive Category/Ecosystem/Pkg A vs Pkg B `INDEX`/`MATCH` head-to-head + scatter | `A10` | `#0F766E` (Teal) |
| 3 | `Ecosystem Health` | Ecosystem rollup KPIs + 48-row normalized Gold Health & Adoption table + unique rank tie-breakers | `D11` | `#15803D` (Green) |
| 4 | `Dependency Risk` | Risk-tier rollup matrix + 48-row normalized Gold Dependency & OSV cluster risk table | `D11` | `#B91C1C` (Crimson) |
| 5 | `Technology Selection Model` | Interactive Weight Preset selector, custom weights, `SUMPRODUCT` 48-pkg ranking | `D16` | `#6D28D9` (Indigo) |
| 6 | `Sensitivity Analysis` | 5-Preset matrix + explicit 2D `w_security × w_adoption` grid + 1D sweep `LineChart` | `B12` | `#B45309` (Amber) |
| 7 | `Data Quality` | Run lineage metadata, 8-source pass-rate rollup, 48-pkg freshness/`404` lag/OSV audit | `D16` | `#475569` (Slate) |

### 2.2 Cell Role Styling Contract
- **Editable User Input Cells (Dropdowns / Weight Overrides):** Font `#003399` (bold blue), Fill `#FFF9DB` (soft yellow), thin `#D97706` border.
- **DuckDB-Populated Gold/Silver Data Cells:** Font `#111827` (dark charcoal), alternating row fills `#FFFFFF` / `#F8FAFC`.
- **Formula Output Cells:** Font `#064E3B` (dark emerald) for calculated KPIs/ranks or `#111827` for table formula columns; explicit `num_format` (`#,##0`, `0.00`, `0.0%`, `yyyy-mm-dd`).
- **Headers & Banners:** Font `#FFFFFF` bold (`Calibri` 10pt/11pt/14pt), Fill `#1E293B` (primary table headers) or `#0F172A` (sheet title bar).

---

## 3. Global Named Ranges & Data Validation Dropdowns

### 3.1 Named Ranges (`wb.defined_names`)
| Named Range | Refers To | Purpose |
|---|---|---|
| `BenchCategory` | `'Technology Benchmarking'!$C$5` | Selected technology category filter (`All Categories` or specific) |
| `BenchEcosystem` | `'Technology Benchmarking'!$C$6` | Selected ecosystem filter (`ALL`, `npm`, `pypi`) |
| `PkgA_Select` | `'Technology Benchmarking'!$C$7` | Package A selector for head-to-head comparison |
| `PkgB_Select` | `'Technology Benchmarking'!$E$7` | Package B selector for head-to-head comparison |
| `SelectedPreset` | `'Technology Selection Model'!$C$5` | Selected scenario preset (`BALANCED`..`CUSTOM`) |
| `ActiveWeights` | `'Technology Selection Model'!$F$14:$J$14` | Active 5-element normalized weight vector |
| `FocusPkg_Select` | `'Sensitivity Analysis'!$C$5` | Primary package under sensitivity stress-test |
| `BaselinePkg_Select` | `'Sensitivity Analysis'!$C$6` | Comparison baseline package for score-delta grid |
| `Health_PkgKeys` | `'Ecosystem Health'!$A$11:$A$58` | 48 canonical `package_key` values |
| `Health_PkgNames` | `'Ecosystem Health'!$C$11:$C$58` | 48 canonical `package_name` values |
| `Risk_PkgKeys` | `'Dependency Risk'!$A$11:$A$58` | 48 canonical `package_key` values (row-aligned 1:1) |

### 3.2 Data Validation Dropdowns (`openpyxl.worksheet.datavalidation.DataValidation`)
| Sheet | Target Cell(s) | `type` | `formula1` Source | Validation Behavior |
|---|---|---|---|---|
| `Technology Benchmarking` | `C5` | `list` | `'Technology Benchmarking'!$Z$5:$Z$23` | `All Categories` + distinct `dim_technology_category` names |
| `Technology Benchmarking` | `C6` | `list` | `"ALL,npm,pypi"` | Ecosystem filter selector |
| `Technology Benchmarking` | `C7`, `E7` | `list` | `'Ecosystem Health'!$C$11:$C$58` | Package A and Package B selectors (48 active packages) |
| `Technology Selection Model` | `C5` | `list` | `"BALANCED,SECURITY_FIRST,ADOPTION_FIRST,MAINTENANCE_FIRST,ENTERPRISE_COMPLIANCE,CUSTOM"` | Weight preset selector |
| `Sensitivity Analysis` | `C5`, `C6` | `list` | `'Ecosystem Health'!$C$11:$C$58` | Focus Package & Baseline Package selectors |

*(Note: Dropdown list strings containing >255 chars or dynamic sheet refs use range-based `formula1` pointing to explicit sheet cells, avoiding Excel's 255-character inline list limit.)*

---

## 4. Sheet-by-Sheet Detailed Design & Exact Formulas

### 4.1 Sheet 3: `Ecosystem Health` (Normalized Gold Health & Adoption Mart)
**Layout Map:**
- `A1:W2`: Sheet Banner + Lineage (`B2` = `snapshot_date`, `D2` = `run_id`, `F2` = `"Caveat: npm 18mo vs PyPI 180d downloads; 10/24 npm monorepos share repo metrics"`).
- `A4:H7`: **Formula-Driven Ecosystem Rollup Summary**
  - Row `4` Headers: `Ecosystem`, `Active Packages`, `Median Health Score`, `Avg Health Score`, `Avg Completeness %`, `Healthy Count (>=75)`, `At-Risk/Critical (<50)`, `Monorepo Packages`
  - Row `5` (`npm`, referencing rows `11:34`):
    - `A5`: `"npm"`
    - `B5`: `=COUNTIFS($B$11:$B$58, A5)`
    - `C5`: `=MEDIAN($R$11:$R$34)`
    - `D5`: `=AVERAGEIFS($R$11:$R$58, $B$11:$B$58, A5)`
    - `E5`: `=AVERAGEIFS($W$11:$W$58, $B$11:$B$58, A5)`
    - `F5`: `=COUNTIFS($B$11:$B$58, A5, $T$11:$T$58, "HEALTHY")`
    - `G5`: `=COUNTIFS($B$11:$B$58, A5, $R$11:$R$58, "<50")`
    - `H5`: `=COUNTIFS($B$11:$B$58, A5, $H$11:$H$58, TRUE)`
  - Row `6` (`pypi`, referencing rows `35:58`): Same formulas with `A6 = "pypi"` and `C6 = MEDIAN($R$35:$R$58)`.
  - Row `7` (`Portfolio Total`): `B7 = SUM(B5:B6)`, `C7 = MEDIAN(R11:R58)`, `D7 = AVERAGE(R11:R58)`, `E7 = AVERAGE(W11:W58)`, `F7 = SUM(F5:F6)`, `G7 = SUM(G5:G6)`, `H7 = SUM(H5:H6)`.
- `A10:X58`: **48-Row Normalized Health & Adoption Table** (`11:34` = 24 npm sorted by `package_name`; `35:58` = 24 PyPI sorted by `package_name`):

| Col | Column Name | Source / Formula (Row 11 Example) | Type / Format |
|---|---|---|---|
| `A` | `package_key` | DuckDB Gold (`dim_package.package_key`, e.g. `npm:@angular/core`) | Text |
| `B` | `ecosystem_code` | DuckDB Gold (`npm` \| `pypi`) | Text |
| `C` | `package_name` | DuckDB Gold (`dim_package.package_name`) | Text |
| `D` | `category_name` | DuckDB Gold (`dim_technology_category`) | Text |
| `E` | `benchmark_group_name` | DuckDB Gold (`dim_benchmark_group`) | Text |
| `F` | `latest_version` | DuckDB Gold (`fact_package_snapshot`) | Text |
| `G` | `github_owner_repo` | DuckDB Gold (`dim_repository`) | Text |
| `H` | `monorepo_shared_flag` | DuckDB Gold (`BOOLEAN`) | Bool |
| `I` | `downloads_30d_rolling` | DuckDB Gold (`fact_adoption_metrics_daily`) | `#,##0` |
| `J` | `stars_count` | DuckDB Gold (`fact_repository_snapshot`) | `#,##0` |
| `K` | `releases_last_90d` | DuckDB Gold (`fact_package_snapshot`) | `#,##0` |
| `L` | `days_since_last_release` | DuckDB Gold (`fact_package_snapshot`) | `#,##0` |
| `M` | `top_contributor_commit_share` | DuckDB Gold (`fact_repository_snapshot`) | `0.0%` |
| `N` | `openssf_scorecard_overall` | DuckDB Gold (nullable; blank if missing) | `0.0` |
| `O` | `maintenance_score` | DuckDB Gold (`0..100`) | `0.00` |
| `P` | `community_momentum_score` | DuckDB Gold (`0..100`) | `0.00` |
| `Q` | `bus_factor_score` | DuckDB Gold (`0..100`) | `0.00` |
| `R` | `ecosystem_health_score` | `=ROUND(IF(ISNUMBER(N11), 0.35*O11+0.25*P11+0.20*Q11+0.20*(N11*10), (0.35*O11+0.25*P11+0.20*Q11)/0.80), 2)` | `0.00` |
| `S` | `ecosystem_percentile_rank` | `=ROUND(IF(B11="npm", PERCENTRANK.INC($R$11:$R$34, R11), PERCENTRANK.INC($R$35:$R$58, R11))*100, 1)` | `0.0` |
| `T` | `health_tier` | `=IF(R11>=75,"HEALTHY",IF(R11>=50,"MODERATE",IF(R11>=30,"AT_RISK","CRITICAL")))` | Text |
| `U` | `adoption_percentile_in_eco` | `=ROUND(IF(B11="npm", PERCENTRANK.INC($I$11:$I$34, I11), PERCENTRANK.INC($I$35:$I$58, I11))*100, 1)` | `0.0` |
| `V` | `stars_percentile_in_eco` | `=ROUND(IF(B11="npm", PERCENTRANK.INC($J$11:$J$34, J11), PERCENTRANK.INC($J$35:$J$58, J11))*100, 1)` | `0.0` |
| `W` | `data_completeness_pct` | DuckDB Gold (`0.0..1.0`) | `0.0%` |
| `X` | `unique_health_rank` | `=COUNTIF($R$11:$R$58, ">"&R11)+COUNTIF($R$11:R11, R11)` *(Tie-broken 1..48)* | `0` |

**Conditional Formatting (`Ecosystem Health`):**
- `R11:R58`: 3-Color Scale (`min=20` `#FCA5A5`, `mid=60` `#FDE68A`, `max=90` `#86EFAC`).
- `T11:T58`: `CellIsRule(equal)`: `"HEALTHY"` (`#DCFCE7`/`#166534`), `"MODERATE"` (`#FEF9C3`/`#854D0E`), `"AT_RISK"` (`#FFEDD5`/`#9A3412`), `"CRITICAL"` (`#FEE2E2`/`#991B1B`).
- `M11:M58`: `CellIsRule(greaterThanOrEqual, 0.70)` -> `#FEE2E2` fill (bus-factor warning).

---

### 4.2 Sheet 4: `Dependency Risk` (Normalized Gold Dependency & OSV Risk Mart)
**Layout Map:**
- `A1:V2`: Sheet Banner + Policy Notice (`"OSV alias-deduped clusters; UNKNOWN severity never coerced to 0; deps.dev 404 lag tracked explicitly"`).
- `A4:G9`: **Formula-Driven Risk Tier Summary Matrix**
  - Row `4` Headers: `Risk Tier`, `npm Count`, `PyPI Count`, `Total Packages`, `% of Portfolio`, `Avg Composite Risk`, `Total Active Latest Vuln Clusters`
  - Rows `5:8` (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`):
    - `B5`: `=COUNTIFS($B$11:$B$58, "npm", $U$11:$U$58, A5)`
    - `C5`: `=COUNTIFS($B$11:$B$58, "pypi", $U$11:$U$58, A5)`
    - `D5`: `=B5+C5`
    - `E5`: `=IFERROR(D5/$D$9, 0)`
    - `F5`: `=IFERROR(AVERAGEIFS($T$11:$T$58, $U$11:$U$58, A5), 0)`
    - `G5`: `=SUMIFS($I$11:$I$58, $U$11:$U$58, A5)`
  - Row `9`: `Total` row (`SUM` totals, `AVERAGE` composite risk).
- `A10:V58`: **48-Row Normalized Risk Table** (aligned 1:1 on `package_key` with `Ecosystem Health` rows `11:58`):

| Col | Column Name | Source / Formula (Row 11 Example) | Format |
|---|---|---|---|
| `A`–`D` | `package_key`, `ecosystem_code`, `package_name`, `latest_version` | DuckDB Gold (1:1 aligned) | Text |
| `E` | `resolution_status` | DuckDB Gold (`RESOLVED_EXACT` \| `RESOLVED_PRIOR_VERSION` \| `DECLARED_ONLY_FALLBACK` \| `UNAVAILABLE`) | Text |
| `F` | `direct_dep_count` | DuckDB Silver (`fact_dependency_graph_snapshot`) | `#,##0` |
| `G` | `transitive_dep_count_d2` | DuckDB Silver (`fact_dependency_graph_snapshot`) | `#,##0` |
| `H` | `amplification_ratio` | `=IFERROR(ROUND(G11/F11, 2), 0)` | `0.00` |
| `I` | `active_vuln_clusters_latest` | DuckDB Gold (Dimension A alias-deduped count) | `#,##0` |
| `J` | `critical_high_clusters_latest` | DuckDB Gold | `#,##0` |
| `K` | `unknown_severity_clusters_latest` | DuckDB Gold (`UNKNOWN` never `0` risk) | `#,##0` |
| `L` | `has_malicious_advisory` | DuckDB Gold (`MAL-*` boolean) | Bool |
| `M` | `max_cvss_latest` | DuckDB Gold (blank if none) | `0.0` |
| `N` | `min_safe_upgrade_version` | DuckDB Gold (`NONE`, version string, or `NO_FIX_PUBLISHED_YET`) | Text |
| `O` | `transitive_vuln_exposure_count` | DuckDB Gold (depth `<= 2` indirect vuln clusters) | `#,##0` |
| `P` | `security_risk_subscore` | DuckDB Gold (`0..100`) | `0.00` |
| `Q` | `maintenance_risk_subscore` | `=ROUND(100 - INDEX('Ecosystem Health'!$O$11:$O$58, MATCH(A11, 'Ecosystem Health'!$A$11:$A$58, 0)), 2)` *(diagnostic)* | `0.00` |
| `R` | `dependency_blast_subscore` | DuckDB Gold (`0..100`) | `0.00` |
| `S` | `license_risk_subscore` | DuckDB Gold (`0` permissive, `40` weak-copyleft, `50` unknown, `85` strong-copyleft) | `0.00` |
| `T` | `composite_risk_score` | `=ROUND(IF(OR(L11=TRUE, M11>=9.0), MAX(80, 0.55*P11 + 0.30*R11 + 0.15*S11), 0.55*P11 + 0.30*R11 + 0.15*S11), 2)` *(matches Engine 3)* | `0.00` |
| `U` | `risk_tier` | `=IF(OR(L11=TRUE, T11>=75), "CRITICAL", IF(T11>=50, "HIGH", IF(T11>=25, "MEDIUM", "LOW")))` | Text |
| `V` | `unique_risk_rank` | `=COUNTIF($T$11:$T$58, ">"&T11)+COUNTIF($T$11:T11, T11)` *(Tie-broken 1..48)* | `0` |

**Chart on `Dependency Risk` (`I3:P9` or `H10` sidebar / below `A60`):**
- `BarChart` (`type="col"`, `grouping="stacked"`): Risk Subscore Breakdown (`security_risk_subscore`, `dependency_blast_subscore`, `maintenance_risk_subscore`) for Top-10 riskiest packages or Risk Tier Counts (`A4:C8`).

**Conditional Formatting (`Dependency Risk`):**
- `U11:U58`: `"CRITICAL"` (`#FEE2E2`/`#991B1B`), `"HIGH"` (`#FFEDD5`/`#9A3412`), `"MEDIUM"` (`#FEF9C3`/`#854D0E`), `"LOW"` (`#DCFCE7`/`#166534`).
- `E11:E58`: `CellIsRule(notEqual, '"RESOLVED_EXACT"')` -> `#FEF3C7` fill (highlights `RESOLVED_PRIOR_VERSION` / `DECLARED_ONLY_FALLBACK` lag explicitly).
- `K11:K58`: `CellIsRule(greaterThan, 0)` -> `#FDE68A` fill (flags `UNKNOWN` severity clusters).

---

### 4.3 Sheet 2: `Technology Benchmarking`
**Layout Map:**
- `A1:J3`: Title Banner + Normalized Comparison Caveat.
- **Interactive Control Panel (`A5:F7`):**
  - `B5`: `"Category Filter:"` | `C5` (`BenchCategory`, Input dropdown: `"All Categories"`).
  - `B6`: `"Ecosystem Filter:"` | `C6` (`BenchEcosystem`, Input dropdown: `"ALL"`).
  - `B7`: `"Package A:"` | `C7` (`PkgA_Select`, Input dropdown, default `"fastapi"`) | `D7`: `"Package B:"` | `E7` (`PkgB_Select`, Input dropdown, default `"express"`).
- **Head-to-Head Package A vs. Package B Table (`A10:F23`):**
  - Row `10` Headers: `Metric`, `Package A Value`, `Package B Value`, `Delta (A - B)`, `Favorable Signal`, `Benchmark Note`
  - Key Formula Rows (example for Row `11`–`23`):
    - `Ecosystem`: `B11 = =IFERROR(INDEX('Ecosystem Health'!$B$11:$B$58, MATCH($C$7, 'Ecosystem Health'!$C$11:$C$58, 0)), "")` (and `C11` for `$E$7`).
    - `Category`: `INDEX('Ecosystem Health'!$D$11:$D$58, MATCH($C$7, 'Ecosystem Health'!$C$11:$C$58, 0))`
    - `30d Downloads (Raw)`: `INDEX('Ecosystem Health'!$I$11:$I$58, MATCH(...))` — `F15 = =IF(B11<>C11, "CROSS-ECO: USE PERCENTILE", "SAME ECO")`
    - `Within-Eco Adoption %ile`: `INDEX('Ecosystem Health'!$U$11:$U$58, MATCH(...))` | `D16 = =B16-C16` | `E16 = =IF(B16>C16, $C$7, $E$7)`
    - `Ecosystem Health Score`: `INDEX('Ecosystem Health'!$R$11:$R$58, MATCH(...))` | `D18 = =B18-C18` | `E18 = =IF(B18>C18, $C$7, $E$7)`
    - `Direct Deps / Transitive (d<=2)`: `INDEX('Dependency Risk'!$F$11:$F$58, MATCH($C$7, 'Dependency Risk'!$C$11:$C$58, 0))`
    - `Active Latest Vuln Clusters`: `INDEX('Dependency Risk'!$I$11:$I$58, MATCH(...))` | `E21 = =IF(B21<C21, $C$7, IF(C21<B21, $E$7, "TIE"))`
    - `Composite Risk Score (Lower=Better)`: `INDEX('Dependency Risk'!$T$11:$T$58, MATCH(...))` | `D22 = =B22-C22` | `E22 = =IF(B22<C22, $C$7, $E$7)`
- **Filtered Category Scorecard (`A26:J74`, 48 rows):**
  - Column `J` computes `Matches_Filter = =AND(OR($C$5="All Categories", D27=$C$5), OR($C$6="ALL", B27=$C$6))` using `IF`/`AND`/`OR`.
  - Columns `E:I` pull `Adoption %ile`, `Stars %ile`, `Health Score`, `Composite Risk`, and `Net Benchmark Score` (`=ROUND(0.5*G27 + 0.5*(100-H27), 2)`).
  - Conditional formatting dims rows where `J27=FALSE` (`#94A3B8` light gray text) so filtering works visually in every spreadsheet engine without dynamic `FILTER()` spills!
- **Embedded Charts (`H10:O24`):**
  - `BarChart` comparing `Package A` vs `Package B` on `Within-Eco Adoption %ile`, `Stars %ile`, `Health Score`, and `Safety Score (100 - Risk)` (`A16:C19` or dedicated `G10:I14` chart range).

---

### 4.4 Sheet 5: `Technology Selection Model`
**Layout Map:**
- `A1:M3`: Title Banner (`"Deterministic Multi-Criteria Decision Analysis (MCDA) — Zero AI/LLM"`).
- **Control & Weighting Panel (`A5:M12`):**
  - `B5`: `"Active Scenario Preset:"` | `C5` (`SelectedPreset`, Input dropdown, default `"BALANCED"`).
  - `H5:M10`: Canonical Preset Table (from `dim_selection_scenario`, ordered `(Security, Maintenance, Adoption, Dependency Simplicity, License)`):
    - `BALANCED`: `(0.25, 0.25, 0.20, 0.15, 0.15)`
    - `SECURITY_FIRST`: `(0.40, 0.20, 0.10, 0.15, 0.15)`
    - `ADOPTION_FIRST`: `(0.15, 0.20, 0.45, 0.10, 0.10)`
    - `MAINTENANCE_FIRST`: `(0.20, 0.45, 0.15, 0.10, 0.10)`
    - `ENTERPRISE_COMPLIANCE`: `(0.35, 0.20, 0.10, 0.15, 0.20)`
  - `B7:E12`: Criteria Weight Table (`Security`, `Maintenance`, `Adoption`, `Dependency Simplicity`, `License Compliance`):
    - `C7:C11`: **Custom Input Weights** (yellow input cells, default `0.25, 0.25, 0.20, 0.15, 0.15`).
    - `D7` (Active Security Weight): `=IF($C$5="CUSTOM", C7, INDEX($I$6:$I$10, MATCH($C$5, $H$6:$H$10, 0)))`
    - `D8`..`D11`: Same `INDEX`/`MATCH` into `$J$6:$J$10` .. `$M$6:$M$10`.
    - `D12` (Total Weight): `=SUM(D7:D11)` | `E12`: `=IF(ABS(D12-1)<0.000001, "VALID (100%)", "INVALID: WEIGHTS MUST SUM TO 1.0")`
- **Active Weight Vector Strip (`F14:J14`):** `F14 = =D7`, `G14 = =D8`, `H14 = =D9`, `I14 = =D10`, `J14 = =D11` (so `SUMPRODUCT` runs cleanly without `TRANSPOSE` array formulas).
- **48-Package MCDA Scoring Table (`A15:N63`, rows `16:63`):**
  - `A`: `package_key`, `B`: `ecosystem_code`, `C`: `package_name`, `D`: `benchmark_group_name`, `E`: `license_normalized`
  - `F` (`Security 0-100`): `=ROUND(100 - INDEX('Dependency Risk'!$P$11:$P$58, MATCH(A16, 'Dependency Risk'!$A$11:$A$58, 0)), 2)`
  - `G` (`Maintenance 0-100`): `=INDEX('Ecosystem Health'!$O$11:$O$58, MATCH(A16, 'Ecosystem Health'!$A$11:$A$58, 0))`
  - `H` (`Adoption 0-100`): `=INDEX('Ecosystem Health'!$U$11:$U$58, MATCH(A16, 'Ecosystem Health'!$A$11:$A$58, 0))`
  - `I` (`Dependency Simplicity 0-100`): `=ROUND(100 - INDEX('Dependency Risk'!$R$11:$R$58, MATCH(A16, 'Dependency Risk'!$A$11:$A$58, 0)), 2)`
  - `J` (`License Score 0-100`): `=ROUND(100 - INDEX('Dependency Risk'!$S$11:$S$58, MATCH(A16, 'Dependency Risk'!$A$11:$A$58, 0)), 2)` (`100` permissive, `60` weak-copyleft, `50` unknown, `15` strong-copyleft)
  - `K` (`Weighted Total Score`): `=IF(ABS($D$12-1)<0.000001, ROUND(SUMPRODUCT(F16:J16, $F$14:$J$14), 2), "ERR_WT")`
  - `L` (`Overall Rank`): `=IF(ISNUMBER(K16), RANK(K16, $K$16:$K$63), "")`
  - `M` (`Rank in Benchmark Group`): `=IF(ISNUMBER(K16), COUNTIFS($D$16:$D$63, D16, $K$16:$K$63, ">"&K16)+1, "")`
  - `N` (`Top Group Pick`): `=IF(M16=1, "RECOMMENDED", "")`

---

### 4.5 Sheet 6: `Sensitivity Analysis` (Explicit Formula-Driven Matrix)
**Zero `<f t="dataTable">` elements.** All cells evaluate deterministically in Excel, LibreOffice, and Google Sheets.

**Layout Map:**
- `A1:Q3`: Banner (`"Formula-Driven Weight Sensitivity & Rank-Stability Matrix"`).
- **Focus & Baseline Controls (`A5:F9`):**
  - `C5` (`FocusPkg_Select`, Input dropdown, e.g. `"fastapi"`).
  - `C6` (`BaselinePkg_Select`, Input dropdown, e.g. `"django"`).
  - `C7`: `Fixed Residual Ratio — Maintenance` (`0.50`), `C8`: `Dependency` (`0.375`), `C9`: `License` (`0.125`) — summing to `1.000` of `(1 - w_sec - w_adopt)`.
- **Table 1: 5-Preset Score & Rank Comparison (`A11:H18`):**
  - Compares `FocusPkg` vs `BaselinePkg` across all 5 presets (`BALANCED`, `SECURITY_FIRST`, `ADOPTION_FIRST`, `MAINTENANCE_FIRST`, `ENTERPRISE_COMPLIANCE`) using explicit `SUMPRODUCT` referencing `'Technology Selection Model'!$F$16:$J$63` via `INDEX`/`MATCH`.
- **Table 2: Explicit 2D Weight Sensitivity Grid (`w_security × w_adoption`) (`A21:K33`):**
  - `A23:A33`: `w_security` values `{0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55}`
  - `B22:J22`: `w_adoption` values `{0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45}`
  - Each grid cell `(r, c)` (e.g., `B23`) computes `Score(FocusPkg) - Score(BaselinePkg)` directly:
    ```excel
    =IF($A23 + B$22 > 0.95, "N/A",
      ROUND(
        (
          $A23 * INDEX('Technology Selection Model'!$F$16:$F$63, MATCH($C$5, 'Technology Selection Model'!$C$16:$C$63, 0))
          + B$22 * INDEX('Technology Selection Model'!$H$16:$H$63, MATCH($C$5, 'Technology Selection Model'!$C$16:$C$63, 0))
          + (1 - $A23 - B$22) * (
              $C$7 * INDEX('Technology Selection Model'!$G$16:$G$63, MATCH($C$5, 'Technology Selection Model'!$C$16:$C$63, 0))
              + $C$8 * INDEX('Technology Selection Model'!$I$16:$I$63, MATCH($C$5, 'Technology Selection Model'!$C$16:$C$63, 0))
              + $C$9 * INDEX('Technology Selection Model'!$J$16:$J$63, MATCH($C$5, 'Technology Selection Model'!$C$16:$C$63, 0))
            )
        ) - (
          $A23 * INDEX('Technology Selection Model'!$F$16:$F$63, MATCH($C$6, 'Technology Selection Model'!$C$16:$C$63, 0))
          + B$22 * INDEX('Technology Selection Model'!$H$16:$H$63, MATCH($C$6, 'Technology Selection Model'!$C$16:$C$63, 0))
          + (1 - $A23 - B$22) * (
              $C$7 * INDEX('Technology Selection Model'!$G$16:$G$63, MATCH($C$6, 'Technology Selection Model'!$C$16:$C$63, 0))
              + $C$8 * INDEX('Technology Selection Model'!$I$16:$I$63, MATCH($C$6, 'Technology Selection Model'!$C$16:$C$63, 0))
              + $C$9 * INDEX('Technology Selection Model'!$J$16:$J$63, MATCH($C$6, 'Technology Selection Model'!$C$16:$C$63, 0))
            )
        ),
        2
      )
    )
    ```
  - **Conditional Formatting (`B23:J33`):** Diverging 3-Color Scale (`< 0` `#FCA5A5` Baseline leads, `0` `#FFFFFF` crossover, `> 0` `#86EFAC` Focus leads).
- **Table 3: 1D Security Weight Sweep (`M21:Q34`) + `LineChart` (`M5:T19`):**
  - Sweeps `w_security` from `0%` to `60%` (`M23:M35`), outputting `Focus Score` (`N`), `Baseline Score` (`O`), and `Delta` (`P`), rendered via `openpyxl.chart.LineChart` to visualize exact crossover thresholds.

---

### 4.6 Sheet 7: `Data Quality`
**Layout Map:**
- `A1:K3`: Title Banner (`"Pipeline Lineage, Source Completeness & Phase 1 Caveat Audit"`).
- **Lineage & Run Metadata (`A5:D11`):** `pipeline_run_id`, `snapshot_date`, `schema_version`, `code_git_sha`, `github_rate_limit_remaining`, `active_packages_verified` (`=COUNTA('Ecosystem Health'!C11:C58)`), `excluded_controls_audited` (`"3 (npm:angular, npm:nestjs, pypi:pytorch)"`).
- **8-Source DQ Check Rollup (`F5:K13`):** Sources `github_rest`, `deps_dev_v3`, `osv_v1`, `npm_registry`, `npm_downloads`, `pypi_json`, `pypi_simple`, `pypistats` with `PASS`/`WARN`/`FAIL` counts and `Pass Rate %`.
- **48-Package Data Quality & Caveat Register (`A16:K64`):**
  - `A`–`C`: `package_key`, `ecosystem_code`, `package_name`
  - `D`: `freshness_state` (`FRESH` | `STALE` | `MISSING`)
  - `E`: `carried_forward_count` (`#,##0`)
  - `F`: `repo_http_status` (`200` | `304` | `403` | `-1` if unverified)
  - `G`: `deps_dev_resolution_status` (`=INDEX('Dependency Risk'!$E$11:$E$58, MATCH(A17, 'Dependency Risk'!$A$11:$A$58, 0))`)
  - `H`: `osv_raw_vs_cluster_ratio` (`0.00x`, tracking `2.00x` PyPI deduplication)
  - `I`: `unknown_severity_clusters` (`=INDEX('Dependency Risk'!$K$11:$K$58, MATCH(A17, 'Dependency Risk'!$A$11:$A$58, 0))`)
  - `J`: `outlier_flag` (`PRERELEASE_TAGGED_LATEST`, `HIGH_RELEASE_BLOAT_OUTLIER`, `HIGH_YANK_OUTLIER`, `NORMAL`)
  - `K`: `dq_overall_status` (`=IF(OR(D17="MISSING", F17=403, F17=-1), "FAIL", IF(OR(D17="STALE", G17<>"RESOLVED_EXACT", I17>0, J17<>"NORMAL"), "WARN", "PASS"))`)

**Conditional Formatting (`Data Quality`):**
- `K17:K64`: `"PASS"` (`#DCFCE7`/`#166534`), `"WARN"` (`#FEF9C3`/`#854D0E`), `"FAIL"` (`#FEE2E2`/`#991B1B`).

---

### 4.7 Sheet 1: `Executive Summary`
**Layout Map (All metrics driven by formulas referencing Sheets 2–7; zero naive raw download sums):**
- `A1:M3`: Banner + Snapshot Timestamp (`='Data Quality'!B6`) + Scope (`"48 Validated Packages (24 npm, 24 PyPI) | Zero AI/LLM"`).
- **Portfolio KPI Cards (`A5:L7`):**
  - `B6` (`Active Universe`): `=COUNTA('Ecosystem Health'!C11:C58)` (`48`)
  - `D6` (`Portfolio Avg Health`): `=ROUND('Ecosystem Health'!D7, 2)`
  - `F6` (`Active Latest Vuln Clusters`): `=SUM('Dependency Risk'!I11:I58)`
  - `H6` (`High/Critical Risk Pkgs`): `=COUNTIFS('Dependency Risk'!U11:U58,"HIGH")+COUNTIFS('Dependency Risk'!U11:U58,"CRITICAL")`
  - `J6` (`deps.dev 404 Lag Pkgs`): `=COUNTIFS('Dependency Risk'!E11:E58,"<>RESOLVED_EXACT")`
  - `L6` (`DQ Pass + Warn Rate %`): `=ROUND((COUNTIFS('Data Quality'!K17:K64,"PASS")+COUNTIFS('Data Quality'!K17:K64,"WARN"))/COUNTA('Data Quality'!K17:K64), 4)`
- **Normalized Ecosystem Comparison (`A10:H13`):** Pulls directly from `'Ecosystem Health'!A4:H7` and `'Dependency Risk'!A4:G9` (Median Health, Avg Health, High/Critical Risk Count, Monorepo Count, Download Window Caveat `"18 months (npm) vs 180 days (pypistats)"`).
- **Top-5 Healthiest Packages (`A16:F21`)** via tie-broken `unique_health_rank` (`'Ecosystem Health'!X11:X58`):
  - Row `17` (`Rank 1`): `A17 = 1`, `B17 = =INDEX('Ecosystem Health'!$B$11:$B$58, MATCH(A17, 'Ecosystem Health'!$X$11:$X$58, 0))`, `C17` (`package_name`), `D17` (`category`), `E17` (`ecosystem_health_score`), `F17` (`adoption_percentile_in_eco`).
- **Top-5 Riskiest Packages (`H16:M21`)** via tie-broken `unique_risk_rank` (`'Dependency Risk'!V11:V58`):
  - Row `17` (`Rank 1`): `H17 = 1`, `I17` (`ecosystem`), `J17` (`package_name`), `K17` (`composite_risk_score`), `L17` (`active_vuln_clusters_latest`), `M17` (`risk_tier`).
- **Two Embedded `openpyxl.chart` Visuals (`A24:F39` and `H24:M39`):**
  1. `BarChart` (`A24`): Risk Tier Distribution (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) comparing `npm` vs `PyPI` (`Reference('Dependency Risk', min_col=1, max_col=3, min_row=4, max_row=8)`).
  2. `ScatterChart` (`H24`): Ecosystem Health Score (`x = 'Ecosystem Health'!R11:R58`) vs Composite Risk Score (`y = 'Dependency Risk'!T11:T58`) across all 48 packages, illustrating the 4 risk/health quadrants.

---

## 5. Headless LibreOffice Calc 24.8+ Recalculation & CI Pipeline

Because `soffice`/`libreoffice` is not installed on the local 8 GB Apple M3 baseline, workbook generation and cached-value population follow a **2-stage local + CI architecture**:

### 5.1 Stage 1 — Pure-Python Deterministic Build & Static Formula Audit (Runs Everywhere: MacBook + CI)
1. DuckDB (`memory_limit='1GB'`, `threads=4`) exports normalized Gold/Silver DataFrames/Arrow tables for the target `snapshot_date`.
2. `openpyxl 3.1.5` builds the 7-sheet `.xlsx` workbook, applying named ranges, data validations, conditional formatting, charts, and explicit formula strings.
3. **Pre-Flight Static Formula Audit (Pure Python):**
   - Scan every formula cell in all 7 sheets: assert leading `=`, balanced parentheses, zero banned functions (`XLOOKUP`, `FILTER`, `UNIQUE`, `SORT`, `MAXIFS`, `MINIFS`), zero `<f t="dataTable">` elements, and zero literal `#REF!`/`#NAME?`/`#VALUE!`.

### 5.2 Stage 2 — LibreOffice Calc 24.8+ Headless UNO Recalculation (Ubuntu GitHub Actions CI)
In `.github/workflows/` on `ubuntu-latest` (`libreoffice-calc` + `python3-uno` installed via `apt`):
1. Launch LibreOffice listener cleanly:
   ```bash
   soffice --headless --nologo --nofirststartwizard \
     --accept="socket,host=127.0.0.1,port=8100;urp;" &
   ```
2. Connect via `python3-uno`, open the raw `openpyxl` artifact, invoke **`document.calculateAll()`** synchronously (evaluating the entire cross-sheet dependency tree including `SUMIFS`, `AVERAGEIFS`, `COUNTIFS`, `INDEX`/`MATCH`, `PERCENTRANK.INC`, `SUMPRODUCT`), and save via `storeToURL(..., FilterName="Calc MS Excel 2007 XML")`.
3. Dispose the document cleanly and terminate the `soffice` socket listener before proceeding to reconciliation tests.

*(Note: Pure CLI `soffice --headless --convert-to xlsx` is avoided as the primary recalculation step because background worker threads can flush before complex cross-sheet trees finish evaluating; synchronous UNO `calculateAll()` guarantees deterministic cache population.)*

---

## 6. Python / SQL / Excel Reconciliation Protocol

Before any `.xlsx` artifact is promoted to Cloudflare Pages / GitHub Releases, an automated CI verification script loads:
1. The **DuckDB Gold Parquet marts** (ground truth) for the exact same `snapshot_date` and `run_id`.
2. The **LibreOffice-recalculated `.xlsx`** twice via `openpyxl`: once with `data_only=False` (formula presence) and once with `data_only=True` (evaluated cached values).

### 6.1 Mandatory Reconciliation Assertions
| Check ID | Scope | Exact Tolerance / Rule | Failure Action |
|---|---|---|---|
| `REC-01` | **Zero Unevaluated Caches** | `0` formula cells with `cached_value is None` across all 7 sheets | **FAIL CI** (blocks release) |
| `REC-02` | **Zero Excel Error Tokens** | `0` cells matching `#REF!`, `#NAME?`, `#VALUE!`, `#N/A`, `#DIV/0!`, `#NUM!`, `#NULL!` (except explicit `"N/A"` string in infeasible 2D sensitivity corners) | **FAIL CI** |
| `REC-03` | **Row & Entity Parity** | Exact `48` active rows (`24 npm`, `24 PyPI`) matching `dim_package` order 1:1 on `Ecosystem Health`, `Dependency Risk`, `Technology Selection Model`, `Data Quality` | **FAIL CI** |
| `REC-04` | **Floating-Point Score Parity** | `\|excel_cached - duckdb_gold\| < 1e-6` for `ecosystem_health_score`, `composite_risk_score`, `weighted_total_score` (under `BALANCED`), `adoption_percentile_in_eco`, `stars_percentile_in_eco` (note: formulas using `ROUND(..., 2)` are compared against `ROUND(duckdb_gold, 2)` with `< 1e-6`, or `0.005` against unrounded) | **FAIL CI** |
| `REC-05` | **Integer & String Exactness** | Exact equality (`diff == 0`) for all counts (`active_vuln_clusters_latest`, `direct_dep_count`, `transitive_dep_count_d2`, risk-tier counts, `PASS`/`WARN`/`FAIL` totals), rankings, and tier labels (`HEALTHY`..`CRITICAL`, `LOW`..`CRITICAL`) | **FAIL CI** |
| `REC-06` | **Weight Normalization & Sensitivity Sanity** | Assert `'Technology Selection Model'!D12 == 1.0` (`\|D12 - 1.0\| < 1e-6`) and verify 2D grid boundary `(w_sec=0.25, w_adopt=0.20)` matches `Score(FocusPkg) - Score(BaselinePkg)` from DuckDB `fact_selection_evaluation` (under `BALANCED`) to `< 1e-6` | **FAIL CI** |

Only upon passing `REC-01` through `REC-06` is the workbook tagged with `reconciliation_status = PASSED` in the build manifest and published for public download, ensuring the public demo and downloadable Excel workbook work 100% independently of the developer's MacBook.
