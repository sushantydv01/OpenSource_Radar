# Excel Export Feasibility Report (`openpyxl`)

**Stream:** R5 — Senior Data Architect & Deployment Strategist  
**Date (UTC):** 2026-12-04  
**Target Library:** `openpyxl` (`3.1.5` verified latest on PyPI; pure-Python `py2.py3-none-any.whl`)  
**Host Check:** `which soffice libreoffice` returned not found on this MacBook (`Verified through live API testing` / local host check).

---

## 1. Evidence Classification Legend

- `Verified through live API testing`
- `Verified through official documentation`
- `Inferred from evidence`
- `Recommended design decision`
- `Not verified`

---

## 2. `openpyxl` Capabilities & Critical Limitations

### 2.1 Formula Generation & The Un-Evaluated Cache Problem (CRITICAL)
- **String-Only Formula Writing:** `openpyxl` writes Excel formulas strictly as literal strings starting with `=` (e.g., `ws["D2"] = "=SUM(B2:C2)"`). (`Verified through official documentation`)
- **NO Formula Calculation Engine:** `openpyxl` **does NOT evaluate or calculate Excel formulas**. When Python saves a newly created or modified `.xlsx` workbook, **all formula cached values remain empty (`None`)** until opened and recalculated by Microsoft Excel or LibreOffice Calc. (`Verified through official documentation`)
- **Cache Invalidation on Edit:** If an existing template workbook with cached values is opened, edited, and re-saved with `openpyxl`, existing cached formula values are invalidated/cleared for modified cells. (`Verified through official documentation`)
- **`data_only=True` Trap:** Reading an `openpyxl`-generated workbook back in Python with `load_workbook(..., data_only=True)` returns **`None`** for any formula cell that has never been opened, recalculated, and saved by Excel or LibreOffice. Furthermore, previewers like Apple QuickLook, mobile viewers, or `pandas.read_excel` rely on cached values and will display blank/zero cells if no recalculation pass occurred. (`Verified through official documentation` / `Inferred from evidence`)

### 2.2 Formula Compatibility Across Excel & LibreOffice (`XLOOKUP` vs `INDEX`/`MATCH`)
- **`XLOOKUP` Requires `_xlfn.` Namespace Prefix:** Because `XLOOKUP` was added after the base OOXML specification, `openpyxl` must write `=_xlfn.XLOOKUP(...)` rather than `=XLOOKUP(...)` so Excel's XML parser recognizes it as a valid extended function without `#NAME?` or implicit-intersection `@` issues. (`Verified through official documentation`)
- **LibreOffice Calc Version Boundary:** Native `XLOOKUP` support in LibreOffice Calc was only added in **LibreOffice 24.8+**. Older LibreOffice versions (`< 24.8`) and Excel `< 2021` fail with `#NAME?`. (`Verified through official documentation`)
- **Recommendation:** Use **`INDEX` / `MATCH`**, `SUMIFS`, `COUNTIFS`, `AVERAGEIFS`, `IFERROR`, and standard arithmetic formulas instead of `XLOOKUP` / `FILTER` / `UNIQUE` for maximum cross-engine compatibility across Excel 2016+, Excel 365, and all LibreOffice versions. (`Recommended design decision`)

### 2.3 PivotTables & PivotCharts Limitations
- **Read-Preservation Only, No Creation API:** Official `openpyxl` documentation explicitly states that client code is **not intended to create PivotTables from scratch**; `openpyxl` only provides read-support to preserve existing PivotTable XML (`ws._pivots`) when loading and saving templates. (`Verified through official documentation`)
- **No Pivot Cache Generation/Refresh:** `openpyxl` cannot compute or populate PivotTable cache records (`CacheDefinition`) from new raw data rows. Setting `pivot.cache.refreshOnLoad = True` defers refreshing to Microsoft Excel when a human opens the file, which leaves the PivotTable stale or empty in headless viewers/previews. (`Verified through official documentation`)
- **PivotCharts:** Cannot be reliably created or refreshed programmatically via `openpyxl`. (`Inferred from evidence`)
- **Workaround:** Generate **pre-aggregated summary tables** in Python/DuckDB + **standard `openpyxl.chart` charts** (`BarChart`, `LineChart`, `ScatterChart`) bound directly to deterministic summary ranges instead of PivotTables/PivotCharts. (`Recommended design decision`)

### 2.4 Sensitivity Analysis & What-If Modeling
- **Excel Native `DataTableFormula` (`<f t="dataTable">`):** `openpyxl` exposes `openpyxl.worksheet.formula.DataTableFormula` for preserving/writing 1D/2D Data Table definitions, **but does not compute any outputs**, and headless tools like LibreOffice can rewrite `<f t="dataTable">` elements into legacy array `TABLE()` formulas. (`Verified through official documentation`)
- **Excel Scenario Manager:** Stored in UI metadata layers not supported for programmatic generation by `openpyxl`. (`Verified through official documentation`)
- **Recommended Sensitivity Analysis Pattern — Formula-Driven Scenario Matrix:**
  - Create an explicit `Assumptions_&_Sensitivity` sheet containing editable weight/threshold cells (e.g., `w_security`, `w_maintenance`, `w_dependency`, `w_popularity`, normalized to sum to `1.0`).
  - Build a **2D explicit Scenario Matrix** where each cell contains a standard deterministic formula referencing row/column parameter headers (`$B10 * Raw_Metrics!E$2 + ...`) rather than `<f t="dataTable">` metadata. Every spreadsheet engine (Excel, LibreOffice, Google Sheets) evaluates it identically, and users can adjust weights live in Excel. (`Recommended design decision`)

---

## 3. Recommended Realistic Generation & Validation Workflow

Because `soffice`/`libreoffice` is **not installed** on the baseline MacBook (`Verified through live API testing` local check) and server-side Excel COM automation does not run on macOS/Linux cloud containers, OpenSource Radar should adopt a **Dual-Output + Optional Headless Recalc** workflow:

1. **Deterministic Workbook Generation (`openpyxl`):**
   - **Tab 1 (`Executive_Summary`):** Pre-computed KPI values written directly by DuckDB/Python *plus* live cross-check `SUMIFS`/`AVERAGEIFS`/`INDEX-MATCH` formula columns (or clearly separated live-recalculated Risk Simulator tab) so static viewers never see `None`/blank KPIs. (`Recommended design decision`)
   - **Tab 2 (`Risk_Simulator_Sensitivity`):** Editable weight inputs + explicit formula-driven Scenario Matrix + standard `openpyxl.chart.BarChart` / `LineChart`. (`Recommended design decision`)
   - **Tab 3 (`Package_Data`):** Clean, typed tabular export from Gold Parquet (`Fact + Dim` joined view) formatted as an Excel Table (`openpyxl.worksheet.table.Table`) with freeze panes and number formats. (`Recommended design decision`)
   - **Tab 4 (`Methodology_&_Lineage`):** `pipeline_run_id`, `snapshot_date`, `generated_at_utc`, data source boundaries, and formula audit notes. (`Recommended design decision`)
2. **Automated Pre-Flight Validation (Pure Python, Always Runs):**
   - Run an automated formula-audit check on the generated `.xlsx`: verify all formulas begin with `=`, no banned functions (`XLOOKUP` without `_xlfn.`, `FILTER`, `SPILL`), balanced parentheses, valid sheet/cell references, and zero `#REF!`/`#NAME?` literals. (`Recommended design decision`)
3. **Optional Cached-Value Population (When LibreOffice Is Available in CI / Linux):**
   - In GitHub Actions Ubuntu CI (where `libreoffice-calc` can be installed cleanly via `apt`), run a headless UNO `oDoc.calculateAll()` + `oDoc.store()` pass to populate cached formula values, then re-open with `openpyxl(..., data_only=True)` in CI tests to assert **zero `None` formula caches and zero `#VALUE!`/`#NAME?`/`#REF!` errors**. (`Verified through official documentation` / `Recommended design decision`)
