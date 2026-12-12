# Production Operations Runbook & Activation Checklist

## 1. Google Sheets Provisioning Guide (`HC_Performance_Database`)

1. Create a blank Google Spreadsheet named `HC_Performance_Database`.
2. Share the spreadsheet (`Editor`) with the Service Account email (`client_email`).
3. Set `TPTS_STORAGE_BACKEND=google_sheets` and `TPTS_SPREADSHEET_ID=<id>` in `.env`.
4. Sign in as `Super Admin` or `HC Admin` and open **System Settings -> Provisioning & Schema**:
   - Click **Run Provisioning Dry-Run** to inspect missing worksheets, missing columns, and duplicate IDs.
   - Check **Confirm safe initialization** and click **Apply Safe Provisioning**.
   - **Safety Guarantee:** Provisioning only creates missing worksheets and initializes empty A1 headers. Existing data is never overwritten.

---

## 2. Evidence Storage Configuration

Binary evidence files are stored outside Google Sheets; only metadata (`EVD-...`, `sha256`, `size_bytes`, `storage_ref`) is written to `performance_evidence`.

- **Local Development (`TPTS_EVIDENCE_PROVIDER=local`):** Stores files under `TPTS_EVIDENCE_LOCAL_DIR` with path-traversal protection.
- **Google Drive (`TPTS_EVIDENCE_PROVIDER=google_drive`):**
  1. Enable **Google Drive API** in Google Cloud Console.
  2. Create a private Drive folder and share it with the Service Account (`Editor`). Never grant public (`anyone`) access.
  3. Set `GOOGLE_DRIVE_FOLDER_ID=<folder_id>`.
- **Google Cloud Storage (`TPTS_EVIDENCE_PROVIDER=gcs`):**
  1. Create a private GCS bucket with Uniform Bucket-Level Access and no public access.
  2. Grant the Service Account `roles/storage.objectAdmin` on that bucket only.
  3. Set `GCS_BUCKET_NAME=<bucket_name>`.

---

## 3. Backup & Recovery Guide

### Why Full Snapshots Instead of Row-Level Incremental Backups
Google Sheets API does not provide a native change-data-capture (CDC) log or row-level transaction sequence numbers. Therefore, TPTS uses **full 21-worksheet JSON snapshots with SHA-256 manifest verification** stored separately from the spreadsheet in `TPTS_BACKUP_DIR` (or an external cloud bucket).

### Backup Operations
- **Manual Backup:** **System Settings -> Backup & Recovery -> Create Verified Snapshot Backup**.
- **Scheduled Backup:** Configure an external cron/Cloud Scheduler job matching `TPTS_BACKUP_SCHEDULE_CRON` (`0 2 * * *`) to invoke `BackupService.create_backup()`.
- **Retention:** Controlled by `TPTS_BACKUP_RETENTION_DAYS` (default `30` days).
- **Restore Safety:** `BackupService.restore_backup()` verifies the SHA-256 manifest first, supports `dry_run=True`, and blocks execution unless `confirm_overwrite=True`.

---

## 4. Security & Access-Control Review Summary

- **Authentication:** `GoogleOIDCAuthProvider` validates verified emails and optional `GOOGLE_OAUTH_ALLOWED_DOMAIN`; `AuthService` rejects inactive or unprovisioned users and expired sessions.
- **Authorization & IDOR Prevention:** `AuthorizationService` enforces `PermissionCode` + `ScopeType` (`GLOBAL`, `UNIT`, `CLUB`, `TEAM`) in every application service, including evidence upload/download/delete.
- **File Upload Hardening:** `validate_evidence_file()` rejects path traversal (`..`, `/`, `\`), enforces size limits, checks extension allowlists, rejects executable signatures (`MZ`, `ELF`, `#!`), and verifies magic bytes rather than trusting client-supplied MIME types.
- **Secret Hygiene:** `.env` and `*service_account*.json` / `*client_secret*.json` are git-ignored; credentials and binary file contents are never written to logs.

---

## 5. Production Activation Checklist

- [ ] Google Cloud Project created with Sheets API & Drive/GCS API enabled.
- [ ] Service account JSON stored in secret manager (not in repo).
- [ ] `HC_Performance_Database` created, shared with Service Account, and provisioned via dry-run + apply.
- [ ] Google OAuth 2.0 Web Client configured with `GOOGLE_OAUTH_ALLOWED_DOMAIN`.
- [ ] `TPTS_STORAGE_BACKEND=google_sheets` and `TPTS_AUTH_PROVIDER=google_oidc` set in `.env`.
- [ ] Initial `Super Admin` user provisioned in `users` and `user_roles` worksheets.
- [ ] **System Settings -> Operational Health -> Verify Live Connectivity** reports `Connected and verified`.
- [ ] Initial verified backup snapshot created and tested.
