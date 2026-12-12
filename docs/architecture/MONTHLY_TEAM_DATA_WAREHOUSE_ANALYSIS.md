# Monthly Team Data Collection & Data Warehouse Upgrade — Technical Analysis Report

**Date:** 2026-12-09  
**Mode:** Strictly Read-Only Technical & Data Analysis  
**Scope:** Existing TPTS codebase (`d:\Help\Vanthorn\work\KPI\app`) and live Google Spreadsheets (`KFP Executive KPI Dashboard 2026 November`, `360_v2`, `TPTS_Data_Warehouse`).

---

## 1. Executive Summary

TPTS has already evolved into a **single-operator Streamlit data pipeline** with working Google Sheets API connectivity, a read-only KFP stacked-block parser, a strict team-name standardizer, and an initial 7-tab Data Warehouse (`TPTS_Data_Warehouse`). All 44 automated tests pass and Ruff reports 0 lint errors.

However, **empirical inspection of both the live source spreadsheets and the codebase reveals critical gaps** that must be resolved before TPTS can reliably track **monthly team submission completeness** and **historical monthly submission performance**:

1. **No Reporting Month Exists Inside Team KPI Worksheets:** Across all **17** team KPI tabs (`626` rows), **0** tabs contain a `Date`, `Month`, or `Period` column. Furthermore, the workbook title states `2026 November`, while `Setting` Column K (`Date`) and `Overall by Club Processing` Column A (`Month`) both record `01-Sep-2026` on 100% of rows (`708` and `27` rows respectively).
2. **No Historical Monthly Data Exists in the Current Source Workbook:** The workbook is a single-period snapshot, not a multi-month ledger. Historical monthly tracking requires either ingesting prior monthly workbooks or capturing monthly snapshots going forward.
3. **Completion Rules Must Distinguish Team-Owned vs. Shared Criteria:** Under a strict "100% of criteria have `Actual Score`" rule, **0 of 87** teams are complete, **29** are partial (`33.3%`), and **58** are empty (`66.7%`). Several partial teams (e.g., `IT`, `Admin Recruitment`, `Production - R&D`) have filled all team-owned KPIs and are missing only centrally scored rows (`Overall KFP Target of 12,000T`, `SOP`, `6S`).
4. **Canonical Team Divergence:** `Setting` lists **90** teams, the 17 KPI tabs contain **87** extracted team blocks, and the real HR directory (`360_v2 / user`, **1,178** active users) contains **74** deduplicated `(club, team)` pairs. Only **17 of 87** KFP team names (`19.5%`) match `360_v2 / user` directly; **70** (`80.5%`) require explicit crosswalk approval.
5. **Dual Pipeline & In-Memory Persistence Gap:** In `src/repositories/registry.py`, all pipeline and Data Warehouse repositories (`dw_*`) are instantiated as `InMemoryRepository` even when `TPTS_STORAGE_BACKEND=google_sheets`; Google Sheets sync is currently manual/on-demand via `DataWarehouseService.sync_to_warehouse_spreadsheet()`.

---

## 2. Existing System Architecture

TPTS is implemented as a **Layered Modular Monolith** (Python 3.15.1, Streamlit, Pandas, Plotly, Pydantic v2, Google Sheets API v4):

| Layer | Key Files | Verified Current Behavior |
| --- | --- | --- |
| **Presentation** | `app.py`, `src/pages/{home,sources,collect,processing,production,settings}.py`, `src/components/*` | 6-page single-operator UI; secret backend credential loading; interactive `st.data_editor`; HR crosswalk approval UI. |
| **Application** | `src/application/container.py`, `operator_auth_service.py`, `source_service.py`, `collection_service.py`, `processing_service.py`, `publishing_service.py`, `warehouse_service.py`, `team_standardizer.py`, `backup_service.py`, `monitoring_service.py`, `provisioning_service.py`, `config_validator.py` | Two parallel pipelines exist: (A) Generic flat-table pipeline (`SourceManagementService` → `CollectionService` → `ProcessingService` → `PublishingService`) and (B) Real KFP workbook pipeline (`DataWarehouseService` + `TeamNameStandardizer`). |
| **Domain** | `src/models/{organization,user,rbac,criteria,performance,system,pipeline,warehouse}.py` | Pydantic v2 models with optimistic concurrency (`version`) and `DW_WORKSHEET_SCHEMAS` (7 DW tabs). |
| **Infrastructure & Persistence** | `src/infrastructure/{sheets_client,kfp_parser,auth_provider,evidence_storage,cache}.py`, `src/repositories/{base_repository,sheets_repository,postgres_repository,registry}.py` | `GoogleSheetsClient` supports `batchGet`, `batchUpdate`, TTL caching, and exponential backoff on HTTP 429/5xx. `PostgresRepository` contract + DDL (`docs/database/postgres_schema.sql`) prepared for future migration. |

---

## 3. Existing Data Sources Inventory

All 3 configured Google Spreadsheets were inspected in read-only mode (`spreadsheets.readonly`):

| Spreadsheet | Spreadsheet ID | Purpose | Worksheets | Verified Scale |
| --- | --- | --- | ---: | --- |
| **KFP Executive KPI Dashboard 2026 November** | `<redacted-source-spreadsheet-id>` | Primary KPI source (read-only) | 29 | 17 Team KPI tabs (`626` criteria rows across `87` team blocks), `Setting` (`90` teams), `KPI Submissions` (`57` rows), 5 operational tabs, 5 dashboard/summary tabs |
| **360_v2** | `<redacted-hr-spreadsheet-id>` | Real HR user & team directory (read-only) | 21 | `user` tab (`gid=0`): **1,178** active users (`status=working`), **32** raw club labels, **74** deduplicated `(club, team)` pairs |
| **TPTS_Data_Warehouse** | `<redacted-warehouse-spreadsheet-id>` | Centralized Data Warehouse | 8 (`Sheet1` + 7 `dw_*`) | `dw_org_registry` (90), `dw_hr_canonical_teams` (74), `dw_team_crosswalk` (87), `dw_raw_kpi_rows` (626), `dw_team_name_issues` (4), `dw_cleaned_kpi_rows` (626), `dw_collection_batches` (1) |

> **Verified Fact:** No `IMPORTRANGE()` formulas were found in `A1:P15` of any of the 29 tabs in `KFP Executive KPI Dashboard 2026 November`. All 17 team KPI tabs live directly inside that single workbook (originally exported from Apple Numbers).

---

## 4. Team Discovery and Standardization Findings

| Reference Source | Count | Notes |
| --- | ---: | --- |
| `KFP / Setting` (Cols `N:O`) | **90** teams across **25** clubs | Contains typos (`Finished Product & Loadin`, `Trainsportation`, `Per storage`). |
| `KFP / 17 Team KPI Tabs` | **87** extracted team blocks | **85** match `Setting` (including 2 normalized Khmer names with `\u200b` zero-width spaces); **2** do not match `Setting` (`Finished Product & Loading`, `Stock & Loading`). |
| `360_v2 / user` (Real HR Directory) | **74** deduplicated `(club, team)` pairs | Contains minor club casing issues (`purchase` vs `Purchase`), blank club for some `OHS` rows, and `Not applicable / simi`. |
| `KFP Teams` vs `360_v2 / user` Crosswalk | **87** entries | **17** `Exact` (`19.5%`), **52** `Needs Review` (`59.8%`), **18** `Unmapped` (`20.7%`). |

**Root Cause of the 70-Team Divergence:**
1. **Granularity mismatch:** KFP KPI sheets track sub-process teams (e.g., `Peeling BC`, `Soaking BC`, `Drying BC`, `Dusting BC`, `Test BC`), whereas `360_v2 / user` groups employees by building/parent team (`Building BC`).
2. **Naming/typo drift:** `Per storage` vs `Prestorage`, `Finishing T` vs `Finish T`, `CONTRACT FARMING` vs `Farming Contract`, `Document& Compliance Team` vs `Compliance`, `FOOD SAFETY TEAM` vs `FST`.

---

## 5. Actual Source Data Structure Analysis

### Team KPI Tabs (17 Tabs — Uniform Stacked-Block Layout)
All 17 team tabs use the same 10-column stacked-block format (`Row 2` header):  
`Item | Criteria | Target | Actual | Target Score | Actual Score | % Achieve | Weight | Total Weighted Score | Maximum Weighted Score`

| Team KPI Worksheet | Team Blocks | KPI Rows | `Actual` Filled | `Actual Score` Filled |
| --- | ---: | ---: | ---: | ---: |
| `Production - Processing - PRODU` | 27 | 208 | 52 | 33 |
| `Production - Finished Products ` *(trailing space)* | 20 | 136 | 9 | 16 |
| `Production - Admin - PRODUCTION` | 8 | 47 | 25 | 13 |
| `Human Capital` | 5 | 45 | 4 | 5 |
| `Accounting & Finance - ACCOUNTI` | 5 | 37 | 0 | 0 |
| `Purchase - PURCHASING` | 4 | 27 | 0 | 0 |
| `Physical Infrastructure - PHYSI` | 4 | 23 | 0 | 0 |
| `FST & Lab - FST & LAB` | 2 | 19 | 0 | 2 |
| `IT & SECURITY` | 2 | 15 | 5 | 5 |
| `OHS & QC - OHS` | 2 | 15 | 0 | 0 |
| `Production - Engineering - PROD` | 2 | 13 | 6 | 5 |
| `Sales & Marketing - SALES & MAR` | 1 | 10 | 0 | 0 |
| `Production - Puree - PRODUCTION` | 1 | 8 | 0 | 0 |
| `Production - R&D - PRODUCTION -` | 1 | 6 | 5 | 5 |
| `Internal Audit - INTERNAL AUDIT` | 1 | 6 | 0 | 0 |
| `STRATEGIC PARTNERSHIP` | 1 | 6 | 0 | 0 |
| `Production - Steam & Boiler - P` | 1 | 5 | 0 | 0 |
| **Total** | **87** | **626** | **111** | **89** |

### Operational & Non-KPI Tabs (Different Flat-Table Schemas)
- `Overall Company KFP` (`No, Date, Product, Target Product, Actual Product, Target Sale, Actual Sale`)
- `Financial` (`No, Month, Overall Expense, Overall Revenue, Overall Account Receivable, Internal Insurance, NSSF`) — `0` populated month rows verified.
- `Quality 6s` (`No, Date, Areas, Club, Person in Charge, 6S Score, Result 6S`)
- `Quality Audit(FST)` (`Audit Date, Audit Type, Club, Person in charge, Certificate /COC, Type of Result, Finding, Comment, Deadline-1, Deadline-2`)
- `Customer Feedback (Team QC)` (`No, Date, Product, Batch Number, Customer Code, Feedback Type, Complaint Type, Category, Non Conformity, Root cause`)
- `KPI Submissions` (`Item, [Team/Club], Draft, Final, Approved, Notes`) — `57` non-empty rows (`18` Draft, `9` Final, `0` Approved).

---

## 6. Monthly Submission Tracking Feasibility

| Question | Can Current Data Answer It? | Verified Finding / Gap |
| --- | --- | --- |
| How many teams are expected to submit each month? | **Partially** | `87` team blocks exist in KPI tabs, `90` in `Setting`, `74` in `360_v2 / user`. Requires a business decision on the authoritative expected-team roster (and whether inactive/sub-process teams are counted). |
| How many teams have completed submissions? | **Only with explicit rule** | Under 100% `Actual Score` filled: **0 / 87 (0.0%)**. Must define whether centrally scored rows (`Overall KFP Target of 12,000T`, `SOP`, `6S`) are excluded from team completion. |
| How many teams are partially completed? | **Yes** | **29 / 87 (33.3%)** have at least 1 `Actual` or `Actual Score` populated. |
| How many teams have not submitted? | **Yes** | **58 / 87 (66.7%)** have 0 `Actual` and 0 `Actual Score` cells populated. |
| Which teams have missing or invalid data? | **Yes** | **5** teams have weight sums ≠ 100% (`Document& Compliance Team`: 200%, `Semi`: 200%, `Soaking BC`: 105%, `Infirmary Team`: 95%, `PUREE TEAM`: 0%); **30** rows miss `Weight`; **94** rows miss `Target Score`. |
| Which teams have collection failures? | **Yes (in code)** | `CollectionService` isolates per-source failures; `DataWarehouseService` needs equivalent per-tab failure tracking. |
| What is the monthly completion percentage? | **Blocked by period & rule** | Cannot compute reliably until (1) reporting month is explicitly bound to each collection run and (2) `Complete` vs `Partial` criteria are defined. |
| Can historical monthly performance be reconstructed? | **No (from current workbook)** | Only 1 date (`01-Sep-2026` in `Setting`) exists in the workbook. Prior months require separate historical workbooks if they exist. |

---

## 7. Data Cleaning and Validation Assessment

Verified data quality metrics across the **626** raw KPI rows:

| Data Quality Issue | Verified Count | Example / Location |
| --- | ---: | --- |
| Missing `Target Score` | 94 rows | Blank Column E in `Human Capital`, `Processing`, etc. |
| Non-numeric text in `Actual` | 52 rows | `'10 Time'`, `'8 Completed'`, `'0 Time'` (`IT & SECURITY`) |
| Missing `Weight` | 30 rows | `Human Capital` rows 6–7, 10; all 8 rows of `PUREE TEAM` |
| Mixed `% Achieve` format | 64 `%` vs 29 raw decimal | `'100%'` in `Processing` vs `'1'` in `IT & SECURITY` |
| Team weight sum ≠ 100% | 5 teams | `Document& Compliance Team` (200%), `Semi` (200%), `Soaking BC` (105%), `Infirmary Team` (95%), `PUREE TEAM` (0%) |
| Invisible Unicode (`\u200b`) | 2 team headers | `Production - Admin - PRODUCTION` Khmer team names |
| Formula errors (`#DIV/0!`, etc.) | 0 cells | None found across the 17 team tabs |
| `Actual Score > Target Score` | 0 rows | None found |

---

## 8. Data Warehouse Feasibility

- **Feasibility:** **High for current scale** (`~626` rows/month ≈ `7,512` rows/year across 17 tabs), well within Google Sheets' 10 million cell limit for 3–5+ years of monthly snapshots.
- **Reusable Data:** `dw_org_registry` (90), `dw_hr_canonical_teams` (74), `dw_team_crosswalk` (87), and the separated `dw_raw_kpi_rows` / `dw_cleaned_kpi_rows` schema in `TPTS_Data_Warehouse`.
- **Duplicate & Repeated-Collection Risk:** Currently, `RawKPIRow.id` is `RAW-{sha1(spreadsheet_id|worksheet|row_number|team)}` (`src/infrastructure/kfp_parser.py:242`). This prevents duplicates within the *same* month, **but** if the same workbook is overwritten for a new month without adding `reporting_month` to the stable ID, it will overwrite the prior month's raw data instead of preserving monthly history.
- **Traceability:** Every `CleanedKPIRow` traces back to `raw_record_id`, `collection_batch_id`, `source_spreadsheet_id`, `source_worksheet`, `row_number`, `original_team_name`, and `record_checksum`.
- **Google Sheets Limitations:** No ACID transactions, no native foreign keys/unique indexes, per-minute API quotas (60 writes/min/user), and `SheetsRepository.batch_upsert()` reads the full sheet before writing.
- **Future PostgreSQL Migration:** Supported via `BaseRepository[T]`, `PostgresRepository[T]` (`src/repositories/postgres_repository.py`), and `docs/database/postgres_schema.sql`.

---

## 9. Historical Data Availability

- **Verified Fact:** Inside `KFP Executive KPI Dashboard 2026 November`:
  - `Setting` Col K (`Date`): only `01-Sep-2026` (`708` rows).
  - `Overall by Club Processing` Col A (`Month`): only `01-Sep-2026` (`27` rows).
  - `Financial` Col B (`Month`): `0` rows populated.
  - All 17 team KPI tabs: **no date/month column at all**.
- **Unknown:** Whether earlier monthly workbooks (e.g., `2026 January`–`2026 October`) exist in Google Drive as separate files. If they exist, they can be registered as historical monthly source workbooks and ingested into the Data Warehouse once `reporting_month` is added to the warehouse schema.

---

## 10. Architecture and Data Integrity Risks

| # | Category | Severity | Description & Evidence | File / Sheet Reference | Business Impact |
| --- | --- | --- | --- | --- | --- |
| **R1** | Data Integrity | **Critical** | `RawKPIRow` and `CleanedKPIRow` have no `reporting_month` field, and stable IDs omit `reporting_month`. | `src/models/warehouse.py`, `src/infrastructure/kfp_parser.py:242` | Cannot store multi-month history from the same workbook without overwriting prior months. |
| **R2** | Data Quality | **Critical** | Source workbook title (`2026 November`) conflicts with `Setting` date (`01-Sep-2026`), and team tabs have no month column. | `KFP / Setting` Col K, all 17 team tabs | High risk of mislabeling collected monthly snapshots and corrupting historical trends. |
| **R3** | Architectural | **High** | All `dw_*` and pipeline repositories are instantiated as `InMemoryRepository` even when `TPTS_STORAGE_BACKEND=google_sheets`. | `src/repositories/registry.py:166-180` | Session restarts lose unsynced local edits unless explicitly synced to `TPTS_Data_Warehouse`. |
| **R4** | Data Quality | **High** | Two team blocks (`Document& Compliance Team`, `Semi`) sum to **200% weight** (likely stacked/merged blocks without a separating header row). | `Human Capital`, `Production - Processing - PRODU` | Distorts team-level completion and weighted score calculations. |
| **R5** | Architectural | **High** | Dual disconnected pipelines: generic `CollectionService`/`ProcessingService` (mock flat tables) vs `DataWarehouseService` (real KFP stacked blocks). | `src/application/container.py`, `src/pages/{home,collect,processing}.py` | Home page KPIs reflect mock pipeline repos (`raw_records`, `staged_records`) rather than the real KFP Data Warehouse (`dw_*`). |
| **R6** | Missing Feature | **High** | No `MonthlyCompletionSummary` model or service exists to track Expected / Complete / Partial / Missing / Failed teams per month. | `src/application/`, `src/pages/home.py` | Cannot answer monthly completion % or historical submission trends. |
| **R7** | Performance | **Medium** | `SheetsRepository.batch_upsert()` performs an uncached full-sheet read (`use_cache=False`) before writing, and `delete()` clears & rewrites the entire sheet. | `src/repositories/sheets_repository.py:157-197` | API quota pressure and slower syncs once warehouse grows to 5,000+ historical rows. |
| **R8** | Data Quality | **Medium** | 70 of 87 KFP team names do not match `360_v2 / user`; `user` tab also has club inconsistencies (`purchase` vs `Purchase`, blank `OHS` club). | `dw_team_crosswalk`, `360_v2 / user` | Cross-referencing KPIs with HR staff/360 data is blocked until crosswalk is approved. |
| **R9** | Security | **Medium** | Default local `.env` runs `TPTS_AUTH_PROVIDER=dev` and `TPTS_ENV=development`; Google OIDC is not yet activated. | `.env`, `config/settings.py` | Acceptable for local single-operator use only; must switch to `google_oidc` before any remote/cloud hosting. |
| **R10** | Testing Gap | **Medium** | No tests exist for multi-month KFP ingestion, monthly completion classification (`Complete`/`Partial`/`Not Submitted`), or 200%-weight merged-block detection. | `tests/test_kfp_warehouse.py` | Regressions in completion logic could go undetected. |

---

## 11. Existing Functionality That Can Be Reused

- `GoogleSheetsClient` (`src/infrastructure/sheets_client.py`): Batch reads/writes, TTL cache, exponential backoff retry on HTTP 429/5xx.
- `kfp_parser.py` (`src/infrastructure/kfp_parser.py`): Stacked-block parser (`parse_stacked_kpi_worksheet`), `Setting` parser (`parse_org_registry`), and `360_v2 / user` parser (`parse_hr_canonical_teams`).
- `TeamNameStandardizer` (`src/application/team_standardizer.py`): Strict no-guessing matcher and issue detector.
- `DataWarehouseService` (`src/application/warehouse_service.py`): Read-only source collection, HR crosswalk builder/approver, secret credential resolution (`.env` / `st.secrets`), and idempotent DW sync.
- `BackupService`, `AuditService`, `OperationalMonitoringService`, `OperatorAuthService`, `ConfigValidator`, and `PostgresRepository` contracts.
- Reusable Streamlit UI components (`src/components/{layout,navigation,metric_cards,charts,tables,empty_states}.py`).

---

## 12. Missing Capabilities

1. **Explicit Reporting Month Binding (`reporting_month`)**: Must be stored on every `DWBatchSummary`, `RawKPIRow`, `CleanedKPIRow`, and included in deterministic stable IDs.
2. **Monthly Submission Completeness Engine**: Service & DW worksheet (`dw_monthly_completion`) computing per-team status (`Complete`, `Partial`, `Not Submitted`, `Collection Failed`, `Data Invalid`) for each `reporting_month`.
3. **Team-Owned vs. Shared Criteria Classification**: Ability to flag centrally scored rows (`Overall KFP Target of 12,000T`, `SOP`, `6S`) so team completion is not falsely penalized.
4. **Multi-Workbook Source Registry for Historical & Future Months**: Registering multiple monthly KFP workbooks (or per-team spreadsheets) mapped to explicit `reporting_month` values.
5. **Unified Home & Analytics Views**: Wiring `Home` and a monthly trend view directly to `dw_monthly_completion` and `dw_cleaned_kpi_rows` (replacing the mock synthetic pipeline counters).
6. **DW Read-Back Hydration on Startup**: Loading existing `dw_*` tabs from `TPTS_Data_Warehouse` on startup so operator crosswalk approvals and historical batches persist across Streamlit restarts.

---

## 13. Technical Constraints and Dependencies

- **Google Sheets API Quotas:** Read/write limits per minute per project/user require batching (`batchGet` / `batchUpdate`) and caching (`TTLCache`).
- **Apple Numbers Export Artifacts:** Source workbook was exported from Apple Numbers, introducing trailing spaces in tab names (`'Production - Finished Products '`), invisible Unicode (`\u200b`), and stacked blocks without explicit month columns.
- **No Native Transactions in Google Sheets:** Multi-tab warehouse syncs are eventually consistent; `dw_collection_batches` + checksums + `BackupService` provide recovery.
- **Runtime Dependencies:** Python 3.11+ (currently 3.15.1), `streamlit`, `pandas`, `plotly`, `pydantic`, `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, `python-dotenv`.

---

## 14. Evidence-Based Recommendations

1. **Add `reporting_month` (`YYYY-MM`) to All Warehouse Layers First:** Update `RawKPIRow`, `CleanedKPIRow`, `DWBatchSummary`, and stable IDs (`RAW-{sha1(month|spreadsheet_id|worksheet|row|team)}`) so every month is preserved immutably in `TPTS_Data_Warehouse`.
2. **Create `dw_monthly_completion` Worksheet & Completion Service:** Track per-month, per-team status (`Complete`, `Partial`, `Not Submitted`, `Invalid`, `Failed`), filled vs. expected criteria counts, and completion %.
3. **Unify the Pipeline Around the Data Warehouse:** Retire the synthetic flat-table mock path from `Home` / `Collect Data` / `Data Processing` (keep it only in unit tests or demo toggle) and hydrate `dw_*` repositories from `TPTS_Data_Warehouse` on startup.
4. **Investigate & Fix the Two 200%-Weight Blocks:** Inspect `Human Capital / Document& Compliance Team` and `Production - Processing - PRODU / Semi` to confirm whether a team header row was missed by the parser or duplicated in the source sheet.
5. **Complete HR Crosswalk Approval (`dw_team_crosswalk`):** Review and approve the 70 non-exact KFP-to-HR team mappings once, persisted in `TPTS_Data_Warehouse`, so all future months standardize automatically.

---

## 15. Unanswered Questions Requiring Business Decisions

1. **Authoritative Expected-Team Roster:** Should monthly completion percentage be measured against the **87/90 KFP KPI teams** (sub-process level) or the **74 HR teams** in `360_v2 / user` (building/department level)?
2. **Definition of "Complete" Submission:** Should a team be marked **Complete** when 100% of *team-owned* KPIs have `Actual Score` filled (excluding centrally scored `Overall KFP Target 12,000T`, `SOP`, `6S`), or must 100% of all rows including shared KPIs be filled?
3. **Reporting Month Source of Truth:** For `KFP Executive KPI Dashboard 2026 November`, is the actual reporting month **`2026-11`** (per workbook title) or **`2026-09`** (per `Setting` Col K)?
4. **Historical Workbooks:** Do separate Google Spreadsheets exist for earlier months (e.g., Jan–Oct 2026) that should be ingested into `TPTS_Data_Warehouse`, or should historical tracking begin from this month forward?
5. **KPI Submissions Tab Role:** Should the `KPI Submissions` tab (`Draft` / `Final` / `Approved` dates) be used alongside cell completeness, or should TPTS compute submission status solely from actual KPI row data?

---

## 16. Overall Readiness Assessment

| Dimension | Rating | Summary |
| --- | --- | --- |
| **Google Sheets Read/Write Infrastructure** | **Ready** | Verified live read-only collection (18 tabs, 626 rows) and 7-tab DW sync. |
| **Team Discovery & Crosswalk Foundation** | **Ready (Pending Approvals)** | 74 HR teams & 87 crosswalk rows synced; 70 mappings await operator approval. |
| **Monthly Completion Tracking** | **Not Ready (Design Required)** | Blocked on `reporting_month` schema addition, completion business rules, and `dw_monthly_completion` implementation. |
| **Historical Monthly Analytics** | **Not Ready (Source & Schema Required)** | Current source workbook is a single-period snapshot; multi-month key + historical sources needed. |
| **Production Security & Deployment** | **Ready for Local / Pending OIDC for Cloud** | Secret loading works locally; Google OIDC + `TPTS_ENV=production` required before remote hosting. |
