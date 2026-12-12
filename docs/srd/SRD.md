# Software Requirements Document (SRD)
## HC Team Performance Tracking System (TPTS)

**Version:** 1.0  
**Date:** 2026-12-12

---

## 1. Functional Specifications

### 1.1 Single-Admin Authentication (`src/application/auth_service.py`, `src/core/session.py`)
- **Password Storage:** Salted PBKDF2-HMAC-SHA256 (`pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>`, default `600,000` iterations) read from `TPTS_ADMIN_PASSWORD_HASH` (or `TPTS_ADMIN_PASSWORD` for local fallback) via `st.secrets` / environment variables.
- **Verification:** Constant-time comparison (`hmac.compare_digest`). Fails closed if unconfigured.
- **Session Control:** Configurable TTL (`TPTS_SESSION_TTL_MINUTES`, default `480`), automatic session clearing on expiry, and 60-second lockout after 5 consecutive failed sign-in attempts.

### 1.2 Step 1 — File Exploration & Classification (`src/application/exploration_service.py`, `src/application/file_classifier.py`)
- **Drive Access:** Strictly read-only (`https://www.googleapis.com/auth/drive.readonly`).
- **Classification Enum:** `Monthly File`, `Metadata File`, `Other / Unknown`.
- **Month Format:** Normalized `YYYY-MM`. Verified `Monthly File` records require a valid `YYYY-MM` month; non-monthly records clear `confirmed_month`.
- **Persistence:** Upserted by `file_id` into `source_file_registry` using `valueInputOption="RAW"`. Reads defensively normalize legacy date-formatted months and skip malformed rows with warnings.

### 1.3 Step 2 — Worksheet Mapping & Extraction (`src/application/worksheet_mapping_service.py`, `src/infrastructure/kfp_worksheet_parser.py`)
- **Eligibility Filter:** Strictly `verification_status == VERIFIED` AND `confirmed_classification == Monthly File`.
- **Unit & Club Extraction:** Parsed from `<Unit> - <Club>` worksheet names (editable by Admin).
- **Automatic Team Block Detection:** Detects team headers in `Col A` or `Col B` and stops each block immediately before `TOTAL` rows (`suggest_team_blocks()`).
- **Extracted Fields (5 Required + Criteria):** `Criteria` (`Col B`), `Target` (`Col C`), `Actual` (`Col D`), `Target Score` (`Col E`), `Actual Score` (`Col F`), `Weight` (`Col H`).
- **Auto-Calculated Metrics (`compute_kpi_metrics()`):**
  - `% Achieve = round((actual_score / target_score) * 100, 2)` (when `target_score > 0`)
  - `Total Weighted Score = round(actual_score * weight_ratio, 2)`
  - `Maximum Weighted Score = round(target_score * weight_ratio, 2)`
- **Persistence:** Upserted by `(file_id, worksheet_name)` into `worksheet_mapping_registry` preserving both original extracted/recommended values and Admin-confirmed values.

### 1.4 Step 3 — Team KPI Completion Dashboard (`src/application/kpi_dashboard_service.py`)
- **KPI Setup Completion:** Criterion is complete iff `Target Score` and `Weight` are both valid numbers (`setup_pct = setup_completed / total_criteria * 100`).
- **KPI Actual Completion:** Criterion is complete iff `Actual Score` is a valid number (`actual_pct = actual_completed / total_criteria * 100`).
- **Issue Categorization:**
  - `Incomplete KPI Data`: `Missing Target Score`, `Missing Weight`, `Missing Actual Score`.
  - `Validation Issue`: `Invalid Numeric Value`, `Weight Sum != 100%` (tolerance `±0.5%`).
- **Yearly & Monthly Aggregation:** Groups by `(team_name, year)` while preserving every `TeamMonthlyCompletion` snapshot for month drill-down.
- **Criteria Consistency Detection:** Compares normalized criteria sets across consecutive months per team; flags additions/removals as `PENDING_REVIEW` until verified (`VERIFIED_VALID`) and persisted in `criteria_change_verifications`.
- **Non-Destructive Refresh:** `refresh_dashboard_data()` reads live worksheet values across verified monthly files without modifying `source_file_registry` or `worksheet_mapping_registry`.

---

## 2. Non-Functional & Security Requirements

- **Secret Hygiene:** `.env`, `.streamlit/secrets.toml`, `secret/`, `*service_account*.json`, `*.pem`, `*.key` excluded via `.gitignore`. Zero hardcoded IDs or credentials in source code or documentation.
- **Offline Testability:** All unit, service, repository, and Streamlit `AppTest` UI tests execute offline using `InMemory*` repositories and stubbed Google API clients.
- **Code Quality:** Python 3.11+ type annotations, Pydantic v2 validation, zero `ruff` lint errors.
