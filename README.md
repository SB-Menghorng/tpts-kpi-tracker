# HC Team Performance Tracking System (TPTS)

**Single-Admin KPI File Verification, Worksheet Mapping & Team Completion Dashboard**

TPTS is a Streamlit-based internal data governance and monitoring platform operated by a single authenticated `admin` account. It discovers KPI spreadsheets from Google Drive in strictly read-only mode, guides the Admin through file classification and worksheet-to-team mapping confirmation, and tracks team-level KPI Setup and Actual Completion across months and years.

---

## Core Workflow

1. **Admin Authentication (`src/pages/login.py`)**
   - Single-admin password login backed by salted PBKDF2-HMAC-SHA256 (`600,000` iterations) via Streamlit Secrets (`.streamlit/secrets.toml`) or `.env`.
   - Constant-time verification (`hmac.compare_digest`), session TTL expiration, and temporary lockout after 5 consecutive failed attempts.
2. **Step 1 — File Exploration & Verification (`src/pages/exploration.py`)**
   - Scans a configured Google Drive folder using strictly read-only scope (`drive.readonly`).
   - Suggests `Monthly File` (with `YYYY-MM`), `Metadata File`, or `Other / Unknown` without auto-verifying.
   - Persists Admin-confirmed records to the `source_file_registry` worksheet in Google Sheets.
3. **Step 2 — Worksheet Mapping Confirmation (`src/pages/worksheet_mapping.py`)**
   - Includes only files verified as `Monthly File` in Step 1.
   - Extracts `<Unit> - <Club>` from worksheet names, previews worksheet contents with 1-based row numbers, automatically detects team blocks stopping before `TOTAL`, extracts the 5 required KPI fields (`Target`, `Actual`, `Target Score`, `Actual Score`, `Weight`) + auto-calculated metrics (`% Achieve`, `Total Weighted Score`, `Maximum Weighted Score`), and supports both individual and bulk confirmation to `worksheet_mapping_registry`.
4. **Step 3 — Team KPI Completion Dashboard (`src/pages/dashboard.py`)**
   - Tracks **KPI Setup Completion** (`Target Score` + `Weight`) and **KPI Actual Completion** (`Actual Score`) with two separate progress bars per team.
   - Separates **Incomplete KPI Data** from **Validation Issues** (`Weight Sum != 100%`, `Invalid Numeric Value`).
   - Provides Monthly Detail and Yearly Overview with month drill-down, cross-month **KPI Criteria Consistency** alerts (with Admin verification persisted to `criteria_change_verifications`), and a non-destructive **Refresh Data** button.

---

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .streamlit\secrets.toml.example .streamlit\secrets.toml
```

Generate a strong PBKDF2-SHA256 admin password hash and place it in `.streamlit/secrets.toml` (git-ignored):

```powershell
python -c "from src.application.auth_service import AdminAuthService; print(AdminAuthService.hash_password('YourStrongPassword!'))"
```

Run the application:

```powershell
streamlit run app.py
```

---

## Verification

```powershell
python -m pytest -v
ruff check .
```

---

## Documentation

- [Business Requirements Document (BRD)](docs/brd/BRD.md)
- [User Requirements Document (URD)](docs/urd/URD.md)
- [Software Requirements Document (SRD)](docs/srd/SRD.md)
- [System Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Streamlit Community Cloud Deployment Guide](docs/deployment/STREAMLIT_CLOUD_DEPLOYMENT.md)
