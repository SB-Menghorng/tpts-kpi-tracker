# User Requirements Document (URD)
## HC Team Performance Tracking System (TPTS)

**Version:** 1.0  
**Date:** 2026-12-12  
**Target User Persona:** Single Authorized System Administrator (`admin`)

---

## 1. User Persona & Access

| Persona | Scope | Capabilities |
| --- | --- | --- |
| **Admin (`admin`)** | Full application access | Signs in with a configured admin password; executes Step 1 (File Exploration & Verification), Step 2 (Worksheet Mapping Confirmation), and Step 3 (Team KPI Completion Dashboard); signs out cleanly. |

No multi-user registration, role management, or self-service account creation is required.

---

## 2. User Journeys & Requirements

### UJ-01: Admin Sign-In & Sign-Out
- As the **Admin**, I want to sign in using a masked password input so unauthorized users cannot access internal KPI tracking workflows.
- If I enter an incorrect password, I see a clear error message; after 5 consecutive failed attempts, sign-in is temporarily locked for 60 seconds.
- I can click **Sign Out** from the sidebar at any time to terminate my session.

### UJ-02: Step 1 — Source File Exploration & Verification
- As the **Admin**, I want to click **Scan Drive Folder** to discover all files in the configured Google Drive folder without modifying or moving any original files.
- I want to see system-suggested classifications (`Monthly File` with `YYYY-MM`, `Metadata File`, or `Other / Unknown`) marked as `PENDING` until I explicitly confirm them.
- I want to review, correct, add notes, check **Confirm**, and save verified records to the `source_file_registry` Google Sheet.
- After saving, I want immediate visual feedback (updated metrics, green `VERIFIED` badges, target worksheet name, and an **Open Google Sheet** button).

### UJ-03: Step 2 — Worksheet Mapping Confirmation (Monthly Files Only)
- As the **Admin**, I want Step 2 to list only files verified as `Monthly File` in Step 1.
- I want to click **Analyze Worksheets** to see a summary of all KPI worksheets with `<Unit> - <Club>` pre-filled and all teams automatically recommended (stopping at `TOTAL`).
- I want to either click **Confirm & Save All Worksheets** for bulk confirmation, or select any individual worksheet to inspect its 1-based row preview, adjust column letters (`Criteria`, `Target`, `Actual`, `Target Score`, `Actual Score`, `Weight`), adjust or add team row ranges, preview extracted teams with auto-calculated metrics (`% Achieve`, `Total Weighted`, `Max Weighted`), open the original Google Sheet tab directly, and confirm.

### UJ-04: Step 3 — Team KPI Completion Dashboard
- As the **Admin**, I want to click **Refresh Data** to retrieve the latest KPI values from all verified monthly files without repeating Step 1 or Step 2 confirmations.
- I want to see two separate progress bars per team:
  1. **KPI Setup Completion** (`Target Score` + `Weight`)
  2. **KPI Actual Completion** (`Actual Score`)
- I want to filter by **Year**, **View Mode** (`Monthly Detail` / `Yearly Overview`), **Month**, **Team**, and **Issue / Requirement**.
- I want to inspect missing criteria per team, view **Incomplete KPI Data** separately from **Validation Issues**, drill down from yearly progress into individual months, and review/verify flagged cross-month KPI criteria changes as valid.
