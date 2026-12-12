# Streamlit Community Cloud Deployment Guide

> **Safety Notice:** Do not deploy or populate production secrets without explicit stakeholder approval.

---

## 1. Repository & Runtime Requirements

- **Repository:** Git repository containing `app.py`, `requirements.txt`, `pyproject.toml`, `config/`, and `src/`.
- **Entrypoint:** `app.py`
- **Python Version:** Python 3.11 or 3.12 (recommended for Streamlit Community Cloud).
- **Dependencies:** Installed automatically from `requirements.txt`.
- **Excluded Files:** Ensure `.env`, `*service_account*.json`, `*client_secret*.json`, `data/evidence_store/`, and `data/backups/` are never committed (enforced by `.gitignore`).

---

## 2. Streamlit Secrets Configuration (`st.secrets` / Environment)

In Streamlit Community Cloud (**App Settings -> Secrets**), configure environment variables or TOML secrets (replace placeholders with real values only at deployment time):

```toml
TPTS_ENV = "production"
TPTS_STORAGE_BACKEND = "google_sheets"
TPTS_AUTH_PROVIDER = "google_oidc"
TPTS_REQUIRE_AUTH = "true"
TPTS_CACHE_TTL_SECONDS = "60"
TPTS_SESSION_TTL_MINUTES = "480"

TPTS_SPREADSHEET_NAME = "HC_Performance_Database"
TPTS_SPREADSHEET_ID = "<your-spreadsheet-id>"
GOOGLE_SERVICE_ACCOUNT_JSON = '''{ ... }'''

GOOGLE_OAUTH_CLIENT_ID = "<your-oauth-client-id>"
GOOGLE_OAUTH_CLIENT_SECRET = "<your-oauth-client-secret>"
GOOGLE_OAUTH_REDIRECT_URI = "https://<your-app-subdomain>.streamlit.app"
GOOGLE_OAUTH_ALLOWED_DOMAIN = "<your-corporate-domain.com>"

TPTS_EVIDENCE_PROVIDER = "google_drive"
GOOGLE_DRIVE_FOLDER_ID = "<your-private-drive-folder-id>"

TPTS_BACKUP_DIR = "./data/backups"
TPTS_BACKUP_RETENTION_DAYS = "30"
```

---

## 3. Google Cloud & Workspace Permissions

1. **Google OAuth Callback:** Add `https://<your-app-subdomain>.streamlit.app` to **Authorized redirect URIs** in Google Cloud Console -> Credentials -> OAuth 2.0 Client ID.
2. **Service Account -> Spreadsheet:** Share `HC_Performance_Database` with the service account `client_email` as **Editor**.
3. **Service Account -> Google Drive:** Share the private evidence folder (`GOOGLE_DRIVE_FOLDER_ID`) with the service account `client_email` as **Editor**. Do **not** enable public link sharing.

---

## 4. Post-Deployment Health Verification

1. Sign in via Google OIDC as a provisioned `Super Admin` or `HC Admin`.
2. Open **System Settings -> Operational Health**.
3. Click **Verify Live Connectivity** and confirm:
   - Google Sheets: `Connected and verified` (all 21 worksheets).
   - Google OAuth / OIDC: Active.
   - Evidence Storage (`google_drive`): Configured.
   - Application Version: `0.4.0-phase4`.
4. Run **System Settings -> Audit & Integrity -> Run Data Integrity Reconciliation** and confirm 0 errors.

---

## 5. Rollback Procedure

1. In Streamlit Community Cloud, revert to the previous known-good Git commit or pause the app.
2. Restore `HC_Performance_Database` from the latest verified SHA-256 backup snapshot (`BackupService.restore_backup(..., confirm_overwrite=True, dry_run=False)`) or Google Sheets **Version History** if any data corruption occurred.
3. Review `audit_logs` and `data_change_queue` before re-enabling user access.
