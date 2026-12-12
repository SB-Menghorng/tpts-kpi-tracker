# HC Team Performance Tracking System (TPTS) — Single-Operator Data Pipeline

**Single-Operator Data Collection, Cleaning, Validation & Production Publishing Platform**

TPTS is an internal data operations platform operated exclusively by one authorized owner (`TPTS_OPERATOR_EMAIL`). It collects read-only data from team-maintained Google Spreadsheets, standardizes and cleans it in staging, validates data quality, supports audited manual corrections, and publishes approved datasets into production (`HC_Performance_Database`) with full batch and source traceability.

---

## 5-Layer Data Architecture

1. **Layer 1 — Original Sources (`TeamSourceConfig`)**: Read-only team Google Spreadsheets with per-source column mappings. Never modified by TPTS.
2. **Layer 2 — Raw Collection (`CollectionBatch`, `RawCollectedRecord`)**: Immutable raw snapshots preserving every collection batch and checksum.
3. **Layer 3 — Staging & Processing (`StagedRecord`)**: Standardized records with automatic cleaning (`auto_rule`), manual corrections (`manual_edit`), and validation issue tracking.
4. **Layer 4 — Validated Dataset**: Validated records explicitly approved by the operator.
5. **Layer 5 — Production Dataset (`ProductionRecord`, `PublicationBatch`)**: Published production records with full lineage back to source spreadsheet, worksheet, collection batch, and publication batch.

---

## Navigation

- **Home**: Pipeline metrics, collection status, data quality indicators, and recent activity.
- **Sources**: Register, edit, enable/disable, and test read-only team Google Spreadsheets.
- **Collect Data**: Collect all enabled or selected sources, inspect batch history, and detect schema changes.
- **Data Processing**: Standardize, auto-clean, inspect unresolved issues, edit records manually, and approve valid data.
- **Production Data**: Preview insert/update/unchanged diffs, publish approved batches with confirmation, inspect traceability, and reconcile.
- **Settings**: Single-operator authentication, Google Sheets provisioning, backup & recovery, audit logs, and integration health.

---

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
streamlit run app.py
```

## Verification

```powershell
python -m pytest -v
ruff check .
```

## Documentation

- [System Architecture & Spreadsheet Data Model](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Development, Deployment, Backup & Migration Guide](docs/development/DEVELOPMENT_GUIDE.md)
- [Production Operations Runbook & Activation Checklist](docs/operations/PRODUCTION_RUNBOOK.md)
- [Streamlit Community Cloud Deployment Guide](docs/deployment/STREAMLIT_CLOUD_DEPLOYMENT.md)
- [PostgreSQL Migration Readiness DDL](docs/database/postgres_schema.sql)
