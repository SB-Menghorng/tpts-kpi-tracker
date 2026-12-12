# System Architecture — HC Team Performance Tracking System (TPTS)

**Version:** 2.0 (Clean Single-Admin 3-Step Architecture)  
**Date:** 2026-12-12

---

## 1. Layered Modular Monolith

TPTS separates presentation, application orchestration, domain contracts, persistence repositories, and external Google API integrations across five clear packages:

| Layer | Package / Files | Responsibility |
| --- | --- | --- |
| **Configuration** | `config/settings.py`, `.streamlit/secrets.toml.example`, `.env.example` | Typed `AppSettings` (Pydantic v2) loading from environment variables and `st.secrets`. Never hardcodes credentials or private resource IDs. |
| **Presentation** | `app.py`, `src/pages/{login,exploration,worksheet_mapping,dashboard}.py` | Streamlit UI for single-admin sign-in and the 3-step workflow. Never calls Google APIs directly. |
| **Core Session** | `src/core/session.py` | Session state lifecycle, TTL expiry enforcement, and brute-force lockout protection. |
| **Application** | `src/application/{auth_service,file_classifier,exploration_service,worksheet_mapping_service,kpi_dashboard_service}.py` | Business rules: PBKDF2-SHA256 authentication, filename classification, Drive/registry merging, worksheet annotation extraction, Setup/Actual completion math, issue classification, and cross-month criteria diffing. |
| **Domain Models** | `src/models/{source_file,worksheet_mapping,kpi_dashboard}.py` | Pydantic v2 entities, enums, and invariant validators. |
| **Repositories** | `src/repositories/{source_registry_repository,worksheet_mapping_repository,criteria_change_repository}.py` | Repository Pattern interfaces (`ABC`) with Google Sheets implementations and `InMemory*` implementations for 100% offline testing. |
| **Infrastructure** | `src/infrastructure/{google_credentials,drive_client,sheets_client,kfp_worksheet_parser}.py` | Shared service-account loader, strictly read-only Google Drive scanner (`drive.readonly`), Google Sheets client (title-first resolution, `RAW` value writes), and KFP stacked-block parser. |

---

## 2. End-to-End Data Flow

```mermaid
flowchart TD
    Auth["Admin Sign In<br/>PBKDF2-SHA256 via st.secrets / .env"] --> Step1
    Step1["Step 1: File Exploration & Verification<br/>DriveClient (drive.readonly) + FileClassifier"] --> Reg1["source_file_registry<br/>(Google Sheets)"]
    Reg1 --> Step2["Step 2: Worksheet Mapping Confirmation<br/>Verified Monthly Files Only<br/>Preview + Auto Team Blocks + 5 KPI Fields"]
    Step2 --> Reg2["worksheet_mapping_registry<br/>(Google Sheets)"]
    Reg1 --> Step3["Step 3: Team KPI Completion Dashboard<br/>Live Read-Only Refresh + Setup/Actual Progress<br/>Issues + Yearly Overview + Criteria Diff"]
    Reg2 --> Step3
    Step3 --> Reg3["criteria_change_verifications<br/>(Google Sheets)"]
```

---

## 3. Google Sheets Persistence Model

All persistence targets a single configured registry Google Spreadsheet (`TPTS_REGISTRY_SPREADSHEET_ID`) using title-first worksheet resolution and `valueInputOption="RAW"` to prevent date auto-formatting corruption:

1. **`source_file_registry`** (`TPTS_REGISTRY_SHEET_NAME`):
   - Keyed by `file_id`.
   - Columns: `file_id`, `file_name`, `mime_type`, `drive_url`, `folder_id`, `suggested_classification`, `suggested_month`, `detection_reason`, `confirmed_classification`, `confirmed_month`, `verification_status`, `verified_by`, `verified_at`, `notes`, `discovered_at`, `updated_at`.
2. **`worksheet_mapping_registry`** (`TPTS_MAPPING_SHEET_NAME`):
   - Keyed by `(file_id, worksheet_name)` — one row per worksheet containing all of its teams.
   - Columns: `file_id`, `file_name`, `reporting_month`, `worksheet_name`, `worksheet_gid`, `worksheet_url`, `recommended_unit`, `recommended_club`, `extracted_teams`, `confirmed_unit`, `confirmed_club`, `confirmed_teams`, `column_mapping_json`, `annotations_json`, `extracted_criteria_json`, `verification_status`, `confirmed_by`, `confirmed_at`, `notes`, `updated_at`.
3. **`criteria_change_verifications`** (`TPTS_CRITERIA_CHANGE_SHEET_NAME`):
   - Keyed by `(team_name.lower(), from_month, to_month)`.
   - Columns: `team_name`, `unit`, `club`, `from_month`, `to_month`, `added_criteria_json`, `removed_criteria_json`, `status`, `verified_by`, `verified_at`, `notes`.

---

## 4. Security Boundaries

- **Strictly Read-Only Source Access:** `DriveClient` requests only `https://www.googleapis.com/auth/drive.readonly`; original source files and KPI worksheets are never modified or moved.
- **Credential Hygiene:** `.env`, `.streamlit/secrets.toml`, `secret/`, `*service_account*.json`, and `*.pem`/`*.key` are git-ignored. No private keys, passwords, or internal Drive/Spreadsheet IDs are stored in source code or documentation.
- **Authentication Hardening:** PBKDF2-HMAC-SHA256 (`600,000` iterations) with constant-time `hmac.compare_digest`, fail-closed when unconfigured, configurable session TTL (default 480 min), and 60-second lockout after 5 consecutive failed sign-in attempts.
