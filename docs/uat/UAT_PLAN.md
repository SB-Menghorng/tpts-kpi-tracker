# HC Team Performance Tracking System (TPTS) — UAT Plan

**Scope:** Controlled User Acceptance Testing for trusted HC data stewards using synthetic/test data prior to production cutover.

---

## 1. Synthetic Test Data Requirements

- **3 Units**, **5 Clubs**, **10 Teams**, **20 Users** (including 1 Inactive user `USR-020`).
- **Scoped Test Accounts**:
  - `Super Admin` (`GLOBAL`): `elena.rostova@hc-demo.local`
  - `HC Admin` (`GLOBAL`): `marcus.vance@hc-demo.local`
  - `Unit Manager` (`UNIT:UNIT-03`): `priya.nair@hc-demo.local`
  - `Club Manager` (`CLUB:CLUB-01`): `david.kim@hc-demo.local`
  - `Team Manager` (`TEAM:TEAM-02`): `hannah.abbott@hc-demo.local`
  - `Data Analyst` (`UNIT:UNIT-01`): `meiling.zhou@hc-demo.local`
  - `Viewer` (`TEAM:TEAM-01`): `olivia.bennett@hc-demo.local`
- **6 Months** of synthetic performance history (`2026-06` to `2026-11`).

---

## 2. UAT Test Cases (All 15 Workflows)

| ID | Workflow | Precondition / Actor | Steps | Expected Result |
| --- | --- | --- | --- | --- |
| **UAT-01** | Login & Logout | Valid active user; inactive user; unprovisioned email | Sign in via OIDC (or Dev Auth in UAT), verify session, click Sign Out; attempt login as inactive user. | Active user signs in and logs out cleanly; inactive or unprovisioned user is denied access. |
| **UAT-02** | Organization Structure | `HC Admin` | Navigate to Units, Clubs, Teams; search, filter, inspect details; create a test unit. | Hierarchy counts match; detail views accurate; new unit created and audited. |
| **UAT-03** | User & Team Membership | `HC Admin` | Open User Management, inspect multi-team user, provision a new test user with primary + secondary team. | Primary team & capacity % displayed accurately; duplicate email rejected. |
| **UAT-04** | Multiple Roles & Scopes | `HC Admin`, `Unit Manager`, `Club Manager` | Assign scoped role (`UNIT`/`CLUB`/`TEAM`); switch to scoped user and inspect visible teams. | Each manager sees only permitted Units/Clubs/Teams in their scope. |
| **UAT-05** | Team-Specific Criteria | `Team Manager` (`TEAM-02`), `HC Admin` | Compare criteria across two teams; add a draft criterion; approve criteria version when weights = 100%. | Different teams show distinct criteria; approval blocked if weight != 100%. |
| **UAT-06** | Monthly Report Creation | `Team Manager` (`TEAM-02`) | Select `TEAM-02` and open reporting month; enter summary and save draft. | Draft saved with `Draft` status and audit log entry. |
| **UAT-07** | Score Entry & Validation | `Team Manager` (`TEAM-02`) | Enter out-of-range score (> max); enter valid scores and save. | Out-of-range score rejected; valid weighted score calculated accurately. |
| **UAT-08** | Evidence Upload & Download | `Team Manager` (`TEAM-02`) | Upload valid PDF; attempt `.exe` or spoofed PDF; download uploaded PDF. | Valid PDF stored privately & downloadable; unsafe/spoofed files rejected. |
| **UAT-09** | Report Submission | `Team Manager` (`TEAM-02`) | Click Submit Report for Review; attempt second submission. | Status changes to `Submitted`; duplicate submission is blocked. |
| **UAT-10** | Review & Return | `Club Manager` (`CLUB-01`) | Open Review & Approval, inspect score breakdown & evidence, click Return for Revision with comment. | Status changes to `Returned`; team can edit & resubmit; review history updated. |
| **UAT-11** | Approval & Locking | `Club Manager` (`CLUB-01`) | Approve resubmitted report; attempt to edit report or delete evidence afterward. | Status becomes `Approved` (`is_locked=True`); post-approval edits/deletes blocked. |
| **UAT-12** | Dashboard & Analytics | `Data Analyst` (`UNIT-01`) | Open Dashboard and Performance Analytics; filter by month, unit, club, team. | KPIs and Plotly charts reflect only `UNIT-01` scope and update dynamically. |
| **UAT-13** | Audit History | `HC Admin` | Open System Settings -> Audit & Integrity. | All login, provision, submission, review, and evidence events appear in chronological order. |
| **UAT-14** | Backup & Recovery | `Super Admin` | Create Verified Snapshot Backup; run Dry-Run Restore; test integrity reconciliation. | Backup SHA-256 verified; dry-run restore validates counts; non-confirmed overwrite blocked. |
| **UAT-15** | Unauthorized Access Prevention | `Viewer` (`TEAM-01`) | Attempt to access Settings Provisioning/Backup, approve reports, or download `TEAM-02` evidence. | All unauthorized actions return `Access Denied` / `AuthorizationError`. |

---

## 3. Acceptance Criteria

1. 100% of UAT-01 through UAT-15 pass with zero Critical or High defects.
2. No unauthorized cross-unit, cross-club, or cross-team data exposure (including evidence downloads).
3. Operational Health dashboard reports `Connected and verified` for Google Sheets (when live) and valid SHA-256 backup status.

---

## 4. Defect Reporting Template

```markdown
- **Defect ID:** DEF-XXX
- **UAT Case:** UAT-XX
- **Severity:** Critical | High | Medium | Low
- **Actor Role & Scope:** e.g., Club Manager (CLUB-01)
- **Steps to Reproduce:**
  1. ...
- **Expected Result:** ...
- **Actual Result:** ...
- **Screenshot / Error Message (no secrets):** ...
```

---

## 5. UAT Results Sign-Off (Pending Execution)

| UAT Case | Tester | Date | Result (Pass/Fail) | Notes |
| --- | --- | --- | --- | --- |
| UAT-01 to UAT-15 | *Pending UAT* | *TBD* | *Pending* | *Awaiting explicit production/UAT environment approval* |
