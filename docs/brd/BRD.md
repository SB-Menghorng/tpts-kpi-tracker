# Business Requirements Document (BRD)
## HC Team Performance Tracking System (TPTS)

---

## 1. Document Control & Source Inventory

### 1.1 Document Metadata

| Attribute | Value |
| --- | --- |
| **Project Name** | HC Team Performance Tracking System (TPTS) |
| **Document Type** | Business Requirements Document (BRD) |
| **Version** | 2.0 (Updated to Reflect Implemented Single-Admin 3-Step System) |
| **Date** | 2026-12-12 |
| **Status** | Approved & Implemented on `master` |
| **Target Branch** | `master` |
| **Authoring Rule** | Consolidated exclusively from existing project documentation; zero invented requirements and zero modifications to existing source documents. |

### 1.2 Primary Source Documents (Traceability Registry)

All requirements, business rules, constraints, and identified gaps in this BRD trace directly to the following existing project documents:

| Source ID | File Path | Role in Consolidation |
| --- | --- | --- |
| **SRC-01** | `README.md` | Single-operator pipeline vision, 5-layer data architecture, navigation capabilities |
| **SRC-02** | `docs/architecture/MONTHLY_TEAM_DATA_WAREHOUSE_ANALYSIS.md` | Live data source audit (KFP KPI workbook, `360_v2`, `TPTS_Data_Warehouse`), data quality findings, business gaps, risks, and unanswered business decisions |
| **SRC-03** | `docs/architecture/MONTHLY_TEAM_DATA_WAREHOUSE_IMPLEMENTATION_REPORT.md` | Reporting-month verification rules, criteria ownership classification, deterministic monthly completion logic, warehouse layer definitions |
| **SRC-04** | `docs/architecture/SYSTEM_ARCHITECTURE.md` | Multi-user RBAC & 21-entity `HC_Performance_Database` domain model, security and concurrency boundaries |
| **SRC-05** | `docs/uat/UAT_PLAN.md` | 15 end-to-end business workflows, 7 user roles, scope isolation expectations, and acceptance criteria |
| **SRC-06** | `docs/operations/PRODUCTION_RUNBOOK.md` | Provisioning guarantees, evidence storage & file security rules, backup/recovery policy, access control, production readiness checklist |
| **SRC-07** | `docs/development/DEVELOPMENT_GUIDE.md` | Operational configuration, concurrency/caching expectations, backup practices, and PostgreSQL migration readiness |
| **SRC-08** | `docs/deployment/STREAMLIT_CLOUD_DEPLOYMENT.md` | Production environment governance, session duration, secret handling, health verification, and rollback procedures |
| **SRC-09** | `docs/database/postgres_schema.sql` | Formal business entity relationships, uniqueness constraints, and data domain constraints (e.g., capacity bounds, score bounds, period uniqueness) |

### 1.3 Purpose & Important Scope Notice

This BRD consolidates the business needs, expected outcomes, roles, workflows, rules, constraints, and unresolved decisions for TPTS to establish a clean foundation before rebuilding the system from scratch.

> [!IMPORTANT]
> **Two Operating Models Coexist in Existing Documentation:**
> Analysis of `SRC-01` through `SRC-09` shows that TPTS evolved across two distinct product models:
> - **Operating Model A (Multi-User Collaborative Performance Platform — `SRC-04`, `SRC-05`, `SRC-06`, `SRC-07`, `SRC-08`, `SRC-09`):** A multi-user, role-scoped system where teams manage criteria, submit monthly reports with scores and evidence, and managers review, return, approve, and lock reports in `HC_Performance_Database`.
> - **Operating Model B (Single-Operator Data Collection & Warehouse Pipeline — `SRC-01`, `SRC-02`, `SRC-03`):** A single-operator data operations platform (`TPTS_OPERATOR_EMAIL`) that ingests read-only team Google Spreadsheets (e.g., `KFP Executive KPI Dashboard` and `360_v2`), standardizes and cleans data, verifies reporting months, classifies criteria ownership, computes monthly team completion, and publishes verified datasets to `TPTS_Data_Warehouse` / production.
>
> This BRD documents the business requirements of **both** models faithfully and flags the architectural/product alignment decisions in **Section 9** rather than assuming which model (or hybrid) is desired for the new setup.

---

## 2. Executive Summary & Business Context

### 2.1 Business Overview

The **HC Team Performance Tracking System (TPTS)** is an internal Human Capital (HC) and organizational performance management platform designed to provide reliable, auditable, and traceable monthly tracking of team KPIs, submission completeness, and performance outcomes across Units, Clubs, and Teams (`SRC-01`, `SRC-02`, `SRC-04`, `SRC-05`).

### 2.2 Business Problems & Pain Points

Existing documentation identifies the following core business problems that TPTS must solve:

| Problem ID | Business Problem | Evidence / Impact | Source(s) |
| --- | --- | --- | --- |
| **BP-01** | **Missing & Conflicting Reporting Period Attribution** | None of the 17 live KFP team KPI worksheets contain a `Date`, `Month`, or `Period` column; the workbook title (`2026 November`) conflicts with internal date cells (`01-Sep-2026`), risking mislabeled snapshots and corrupted historical trends. | `SRC-02`, `SRC-03` |
| **BP-02** | **Lack of Historical Monthly Performance Ledger** | The operational KPI workbook is a single-period snapshot rather than a multi-month ledger; without explicit period keys, repeated collections risk overwriting prior months instead of building historical trends. | `SRC-02`, `SRC-03` |
| **BP-03** | **Fragmented & Inconsistent Team Naming Across Systems** | Three rosters diverge: `Setting` lists 90 teams (25 clubs), the 17 KPI tabs contain 87 team blocks, and the HR directory (`360_v2 / user`, 1,178 active employees) contains 74 canonical `(club, team)` pairs. Only 17 of 87 KPI teams (19.5%) match HR directly due to granularity differences, typos, and invisible Unicode characters (`\u200b`). | `SRC-02` |
| **BP-04** | **Unreliable Completion Measurement Due to Mixed Criteria Ownership** | Under a naive "100% of rows scored" rule, 0 of 87 teams appear complete because teams that completed all team-owned KPIs still have blank centrally scored rows (e.g., `Overall KFP Target of 12,000T`, `SOP`, `6S`). | `SRC-02`, `SRC-03` |
| **BP-05** | **Pervasive Raw Data Quality Defects** | Inspection of 626 KPI rows revealed 94 missing `Target Score` values, 52 non-numeric `Actual` entries (e.g., `'10 Time'`, `'8 Completed'`), 30 missing `Weight` values, mixed `% Achieve` formats, and 5 teams whose weights do not sum to 100% (including 200% merged-block anomalies). | `SRC-02`, `SRC-03` |
| **BP-06** | **Spreadsheet Governance, Concurrency & Access Risks** | Direct spreadsheet operations lack ACID transactions, referential integrity, row-level access control, and user-level audit attribution; manual edits can introduce orphan references, duplicate records, or unauthorized data exposure. | `SRC-04`, `SRC-06` |
| **BP-07** | **Disconnected Pipeline & Persistence Gaps** | Earlier iterations maintained parallel synthetic and real pipelines, with analytics not unified around verified warehouse data and local edits at risk of loss on restart unless explicitly persisted. | `SRC-02`, `SRC-03` |

### 2.3 Business Objectives & Expected Outcomes

| Objective ID | Business Objective | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **BO-01** | **Establish Trusted, Traceable Monthly KPI Data** | Every published production KPI record is traceable to its original source workbook, worksheet, row, collection batch, and publication/approval event without ever altering source spreadsheets. | `SRC-01`, `SRC-02`, `SRC-03` |
| **BO-02** | **Enable Accurate Monthly Submission Completeness Tracking** | Leadership and HC can accurately determine, for each verified reporting month, how many teams are Expected, Complete, Partial, Not Submitted, Needs Review, or Collection Failed—and track completion % over time. | `SRC-02`, `SRC-03` |
| **BO-03** | **Standardize Team Identity Across KPI & HR Directories** | Team names from operational KPI sheets are standardized against an approved canonical team crosswalk (linking KPI teams to HR directory teams) with zero unapproved guessing. | `SRC-02`, `SRC-03` |
| **BO-04** | **Enforce Data Quality & Audited Remediation** | Data quality issues (missing weights/targets, non-numeric values, weight anomalies) are surfaced systematically, cleaned via transparent rules or audited manual edits, and explicitly approved before production release. | `SRC-01`, `SRC-02`, `SRC-03` |
| **BO-05** | **Preserve Immutable Multi-Month History** | Monthly snapshots are stored immutably by verified reporting month so historical performance and submission trends can be analyzed reliably across months and years. | `SRC-02`, `SRC-03`, `SRC-05` |
| **BO-06** | **Enforce Governance, Access Control & Approval Integrity** | Access to data, approvals, evidence, and administrative actions is strictly controlled by authenticated identity and role/scope boundaries (or authorized single-operator control), with immutable post-approval locking and full audit trails. | `SRC-01`, `SRC-04`, `SRC-05`, `SRC-06` |
| **BO-07** | **Guarantee Safe Operations, Backup & Future Scalability** | Data integrity reconciliation, SHA-256 verified snapshot backups, dry-run previews before writes/restores, and storage-agnostic design protect operational continuity and allow future migration to a relational database (PostgreSQL). | `SRC-03`, `SRC-06`, `SRC-07`, `SRC-09` |

### 2.4 Scope Boundaries

#### In Scope (Per Existing Documentation)
- Read-only ingestion of team KPI spreadsheets and HR directory spreadsheets (`SRC-01`, `SRC-02`).
- 5-layer data lifecycle: Original Sources (read-only), Raw Collection, Staging & Processing, Validated Dataset, Production / Data Warehouse (`SRC-01`, `SRC-03`).
- Explicit reporting-month verification and approval governance (`SRC-03`).
- Team name standardization, issue detection, and persistent HR crosswalk approval (`SRC-02`, `SRC-03`).
- Criteria ownership classification (`TEAM_OWNED`, `CENTRALLY_SCORED`, `UNCLASSIFIED`) and deterministic monthly submission completeness tracking (`SRC-03`).
- Organizational hierarchy management (`Units -> Clubs -> Teams`), user & multi-team membership management, team-specific versioned KPI criteria, monthly performance report entry, evidence management, review/return/approval/locking workflow, and scoped analytics (`SRC-04`, `SRC-05`, `SRC-09`) — *subject to stakeholder confirmation on Operating Model A vs. B (see Section 9)*.
- Audit logging, data integrity reconciliation, safe schema provisioning, verified backup/recovery, and operational health checks (`SRC-01`, `SRC-06`, `SRC-08`).

#### Out of Scope / Explicitly Prohibited
- **Modifying original team-maintained source spreadsheets** — original sources must remain strictly read-only (`SRC-01`, `SRC-02`, `SRC-03`).
- **Automatic inference of reporting months or system-date fallback** when source date signals are missing or conflicting (`SRC-03`).
- **Automatic guessing of team name mappings** or automatic inference of criteria ownership from missing scores (`SRC-02`, `SRC-03`).
- **Storing binary evidence files inside Google Sheets** or granting public access to evidence storage (`SRC-06`, `SRC-08`).
- **Executing live production deployments, secret population, or destructive restores** without explicit stakeholder approval and confirmation (`SRC-03`, `SRC-06`, `SRC-08`).
- **Active PostgreSQL production runtime** (PostgreSQL DDL is documented as migration-readiness reference only, not active in current phases) (`SRC-07`, `SRC-09`).

---

## 3. Stakeholders & User Roles

### 3.1 Stakeholder Groups

| Stakeholder Group | Primary Interest & Business Needs | Source(s) |
| --- | --- | --- |
| **Executive Leadership / KFP Management** | Accurate monthly KPI completion visibility, historical submission trends, and trustworthy production performance metrics across the organization. | `SRC-02`, `SRC-03`, `SRC-05` |
| **Human Capital (HC) Operations / Data Stewards** | Centralized governance of organization structure, team criteria, HR directory alignment, data quality validation, auditability, and reliable production datasets. | `SRC-01`, `SRC-02`, `SRC-04`, `SRC-05` |
| **Authorized System Operator (Model B)** | End-to-end execution of source registration, read-only collection, month verification, cleaning, crosswalk/criteria approvals, and controlled production publishing. | `SRC-01`, `SRC-02`, `SRC-03` |
| **Unit, Club & Team Managers (Model A)** | Scoped visibility into their organizational units/clubs/teams; drafting, scoring, submitting, reviewing, returning, and approving monthly team performance reports. | `SRC-04`, `SRC-05` |
| **Data Analysts & Viewers (Model A)** | Scoped access to performance dashboards, KPI trends, and approved reports without unauthorized modification or cross-scope data exposure. | `SRC-04`, `SRC-05` |
| **System / Cloud Administrators** | Secure authentication setup, credential hygiene, non-destructive provisioning, backup/recovery verification, and operational health monitoring. | `SRC-06`, `SRC-07`, `SRC-08` |

### 3.2 User Roles & Access Models

#### Operating Model A — Multi-User RBAC Roles (`SRC-04`, `SRC-05`)

| Role | Documented Scope(s) | Business Responsibilities |
| --- | --- | --- |
| **Super Admin** | `GLOBAL` | Full system administration, initial provisioning, verified snapshot backups, dry-run and confirmed restores, reconciliation, and system configuration. |
| **HC Admin** | `GLOBAL` | Manage organization hierarchy (`Units`, `Clubs`, `Teams`), provision users and multi-team memberships, assign scoped roles, approve team criteria versions, inspect audit history, and run provisioning/reconciliation. |
| **Unit Manager** | `UNIT` | Scoped visibility and oversight across all Clubs and Teams within their assigned Unit(s). |
| **Club Manager** | `CLUB` | Scoped visibility across Teams within their assigned Club(s); review submitted team reports, inspect scores and evidence, return reports for revision with comments, or approve and lock reports. |
| **Team Manager** | `TEAM` | Manage team-specific draft criteria, create monthly report drafts, enter scores, upload/download supporting evidence, submit reports for review, and revise returned reports. |
| **Data Analyst** | Scoped (e.g., `UNIT`) | View dashboards and performance analytics filtered by month, unit, club, and team strictly within assigned organizational scope. |
| **Viewer** | Scoped (e.g., `TEAM`) | Read-only access within assigned scope; explicitly blocked from administrative settings, approvals, and out-of-scope evidence downloads. |

#### Operating Model B — Single-Operator Role (`SRC-01`, `SRC-02`, `SRC-03`)

| Role | Access Boundary | Business Responsibilities |
| --- | --- | --- |
| **Authorized Operator (`TPTS_OPERATOR_EMAIL`)** | Exclusive single-owner access | Sole authorized operator who registers read-only sources, triggers data collection, verifies and approves reporting months, executes cleaning/manual edits, approves HR team crosswalks and criteria ownership classifications, previews diffs, publishes to production / syncs the Data Warehouse, and manages backups and audit logs. |

---

## 4. Business Processes & Operational Workflows

### 4.1 Process Track 1: Single-Operator Data Pipeline & Monthly Warehouse Lifecycle (`SRC-01`, `SRC-02`, `SRC-03`)

```mermaid
flowchart TD
    S1["1. Register & Validate Sources<br/>Read-only team KPI & HR spreadsheets"] --> S2["2. Collect Raw Data<br/>Immutable snapshots, checksums, per-tab isolation"]
    S2 --> S3["3. Inspect & Verify Reporting Month<br/>Detect title vs. internal date conflicts"]
    S3 --> S4["4. Standardize & Clean in Staging<br/>Team matching, auto-cleaning, issue detection"]
    S4 --> S5["5. Operator Governance & Remediation<br/>Approve HR crosswalk, classify criteria ownership, manual edits"]
    S5 --> S6["6. Compute Monthly Team Completion<br/>Deterministic status per expected team"]
    S6 --> S7{"Reporting Month Verified<br/>& Data Approved?"}
    S7 -- "No" --> S8["Block Production Release<br/>Display Provisional Warning on Dashboard"]
    S7 -- "Yes" --> S9["7. Dry-Run Diff Preview & Confirmation<br/>Review exact inserts, updates, unchanged counts"]
    S9 --> S10["8. Publish to Production / Sync Warehouse<br/>Full lineage, audit log, reconciliation"]
```

### 4.2 Process Track 2: Collaborative Monthly Performance Report Lifecycle (`SRC-04`, `SRC-05`, `SRC-09`)

```mermaid
flowchart TD
    P1["1. Setup Org & Users<br/>Units, Clubs, Teams, Scoped Roles, Capacities"] --> P2["2. Define & Approve Team Criteria<br/>Criteria versions must total 100% weight"]
    P2 --> P3["3. Open Reporting Period<br/>Unique YYYY-MM period with due date"]
    P3 --> P4["4. Draft Monthly Report<br/>Team Manager enters scores & uploads evidence"]
    P4 --> P5["5. Submit Report for Review<br/>Status: Draft -> Submitted (blocks duplicates)"]
    P5 --> P6["6. Manager Review<br/>Inspect weighted breakdown & evidence"]
    P6 --> P7{"Review Decision"}
    P7 -- "Return for Revision" --> P8["Status: Returned<br/>Comment logged; Team edits & resubmits"]
    P8 --> P5
    P7 -- "Approve" --> P9["Status: Approved & Locked<br/>Post-approval edits & evidence deletion blocked"]
    P9 --> P10["7. Scoped Dashboards & Analytics<br/>Dynamic KPIs & trend views by scope"]
```

### 4.3 Process Track 3: Governance, Audit, Backup & Recovery (`SRC-06`, `SRC-07`, `SRC-08`)

1. **Schema Provisioning:** Run non-destructive dry-run inspection (missing worksheets, missing columns, duplicate IDs) -> explicitly confirm safe initialization -> create missing structures only without overwriting existing data (`SRC-06`).
2. **Audit & Data Integrity Reconciliation:** Log all authentication, provisioning, collection, submission, review, classification, publishing, and evidence events chronologically; run reconciliation to detect orphan references, duplicate emails, unbalanced weights, or interrupted multi-sheet operations (`SRC-04`, `SRC-05`, `SRC-06`, `SRC-07`).
3. **Backup & Recovery:** Generate full snapshot backups with SHA-256 manifest verification (manual or scheduled daily with configurable retention); validate restores via SHA-256 check and dry-run before requiring explicit overwrite confirmation (`SRC-05`, `SRC-06`, `SRC-08`).

---

## 5. Functional Requirements

### 5.1 Domain A — Source Management & Read-Only Data Collection

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-A01** | **Source Registry Management:** The system shall allow registering, editing, enabling/disabling, and testing connectivity for external Google Spreadsheet data sources with per-source column mappings and reporting-month associations. | Only validated, enabled sources are collected; multi-workbook historical and monthly sources can be managed centrally. | `SRC-01`, `SRC-02` |
| **FR-A02** | **Strict Read-Only Source Access:** The system shall collect data from original team KPI spreadsheets and HR directory spreadsheets in strictly read-only mode and shall never write to or alter source workbooks. | Team-maintained workbooks remain untouched and protected from pipeline side effects. | `SRC-01`, `SRC-02`, `SRC-03` |
| **FR-A03** | **Structured Source Parsing:** The system shall ingest both stacked-block team KPI worksheets (including team headers, criteria rows, targets, actuals, scores, achievement %, and weights) and flat-table directory/operational worksheets (such as `Setting` and `360_v2 / user`). | Real-world KFP workbooks (including Apple Numbers export artifacts such as trailing spaces and zero-width characters) are parsed accurately. | `SRC-02`, `SRC-03` |
| **FR-A04** | **Immutable Raw Collection Snapshots:** Every collection run (all enabled sources or selected sources) shall create an immutable collection batch and raw record snapshots with deterministic identifiers and record checksums. | Full historical auditability and duplicate prevention within the same reporting period. | `SRC-01`, `SRC-02`, `SRC-03` |
| **FR-A05** | **Schema Change & Failure Isolation:** Collection runs shall detect schema changes in source sheets and isolate per-source or per-worksheet retrieval failures so one failed tab does not abort or misclassify unrelated teams. | Failed teams remain visible as `COLLECTION_FAILED` rather than silently disappearing or appearing as `NOT_SUBMITTED`. | `SRC-01`, `SRC-02`, `SRC-03` |

### 5.2 Domain B — Reporting Period & Month Governance

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-B01** | **Reporting Period Management (Model A):** The system shall support defined monthly reporting periods (`YYYY-MM`, year, due date, status) with at most one performance report per team per month. | Structured monthly submission cycles without duplicate team reports. | `SRC-04`, `SRC-09` |
| **FR-B02** | **Explicit Reporting-Month Binding (Model B):** Every collected batch, raw KPI record, cleaned KPI record, and monthly completion record shall be explicitly bound to a `reporting_month` (`YYYY-MM` or `UNVERIFIED`) included in stable record keys. | Collecting the same workbook for different months preserves historical snapshots without overwriting prior months. | `SRC-02`, `SRC-03` |
| **FR-B03** | **Source Date Signal Inspection & Conflict Detection:** The system shall inspect source date signals (e.g., workbook title vs. `Setting` date column) and flag conflicts (`UNVERIFIED`, `CONFLICTING`, `VERIFIED`) without automatically selecting a month or falling back to system date. | Prevents silent mislabeling of monthly data when source metadata disagrees. | `SRC-02`, `SRC-03` |
| **FR-B04** | **Explicit Reporting-Month Approval & Production Gate:** The operator shall explicitly review and approve the reporting month for a source/batch with an audit trail; unverified or conflicting months shall display a provisional warning on dashboards and be blocked from production publishing. | Only period-verified data enters production reporting. | `SRC-03` |

### 5.3 Domain C — Organization Structure, Directory & Team Standardization

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-C01** | **Organizational Hierarchy Management (Model A):** The system shall maintain a three-tier organizational hierarchy (`Units -> Clubs -> Teams`) with unique codes, leads/managers, target headcount, status, search, and filtering. | Accurate organizational rollups and scoped access enforcement. | `SRC-04`, `SRC-05`, `SRC-09` |
| **FR-C02** | **User & Multi-Team Membership Management (Model A):** The system shall provision users with unique employee codes and emails, assign primary Unit/Club, and support multi-team memberships with a primary team flag and capacity percentage (10%–100%). | Reflects real-world cross-team allocations while preventing duplicate user accounts. | `SRC-04`, `SRC-05`, `SRC-09` |
| **FR-C03** | **HR Canonical Directory Ingestion (Model B):** The system shall ingest active employee team/club assignments from the authoritative HR directory (`360_v2 / user`) to maintain a deduplicated canonical HR team registry. | Provides a consistent HR reference baseline for cross-system team alignment. | `SRC-02`, `SRC-03` |
| **FR-C04** | **Strict Team-Name Standardization & HR Crosswalk:** The system shall match KPI team names against the organization registry and HR canonical teams without guessing, categorizing mappings as `Exact`, `Needs Review`, or `Unmapped`, detecting naming anomalies/invisible characters, and persisting explicit operator crosswalk approvals across future collections. | Eliminates manual re-mapping each month and resolves the 80.5% naming divergence cleanly. | `SRC-02`, `SRC-03` |

### 5.4 Domain D — KPI Criteria Governance & Ownership Classification

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-D01** | **Criteria Templates & Team-Specific Versioned Criteria (Model A):** The system shall support reusable criteria templates and team-specific KPI criteria (category, scoring method, max score, weight %) grouped into approved, versioned criteria sets (`criteria_versions`). | Different teams can be evaluated on tailored KPIs while preserving historical criteria versions on past reports. | `SRC-04`, `SRC-05`, `SRC-09` |
| **FR-D02** | **100% Weight Approval Gate (Model A):** Approving a team's criteria version shall be blocked unless the total weight of active criteria equals exactly 100%. | Guarantees mathematically valid weighted performance scoring. | `SRC-04`, `SRC-05` |
| **FR-D03** | **Criteria Ownership Classification (Model B):** The system shall maintain an auditable catalog classifying each KPI criterion as `TEAM_OWNED`, `CENTRALLY_SCORED`, or `UNCLASSIFIED` (default), supporting single/bulk operator approval, non-binding suggestions, and classification history—with zero automatic inference from missing scores. | Prevents teams from being falsely marked incomplete due to centrally scored corporate KPIs (e.g., `Overall KFP Target`, `SOP`, `6S`). | `SRC-02`, `SRC-03` |

### 5.5 Domain E — Data Cleaning, Validation & Audited Corrections

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-E01** | **Automated Standardization & Cleaning:** The system shall apply transparent, trackable automated cleaning rules (`auto_rule`) in staging to normalize formatting (e.g., mixed percentage formats, invisible Unicode characters, whitespace) while preserving original raw values. | Consistent analytical datasets without losing raw source fidelity. | `SRC-01`, `SRC-02` |
| **FR-E02** | **Data Quality Issue Detection:** The system shall detect and report validation issues including missing weights, missing target scores, non-numeric actuals, out-of-range scores, team weight sums not equal to 100%, and unresolved team names. | Operator can target remediation directly to affected teams and rows. | `SRC-01`, `SRC-02`, `SRC-03` |
| **FR-E03** | **Audited Manual Corrections & Approval:** The system shall allow authorized manual edits (`manual_edit`) to staged records with audit logging and require explicit approval before data advances to the Validated Dataset layer. | Human corrections are controlled, traceable, and separated from raw snapshots. | `SRC-01` |

### 5.6 Domain F — Monthly Completion & Performance Report Workflows

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-F01** | **Deterministic Monthly Team Completion Engine (Model B):** For each reporting month, the system shall compute per-team completion metrics (expected criteria count, completed count, completion %) and assign a single non-overlapping status using strict precedence: `COLLECTION_FAILED` > `NEEDS_REVIEW` > `COMPLETE` > `PARTIAL` > `NOT_SUBMITTED`. | Unambiguous, auditable monthly submission status for every expected team. | `SRC-03` |
| **FR-F02** | **Monthly Performance Report Drafting & Scoring (Model A):** Team Managers shall create/edit monthly draft reports, enter criterion scores with range validation (`0` to max score), and view automatically calculated weighted contributions and overall score (0–100). | Accurate, validated monthly self-reporting per team. | `SRC-04`, `SRC-05`, `SRC-09` |
| **FR-F03** | **Supporting Evidence Management (Model A):** Users shall upload, validate, store privately (outside spreadsheets), and download supporting evidence files linked to reports/criteria, with metadata (`sha256`, file size, uploader, timestamp) tracked and unsafe/spoofed files rejected. | Verifiable proof of KPI achievement with strict security and privacy controls. | `SRC-04`, `SRC-05`, `SRC-06`, `SRC-09` |
| **FR-F04** | **Submission, Review, Return, Approval & Locking (Model A):** Team Managers shall submit draft reports (`Draft -> Submitted`, blocking duplicate submissions); authorized reviewers shall inspect score breakdowns and evidence, either returning reports with comments (`Returned`, enabling revision and resubmission) or approving and locking them (`Approved`, `is_locked = True`), blocking all subsequent edits and evidence deletions. | Enforces formal sign-off accountability and post-approval record immutability. | `SRC-04`, `SRC-05`, `SRC-09` |

### 5.7 Domain G — Production Publishing, Data Warehouse & Lineage

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-G01** | **Dry-Run Diff Preview & Confirmed Publishing:** Before writing to production or syncing warehouse layers, the system shall preview exact insert, update, and unchanged record counts and require explicit operator confirmation. | Prevents accidental bulk overwrites or unintended production mutations. | `SRC-01`, `SRC-03` |
| **FR-G02** | **End-to-End Traceability & Lineage:** Every production / cleaned warehouse record shall maintain full lineage back to its raw record ID, source spreadsheet, source worksheet, row number, original team name, record checksum, collection batch ID, and publication batch ID. | Any published metric can be audited back to its exact origin. | `SRC-01`, `SRC-02` |
| **FR-G03** | **Persistent State & Startup Hydration:** Approved crosswalks, criteria classifications, reporting-month approvals, and historical batches shall persist in the configured backing store and hydrate cleanly on startup/demand without requiring manual re-entry across sessions. | Eliminates data loss across application restarts and supports backward-compatible warehouse evolution. | `SRC-02`, `SRC-03` |

### 5.8 Domain H — Dashboards, Analytics & Reporting

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-H01** | **Monthly Completion & Pipeline Dashboard (Model B):** The Home dashboard shall display selected reporting month (with provisional warning if unverified), Expected Teams, Complete Teams, Completion %, Partial, Not Submitted, Needs Review, Collection Failed, status distribution chart, historical completion trend chart, filterable Monthly Team Progress table, data quality overview, and collection execution history. | Single-glance operational visibility into monthly KPI collection and submission health. | `SRC-01`, `SRC-03` |
| **FR-H02** | **Scoped Performance Analytics (Model A):** Authorized users shall view KPIs and interactive charts filtered by month, unit, club, and team, strictly constrained to their permitted organizational scope. | Decision-makers see relevant performance trends without cross-scope data leakage. | `SRC-05` |

### 5.9 Domain I — Security, Auditability, Provisioning & Recovery

| Req ID | Requirement Description | Expected Business Outcome | Source(s) |
| --- | --- | --- | --- |
| **FR-I01** | **Authentication & Access Denial:** The system shall authenticate users via verified identity (Google OIDC with optional corporate domain restriction in production; dev auth only in local development), enforce session expiration, and deny access to inactive, unprovisioned, or unauthorized users. | Prevents unauthorized access to internal performance data. | `SRC-01`, `SRC-05`, `SRC-06`, `SRC-08` |
| **FR-I02** | **Authorization & Scope Isolation:** Every application action—including viewing dashboards, modifying data, approving reports, running admin tasks, and downloading evidence—shall enforce role permissions and organizational scope (or single-operator identity), preventing insecure direct object references (IDOR). | Zero unauthorized cross-unit, cross-club, or cross-team exposure. | `SRC-04`, `SRC-05`, `SRC-06` |
| **FR-I03** | **Chronological Audit Trail:** The system shall record chronological audit entries (timestamp, actor, action, entity type/ID, scope, details) for all logins, provisioning, collections, submissions, reviews, classifications, approvals, evidence operations, and publications. | Complete operational accountability and compliance traceability. | `SRC-01`, `SRC-04`, `SRC-05`, `SRC-09` |
| **FR-I04** | **Safe Schema Provisioning & Integrity Reconciliation:** Administrators shall be able to run a provisioning dry-run and apply safe initialization (creating missing structures only, never overwriting existing data) and run automated data integrity reconciliation to detect orphan references, duplicate emails, unbalanced weights, or pending/failed queued operations. | Safe environment setup and proactive detection of corruption or manual-edit drift. | `SRC-04`, `SRC-06`, `SRC-07`, `SRC-08` |
| **FR-I05** | **Verified Backup, Restore & Operational Health:** Administrators shall create full snapshot backups with SHA-256 manifest verification, run dry-run restores, execute confirmation-gated restores, and verify live connectivity/health of storage, authentication, and evidence integrations. | Reliable disaster recovery and verified production readiness. | `SRC-01`, `SRC-05`, `SRC-06`, `SRC-08` |

---

## 6. Business Rules Catalog

| Rule ID | Business Rule Statement | Source(s) |
| --- | --- | --- |
| **BR-01** | **Source Immutability:** Original team-maintained Google Spreadsheets and HR directories are strictly read-only and must never be modified by TPTS. | `SRC-01`, `SRC-02`, `SRC-03` |
| **BR-02** | **No Automatic Reporting Month Selection:** TPTS must never auto-select a reporting month when date signals conflict or infer a reporting month from the system clock. | `SRC-03` |
| **BR-03** | **Production Release Month Gate:** Production publishing is blocked if `reporting_month` is `UNVERIFIED` or does not match an explicitly `VERIFIED` reporting-month approval record. | `SRC-03` |
| **BR-04** | **Strict Team Standardization:** Team name matching must not guess mappings; non-exact matches require explicit operator approval via the team crosswalk. | `SRC-02` |
| **BR-05** | **No Inferred Criteria Ownership:** All newly discovered KPI criteria default to `UNCLASSIFIED`; ownership (`TEAM_OWNED` vs. `CENTRALLY_SCORED`) must never be inferred from missing scores. | `SRC-03` |
| **BR-06** | **Deterministic Monthly Completion Precedence:** Team monthly completion status must be evaluated in strict non-overlapping order: (1) `COLLECTION_FAILED` (source tab failed retrieval; never counted as `NOT_SUBMITTED`), (2) `NEEDS_REVIEW` (any `UNCLASSIFIED` criterion, invalid `TEAM_OWNED` score `< 0` or `> target_score`, zero `TEAM_OWNED` criteria, or unresolved team name), (3) `COMPLETE` (100% of applicable `TEAM_OWNED` criteria have valid `Actual Score`), (4) `PARTIAL` (>= 1 applicable `TEAM_OWNED` criterion completed with others missing), (5) `NOT_SUBMITTED` (0 applicable `TEAM_OWNED` criteria completed and no blockers). | `SRC-03` |
| **BR-07** | **Centrally Scored Criteria Exclusion:** `CENTRALLY_SCORED` criteria are excluded from the team completion denominator so teams are evaluated fairly on team-owned KPIs. | `SRC-02`, `SRC-03` |
| **BR-08** | **Criteria Weight Sum Validation:** A team's criteria version cannot be approved unless total criteria weights equal exactly 100% (Model A); in collected KPI data, team blocks whose weights do not sum to 100% are flagged as data quality issues (Model B). | `SRC-02`, `SRC-05` |
| **BR-09** | **Score Bounds Validation:** Achieved/actual scores cannot be negative or exceed the criterion's maximum/target score; overall report scores must fall between `0` and `100`. | `SRC-03`, `SRC-05`, `SRC-09` |
| **BR-10** | **Single Report Per Team Per Month:** At most one monthly performance report may exist for a given `(team_id, month)` pair. | `SRC-09` |
| **BR-11** | **No Duplicate Submissions:** Once a monthly report is in `Submitted` status, duplicate submission attempts must be blocked. | `SRC-05` |
| **BR-12** | **Post-Approval Locking:** Once a report is `Approved`, it is locked (`is_locked = True`); all subsequent edits to the report and deletions of its evidence must be blocked. | `SRC-05` |
| **BR-13** | **Unique Identity & Capacity Bounds:** User emails and employee codes must be unique; team membership capacity must be between `10%` and `100%`; a user cannot be duplicated in the same team. | `SRC-05`, `SRC-09` |
| **BR-14** | **Active User Gate:** Inactive or unprovisioned users must be denied login access. | `SRC-05`, `SRC-06` |
| **BR-15** | **Stable Identifier Discipline:** All persisted records must use stable string IDs (never spreadsheet row numbers) and optimistic concurrency version numbers (`version >= 1`). | `SRC-04`, `SRC-09` |
| **BR-16** | **Evidence Security & Privacy:** Binary evidence must be stored outside spreadsheets in private storage (never public); uploads must reject path traversal (`..`, `/`, `\`), oversized files, disallowed extensions, executable signatures (`MZ`, `ELF`, `#!`), and spoofed magic bytes. | `SRC-05`, `SRC-06`, `SRC-08` |
| **BR-17** | **Non-Destructive Provisioning:** Schema provisioning may only create missing worksheets and empty headers; it must never overwrite existing data. | `SRC-06` |
| **BR-18** | **Verified & Confirmed Restores:** Backup restoration must verify the SHA-256 manifest first, support dry-run validation, and block execution unless overwrite is explicitly confirmed. | `SRC-05`, `SRC-06` |

---

## 7. Non-Functional Requirements

| NFR ID | Category | Requirement | Source(s) |
| --- | --- | --- | --- |
| **NFR-01** | **Security — Authentication** | Production deployments must enforce verified Google OIDC authentication (`TPTS_REQUIRE_AUTH=true`), restrict sign-in to an allowed corporate domain when configured (`GOOGLE_OAUTH_ALLOWED_DOMAIN`), and enforce session expiration (480 minutes documented default). | `SRC-06`, `SRC-08` |
| **NFR-02** | **Security — Secret Hygiene** | Plaintext passwords, `.env` files, OAuth tokens, and service-account/client-secret JSON files must never be committed to version control, stored in spreadsheets, or written to application logs. | `SRC-04`, `SRC-06`, `SRC-08` |
| **NFR-03** | **Security — Data Isolation** | Zero unauthorized cross-unit, cross-club, or cross-team data or evidence exposure is permitted across all views and downloads. | `SRC-05`, `SRC-06` |
| **NFR-04** | **Data Integrity** | Application-layer validation, duplicate-ID checks, optimistic concurrency (`version`), immutable raw snapshots, and reconciliation checks must mitigate the absence of ACID transactions and foreign keys in Google Sheets. | `SRC-04`, `SRC-06` |
| **NFR-05** | **Reliability & Resilience** | External spreadsheet API integrations must handle transient failures and rate limits gracefully (batching, caching, exponential backoff) and isolate per-tab/per-source errors during collection and sync. | `SRC-02`, `SRC-03`, `SRC-04` |
| **NFR-06** | **Backup & Recovery** | Full verified snapshot backups (with SHA-256 manifest) must be supported manually and on a daily schedule (`0 2 * * *` documented) with configurable retention (30 days default), complemented by Google Sheets native version history and rollback procedures. | `SRC-06`, `SRC-07`, `SRC-08` |
| **NFR-07** | **Scale & Performance** | The system must comfortably support current monthly KFP scale (~87 teams, ~626 KPI rows/month, ~7,512 rows/year across 3–5+ years within Google Sheets' 10M-cell limit) and support caching (`TPTS_CACHE_TTL_SECONDS=60`+) to stay within Google Sheets API quotas (60 writes/min/user) for up to 100+ concurrent users if deployed multi-user. | `SRC-02`, `SRC-07` |
| **NFR-08** | **Portability & Future Migration** | Business logic and UI must remain decoupled from persistence storage so migrating from Google Sheets to PostgreSQL requires no changes to business workflows. | `SRC-04`, `SRC-07`, `SRC-09` |
| **NFR-09** | **Operability & Observability** | The system must expose an Operational Health view verifying live connectivity for storage, auth, and evidence providers, plus dry-run previews prior to provisioning, warehouse sync, or restore operations. | `SRC-03`, `SRC-06`, `SRC-08` |
| **NFR-10** | **Quality Verification** | Prior to production cutover, 100% of applicable UAT workflows must pass with zero Critical or High defects, and automated tests must run offline without live credentials. | `SRC-05`, `SRC-07` |

---

## 8. Constraints & External Dependencies

### 8.1 Data Source Constraints
- **Apple Numbers Export Artifacts:** The live KFP workbook (`KFP Executive KPI Dashboard 2026 November`) was exported from Apple Numbers, introducing trailing spaces in worksheet names (e.g., `'Production - Finished Products '`), invisible Unicode characters (`\u200b`) in Khmer team names, placeholder cells (`'0.00'`) on header rows, and stacked team blocks without date columns (`SRC-02`, `SRC-03`).
- **Single-Period Source Snapshots:** Current KFP workbooks contain no historical multi-month ledger; historical tracking requires ingesting separate monthly workbooks (if available) or accumulating snapshots going forward (`SRC-02`).

### 8.2 Platform & Storage Constraints
- **Google Sheets Limitations:** Google Sheets does not support ACID transactions, native foreign keys, unique constraints, row-level security, or native change-data-capture (CDC) logs (`SRC-02`, `SRC-04`, `SRC-06`).
- **API Quotas:** Google Sheets API imposes per-minute read/write quotas (60 writes/min/user), constraining naive full-sheet write patterns as historical datasets grow beyond 5,000+ rows (`SRC-02`, `SRC-07`).
- **Manual Spreadsheet Edits:** Direct manual edits to backend spreadsheets bypass application RBAC and cannot be attributed to individual application users; spreadsheet editor access must be restricted to trusted data stewards and the service account (`SRC-04`, `SRC-06`, `SRC-08`).

### 8.3 Governance & Operational Constraints
- **Stakeholder Approval Gate:** No live writes to production spreadsheets, no production secret population, and no production deployment may occur without explicit stakeholder approval (`SRC-03`, `SRC-08`).

### 8.4 External Dependencies
- **Google Workspace / Google Cloud:** Google Sheets API v4, Google Drive API (or Google Cloud Storage for evidence), Google OAuth 2.0 / OIDC (`SRC-02`, `SRC-06`, `SRC-08`).
- **External Spreadsheets:**
  - Primary KPI Source: `KFP Executive KPI Dashboard` (`SRC-02`).
  - HR Directory Source: `360_v2` (`user` tab) (`SRC-02`).
  - Centralized Target Storage: `TPTS_Data_Warehouse` and/or `HC_Performance_Database` (`SRC-01`, `SRC-02`, `SRC-04`).

---

## 9. Conflicts, Ambiguities, Missing Information & Open Questions

To avoid assumptions or invented requirements before rebuilding from scratch, all conflicts and gaps discovered across `SRC-01` through `SRC-09` are documented below.

### 9.1 Documented Conflicts Requiring Stakeholder Resolution

| Conflict ID | Topic | Conflicting Documentation | Impact on Rebuild |
| --- | --- | --- | --- |
| **CONFLICT-01** | **Target Operating Model (Single-Operator vs. Multi-User RBAC)** | `SRC-01`, `SRC-02`, `SRC-03` define TPTS as a **Single-Operator Data Pipeline** (`TPTS_OPERATOR_EMAIL`) collecting external KFP sheets; `SRC-04`, `SRC-05`, `SRC-06`, `SRC-08`, `SRC-09` define TPTS as a **Multi-User 7-Role RBAC Performance Platform** (`Super Admin` through `Viewer`) with direct report submission, evidence upload, and approval workflows. | Determines core authentication, RBAC, UI navigation, and whether users submit inside TPTS or continue using external spreadsheets. |
| **CONFLICT-02** | **Target Production Database & Schema** | `SRC-01`, `SRC-04`, `SRC-06`, `SRC-07`, `SRC-08`, `SRC-09` reference **`HC_Performance_Database` (21 worksheets/tables)**; `SRC-02` and `SRC-03` operate on **`TPTS_Data_Warehouse` (10 `dw_*` worksheets)**. | Determines canonical data model, provisioning schema, backup scope, and PostgreSQL DDL alignment. |
| **CONFLICT-03** | **Reporting Month of Current KFP Source Workbook** | `KFP Executive KPI Dashboard 2026 November` title indicates **`2026-11`**, whereas `Setting` Col K (`Date`) and `Overall by Club Processing` Col A (`Month`) record **`01-Sep-2026`** on 100% of rows (`SRC-02`, `SRC-03`). | Blocks verified baseline reporting until business confirms the authoritative reporting month. |
| **CONFLICT-04** | **Authoritative Expected-Team Roster** | `KFP / Setting` lists **90 teams**, the 17 KPI tabs contain **87 team blocks**, and `360_v2 / user` contains **74 canonical `(club, team)` pairs** (`SRC-02`). `SRC-03` implemented completion over the 87-team KFP roster, while `SRC-02` listed roster selection as an unanswered business decision. | Directly changes the denominator for organizational monthly completion %. |
| **CONFLICT-05** | **Scope of Flat-Table Generic Pipeline vs. KFP Warehouse Pipeline** | `SRC-01` describes a generic 5-layer flat-table pipeline (`Sources -> Collect -> Processing -> Production`), while `SRC-02` flags this as disconnected from the real stacked-block KFP Data Warehouse pipeline and recommends retiring the synthetic path. | Clarifies whether the new build should support generic configurable sources, KFP stacked-block sources, or both under one unified pipeline. |

### 9.2 Missing or Ambiguous Requirements

| Gap ID | Area | Missing / Ambiguous Information | Source(s) |
| --- | --- | --- | --- |
| **GAP-01** | **Non-KPI Operational Tabs in KFP Workbook** | The KFP workbook contains 6 additional non-KPI tabs (`Overall Company KFP`, `Financial`, `Quality 6s`, `Quality Audit(FST)`, `Customer Feedback (Team QC)`, `KPI Submissions`). Documentation does not specify whether these tabs are in scope for ingestion or out of scope. | `SRC-02` |
| **GAP-02** | **Role of `KPI Submissions` Tab** | `KPI Submissions` tracks `Draft`, `Final`, and `Approved` statuses (57 rows), but it is not decided whether TPTS should cross-check this tab or rely exclusively on KPI cell completeness. | `SRC-02` |
| **GAP-03** | **Historical Monthly Workbooks** | It is unknown whether separate KFP workbooks exist in Google Drive for earlier months (e.g., Jan–Oct 2026) that must be backfilled, or if historical tracking starts from the current period forward. | `SRC-02` |
| **GAP-04** | **Unresolved Weight Anomalies Beyond Human Capital** | `SRC-03` resolved the `Human Capital` `'0.00'` header issue, but `SRC-02` also identified non-100% weight sums for `Semi` (200%), `Soaking BC` (105%), `Infirmary Team` (95%), and `PUREE TEAM` (0%). Business rules for handling or overriding these anomalies are not finalized. | `SRC-02`, `SRC-03` |
| **GAP-05** | **Evidence Upload Limits & Allowed Formats** | `SRC-06` requires file size limits and extension allowlists, and `SRC-05` tests PDF upload and `.exe` rejection, but the exact maximum file size (MB) and complete list of permitted file types are not documented. | `SRC-05`, `SRC-06` |
| **GAP-06** | **Scoring Method Taxonomy & Exact Formula** | `SRC-04` and `SRC-09` reference `scoring_method` / `default_scoring_method` and `compute_weighted_contribution()`, but the full list of supported scoring methods and exact business calculation formulas are not documented in the specification files. | `SRC-04`, `SRC-09` |
| **GAP-07** | **Service Level Targets (SLA, RPO, RTO) & Data Retention** | Daily backup schedule (`0 2 * * *`) and 30-day backup retention are documented (`SRC-06`), but formal availability SLAs, Recovery Point Objective (RPO), Recovery Time Objective (RTO), and retention periods for historical KPI data, audit logs, and evidence files are not specified. | `SRC-06`, `SRC-08` |
| **GAP-08** | **Notifications & Reminders** | Reporting periods include a `due_date` (`SRC-04`, `SRC-09`), and reports transition across `Submitted`, `Returned`, and `Approved` (`SRC-05`), but no email/chat notification or reminder requirements are specified. | `SRC-04`, `SRC-05`, `SRC-09` |
| **GAP-09** | **Language & Localization (Khmer / English)** | Live source spreadsheets contain Khmer team names (`SRC-02`), but UI language requirements (English-only vs. bilingual English/Khmer) are not specified in any document. | `SRC-02` |

### 9.3 Consolidated Open Questions Log

| Question ID | Open Question for Stakeholders | Related IDs |
| --- | --- | --- |
| **OQ-01** | For the clean rebuild on `feat/new-setup`, should TPTS operate as a **Single-Operator Data Pipeline (Model B)**, a **Multi-User RBAC Performance Platform (Model A)**, or a **phased hybrid** (e.g., Single-Operator Warehouse first, Multi-User RBAC later)? | `CONFLICT-01`, `CONFLICT-05` |
| **OQ-02** | Which production storage schema is authoritative going forward: `TPTS_Data_Warehouse` (10 `dw_*` tabs), `HC_Performance_Database` (21 relational tabs), or a unified schema combining both? Should PostgreSQL be targeted now or remain a future phase? | `CONFLICT-02`, `NFR-08` |
| **OQ-03** | Should monthly completion % be measured against the **87/90 KFP sub-process teams** or the **74 canonical HR teams** in `360_v2 / user` (and how should sub-process teams roll up to HR teams)? | `CONFLICT-04`, `FR-C04`, `FR-F01` |
| **OQ-04** | Confirm the official definition of a **"Complete"** monthly submission: is 100% of `TEAM_OWNED` criteria with valid `Actual Score` (excluding `CENTRALLY_SCORED` rows) the approved business rule? | `BO-02`, `BR-06`, `BR-07` |
| **OQ-05** | For `KFP Executive KPI Dashboard 2026 November`, is the official reporting month **`2026-11`** or **`2026-09`**? | `CONFLICT-03`, `BR-02`, `BR-03` |
| **OQ-06** | Do earlier monthly KFP workbooks (Jan–Oct 2026) exist for historical backfill, or should historical tracking start from the current month forward? | `GAP-03`, `BO-05` |
| **OQ-07** | Should the `KPI Submissions` tab and other operational tabs (`Overall Company KFP`, `Financial`, `Quality 6s`, `Quality Audit(FST)`, `Customer Feedback`) be ingested or excluded from TPTS scope? | `GAP-01`, `GAP-02` |
| **OQ-08** | How should the remaining non-100% weight team blocks (`Semi` 200%, `Soaking BC` 105%, `Infirmary Team` 95%, `PUREE TEAM` 0%) be handled—blocked as `NEEDS_REVIEW` until corrected in staging, or accepted with warnings? | `GAP-04`, `BR-08` |
| **OQ-09** | If evidence uploads (Model A) are in scope, what are the exact permitted file extensions, maximum file size limit, and preferred production storage backend (Google Drive vs. GCS)? | `GAP-05`, `BR-16` |
| **OQ-10** | What are the exact business scoring methods and weighted contribution calculation formulas required for KPI evaluation? | `GAP-06`, `FR-D01`, `FR-F02` |
| **OQ-11** | Are automated notifications (e.g., due-date reminders, submission/return/approval alerts) or bilingual English/Khmer UI support required? | `GAP-08`, `GAP-09` |
| **OQ-12** | What are the formal availability SLA, RPO/RTO, concurrent user target, and long-term data retention requirements for KPI records, audit logs, and evidence? | `GAP-07`, `NFR-06`, `NFR-07` |

---

## 10. Requirements Traceability Matrix

| Business Objective | Functional Requirements | Business Rules | Non-Functional Requirements | Source Documents |
| --- | --- | --- | --- | --- |
| **BO-01: Trusted, Traceable Monthly KPI Data** | `FR-A01`–`FR-A05`, `FR-G01`–`FR-G03` | `BR-01`, `BR-15` | `NFR-04`, `NFR-05`, `NFR-09` | `SRC-01`, `SRC-02`, `SRC-03` |
| **BO-02: Accurate Monthly Submission Completeness** | `FR-B02`–`FR-B04`, `FR-D03`, `FR-F01`, `FR-H01` | `BR-02`, `BR-03`, `BR-05`, `BR-06`, `BR-07` | `NFR-04`, `NFR-09` | `SRC-02`, `SRC-03` |
| **BO-03: Standardized Team Identity & HR Alignment** | `FR-C01`, `FR-C03`, `FR-C04`, `FR-G03` | `BR-04`, `BR-15` | `NFR-04` | `SRC-02`, `SRC-03`, `SRC-04` |
| **BO-04: Data Quality & Audited Remediation** | `FR-E01`–`FR-E03`, `FR-D02`, `FR-F02` | `BR-08`, `BR-09` | `NFR-04`, `NFR-10` | `SRC-01`, `SRC-02`, `SRC-03`, `SRC-05` |
| **BO-05: Immutable Multi-Month History** | `FR-A04`, `FR-B01`, `FR-B02`, `FR-G03`, `FR-H01`, `FR-H02` | `BR-02`, `BR-10`, `BR-15` | `NFR-04`, `NFR-07` | `SRC-02`, `SRC-03`, `SRC-05`, `SRC-09` |
| **BO-06: Governance, Access Control & Approval Integrity** | `FR-C02`, `FR-D01`, `FR-F03`, `FR-F04`, `FR-I01`–`FR-I03` | `BR-11`–`BR-14`, `BR-16` | `NFR-01`, `NFR-02`, `NFR-03` | `SRC-01`, `SRC-04`, `SRC-05`, `SRC-06`, `SRC-08`, `SRC-09` |
| **BO-07: Safe Operations, Backup & Future Scalability** | `FR-G01`, `FR-I04`, `FR-I05` | `BR-17`, `BR-18` | `NFR-05`–`NFR-10` | `SRC-03`, `SRC-06`, `SRC-07`, `SRC-08`, `SRC-09` |

---

## 11. Resolved Decisions & Implemented Baseline (v2.0)

The following stakeholder decisions were finalized and implemented in the clean rebuild:

1. **Single-Admin Operating Model (`OQ-01` Resolved):** Single `admin` account authenticated via PBKDF2-HMAC-SHA256 password hash in Streamlit Secrets (`.streamlit/secrets.toml`) / `.env`, with no registration or multi-user management.
2. **3-Step Human-in-the-Loop Governance Workflow:**
   - **Step 1 (`source_file_registry`):** Read-only Drive folder scan, file classification (`Monthly File`, `Metadata File`, `Other / Unknown`), and explicit Admin verification.
   - **Step 2 (`worksheet_mapping_registry`):** Verified Monthly KPI files only; `<Unit> - <Club>` extraction from worksheet names; worksheet preview, automatic `TOTAL`-delimited team block recommendation, extraction of 5 required KPI fields (`Target`, `Actual`, `Target Score`, `Actual Score`, `Weight`) with auto-calculated `% Achieve`, `Total Weighted Score`, and `Maximum Weighted Score`, plus individual and bulk confirmation.
   - **Step 3 (`criteria_change_verifications` + Dashboard):** Team KPI Completion Dashboard tracking **KPI Setup Completion** (`Target Score` + `Weight`) and **KPI Actual Completion** (`Actual Score`) separately, issue monitoring, yearly/monthly drill-down, cross-month criteria consistency alerts requiring Admin verification, and non-destructive live **Refresh Data**.
