# Monthly Team Data Collection & Data Warehouse — Implementation Report

**Date:** 2026-12-09  
**Baseline:** `docs/architecture/MONTHLY_TEAM_DATA_WAREHOUSE_ANALYSIS.md`  
**Status:** Phases 1–6 Implemented & Verified Offline (49/49 pytest passing, 0 Ruff errors)

---

## 1. Implemented Functionality

- **Phase 1 — Reporting Month & Historical Data Integrity:** Added explicit `reporting_month` (`YYYY-MM` or `UNVERIFIED`) and `reporting_month_status` (`UNVERIFIED`, `CONFLICTING`, `VERIFIED`) across `RawKPIRow`, `CleanedKPIRow`, `DWBatchSummary`, and `ReportingMonthApproval` (`dw_reporting_months`). Included `reporting_month` in deterministic stable IDs so collecting the same workbook across different months never overwrites history.
- **Phase 2 — Team-Owned Criteria Classification:** Implemented `CriteriaClassificationService` (`TEAM_OWNED`, `CENTRALLY_SCORED`, `UNCLASSIFIED`) with explicit operator approval, non-binding suggestions, classification history, and zero automatic inference from missing scores. Also investigated and fixed the root cause of the two 200%-weight blocks (`Human Capital / Recruitment/Staff Monitoring Team` had a `'0.00'` placeholder in Column J on its team header row, which `parse_stacked_kpi_worksheet` now recognizes cleanly without modifying any source spreadsheet).
- **Phase 3 — Monthly Completion Engine:** Implemented `MonthlyCompletionService` over the 87-team KFP roster with deterministic, non-overlapping status precedence (`COLLECTION_FAILED` > `NEEDS_REVIEW` > `COMPLETE` > `PARTIAL` > `NOT_SUBMITTED`).
- **Phase 4 — Persistent Warehouse Integration:** Updated `build_repository_registry()` so all 10 `dw_*` repositories use `SheetsRepository` when `TPTS_STORAGE_BACKEND=google_sheets` (retaining `InMemoryRepository` for dev/tests). Added backward-compatible `hydrate_from_warehouse_spreadsheet()`, `dry_run_sync_preview()`, and per-tab error isolation in `sync_to_warehouse_spreadsheet()`.
- **Phase 5 & 6 — Unified Pipeline & Monthly Dashboard UI:** Rebuilt `Home` around actual Data Warehouse metrics (`dw_monthly_completion`, `dw_collection_batches`), added Reporting Month Verification & Approval to `Collect Data`, and added Criteria Classification & Dry-Run Sync Preview to `Data Processing`.

---

## 2. Modified and Created Files

| Action | File Path | Summary |
| --- | --- | --- |
| **Created** | `src/application/criteria_classification_service.py` | Auditable `TEAM_OWNED` / `CENTRALLY_SCORED` / `UNCLASSIFIED` classification service |
| **Created** | `src/application/completion_service.py` | Deterministic 87-team monthly completion engine & historical trend queries |
| **Created** | `tests/test_monthly_completion_and_persistence.py` | Tests for reporting-month verification, multi-month preservation, classification, completion precedence, parser fix, hydration, and dry-run |
| **Created** | `docs/architecture/MONTHLY_TEAM_DATA_WAREHOUSE_IMPLEMENTATION_REPORT.md` | This implementation report |
| **Modified** | `src/models/warehouse.py` | Added `ReportingMonthApproval`, `CriteriaClassificationRecord`, `MonthlyTeamCompletion`, `reporting_month`, and expanded `DW_WORKSHEET_SCHEMAS` to 10 tabs |
| **Modified** | `src/infrastructure/kfp_parser.py` | Added `detect_source_date_signals()`, month-scoped deterministic IDs, and Col J `'0.00'` team-header fix |
| **Modified** | `src/application/team_standardizer.py` | Propagates `reporting_month`, `reporting_month_status`, and `criteria_ownership` to `CleanedKPIRow` |
| **Modified** | `src/application/warehouse_service.py` | Added reporting-month inspection/approval/production-block, startup hydration, dry-run sync preview, and per-tab error isolation |
| **Modified** | `src/repositories/registry.py` | Wired all 10 `dw_*` repositories to `SheetsRepository` when `google_sheets` backend is active |
| **Modified** | `src/application/container.py` | Wired `CriteriaClassificationService` and `MonthlyCompletionService` into `AppContainer` |
| **Modified** | `src/core/session.py` | Added `completion_service` staleness guard for Streamlit hot-reloads |
| **Modified** | `src/pages/home.py` | Rebuilt as Monthly Team Completion Dashboard backed by `dw_monthly_completion` |
| **Modified** | `src/pages/collect.py` | Added explicit Reporting Month input & Reporting Month Verification/Approval panel |
| **Modified** | `src/pages/processing.py` | Added Criteria Classification tab & Dry-Run Sync Preview button |

---

## 3. Database and Warehouse Schema Changes

`DW_WORKSHEET_SCHEMAS` in `src/models/warehouse.py` now defines **10 separated worksheets**:
- Existing 7 tabs (updated backward-compatibly with `reporting_month` / `reporting_month_status` / `criteria_ownership` / `failed_worksheets`):
  - `dw_org_registry`, `dw_hr_canonical_teams`, `dw_team_crosswalk`, `dw_raw_kpi_rows`, `dw_team_name_issues`, `dw_cleaned_kpi_rows`, `dw_collection_batches`
- New 3 tabs:
  - `dw_reporting_months` (reporting-month verification & explicit approval audit trail)
  - `dw_criteria_classifications` (auditable `TEAM_OWNED` / `CENTRALLY_SCORED` / `UNCLASSIFIED` catalog)
  - `dw_monthly_completion` (per-team monthly completion metrics & deterministic status)

---

## 4. New Monthly Completion Logic

Implemented in `MonthlyCompletionService.compute_for_month()` (`src/application/completion_service.py`) with strict, non-overlapping precedence:
1. **`COLLECTION_FAILED`**: Source worksheet failed retrieval (never counted as `NOT_SUBMITTED`; team stays visible).
2. **`NEEDS_REVIEW`**: Any criterion is `UNCLASSIFIED`, any applicable `TEAM_OWNED` criterion has an invalid `Actual Score` (`< 0` or `> target_score`), zero `TEAM_OWNED` criteria exist, or the team name is unresolved.
3. **`COMPLETE`**: `expected_criteria_count > 0` and 100% of applicable `TEAM_OWNED` criteria have a valid `Actual Score` (`CENTRALLY_SCORED` criteria excluded from denominator).
4. **`PARTIAL`**: At least 1 applicable `TEAM_OWNED` criterion is completed, with remaining required criteria missing.
5. **`NOT_SUBMITTED`**: 0 applicable `TEAM_OWNED` criteria completed (with no collection or review blockers).

---

## 5. Reporting-Month Verification Behavior

- `detect_source_date_signals()` inspects both workbook title and `Setting` Column K (`Date`) without ever auto-selecting a month or inferring from system date.
- When `title_month` (`2026-11`) conflicts with `Setting` (`01-Sep-2026`), status is set to `CONFLICTING` and `approved_reporting_month` remains `UNVERIFIED`.
- `assert_month_verified_for_production()` raises `DomainValidationError` if `reporting_month` is `UNVERIFIED` or does not match a `VERIFIED` `ReportingMonthApproval` record.
- `Home` displays a prominent provisional warning whenever the selected month is not `VERIFIED`.

---

## 6. Persistence Improvements

- `build_repository_registry()` now wires all 10 `dw_*` repositories to `SheetsRepository` when `TPTS_STORAGE_BACKEND=google_sheets` (while preserving `InMemoryRepository` for local dev and unit tests).
- `hydrate_from_warehouse_spreadsheet()` reads back persisted warehouse layers on demand/startup using only columns present in the sheet so older 7-tab DW sheets remain backward-compatible.
- `dry_run_sync_preview()` previews exact `to_insert` and `to_update` counts per tab before any write.

---

## 7. UI Improvements

- **Home (`src/pages/home.py`)**: Displays Reporting Month, Expected Teams, Complete Teams, Completion %, Partial, Not Submitted, Needs Review, Collection Failed, Status Distribution chart, Historical Completion Trend chart, filterable Monthly Team Progress Table, Data Quality Overview, Collection Execution History, and a **Load from Data Warehouse** button.
- **Collect Data (`src/pages/collect.py`)**: Supports explicit reporting-month entry and displays the **Reporting Month Verification & Explicit Approval** table and form.
- **Data Processing (`src/pages/processing.py`)**: Adds **Criteria Classification** (single/bulk ownership classification + instant completion recomputation) and **Dry-Run Sync Preview**.

---

## 8. Test Results & 9. Regression Results

- **Ruff (`.\.venv\Scripts\ruff check .`)**: All checks passed (**0 errors**).
- **Pytest (`.\.venv\Scripts\python -m pytest -v`)**: **49 passed, 0 failed** (44 existing regression tests + 5 new Phase 1–6 test suites in `tests/test_monthly_completion_and_persistence.py`, including `AppTest` rendering of all 6 pages).
- **Streamlit Headless Startup**: Verified `HTTP 200: ok` on `/_stcore/health`.

---

## 10. Remaining Business Decisions & 11. Known Limitations

- **Reporting Month Approval Pending:** The reporting month for `KFP Executive KPI Dashboard 2026 November` remains `UNVERIFIED` (`CONFLICTING`: title Nov 2026 vs. `Setting` Sep 2026) until you explicitly approve it in **Collect Data**.
- **Initial Criteria Classification Pending:** All discovered KPI criteria start as `UNCLASSIFIED` (causing teams to show `NEEDS_REVIEW` until you approve `TEAM_OWNED` vs `CENTRALLY_SCORED` in **Data Processing**).
- **Git Branch Note:** `d:\Help\Vanthorn\work\KPI\app` sits inside an uninitialized parent repo (`D:/Help/Vanthorn/work`) with no commits yet; no branch, commit, or push was executed to avoid affecting unrelated parent directories.

---

## 12. Live Migration Steps Requiring Your Explicit Approval

No live writes were executed against `TPTS_Data_Warehouse` (`<redacted-warehouse-spreadsheet-id>`) and no original source spreadsheets were modified. When you approve live migration:
1. Create a verified SHA-256 backup of `TPTS_Data_Warehouse` via **Settings -> Backup & Recovery**.
2. Run **Data Processing -> Sync to Data Warehouse Sheet -> Dry-Run Sync Preview** to review exact inserts/updates across the 10 `dw_*` worksheets.
3. Explicitly approve the reporting month for `KFP Executive KPI Dashboard 2026 November` in **Collect Data**.
4. Classify criteria (`TEAM_OWNED` vs `CENTRALLY_SCORED`) in **Data Processing**.
5. Execute **Sync Layers to Data Warehouse Sheet** to add the 3 new tabs (`dw_reporting_months`, `dw_criteria_classifications`, `dw_monthly_completion`) and updated columns to `TPTS_Data_Warehouse`.
