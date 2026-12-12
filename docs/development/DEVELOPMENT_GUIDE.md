# Development, Operations & Migration Guide

## 1. Coding & Testing Conventions

- **Python 3.11+** with strict type hints and Pydantic v2 validation.
- **Tests:** Run `python -m pytest -v` (uses mocked Google API clients and `InMemoryRepository`; never requires live Google credentials).
- **Linting:** Run `ruff check .` before committing.

## 2. Deployment Configuration

1. Provision a Python 3.11+ runtime (Cloud Run, VM, or internal container host) with HTTPS termination.
2. Mount or inject `GOOGLE_SERVICE_ACCOUNT_FILE` (or `GOOGLE_SERVICE_ACCOUNT_JSON`) via a secret manager.
3. Set `TPTS_STORAGE_BACKEND=google_sheets` and `TPTS_AUTH_PROVIDER=google_oidc`.
4. Set `TPTS_CACHE_TTL_SECONDS=60` (or higher for 100+ concurrent users) to stay well within Google Sheets API per-minute read quotas.
5. Start Streamlit: `streamlit run app.py --server.port 8501 --server.address 0.0.0.0`.

## 3. Backup & Recovery

- **Automated Version History:** Google Sheets maintains native revision history (`File -> Version history`) for point-in-time recovery.
- **Scheduled Exports:** Export `HC_Performance_Database` daily as `.xlsx` or `.csv` snapshots to restricted cloud storage.
- **Interrupted Multi-Sheet Writes:** Inspect `data_change_queue` for `Pending` or `Failed` entries and run **System Settings -> Audit Logs & Reconciliation -> Run Data Integrity Reconciliation**.

## 4. Future PostgreSQL Migration Path

Because all application services depend solely on `BaseRepository[T]` and `RepositoryRegistry`:
1. Provision a PostgreSQL database using the reference schema in `docs/database/postgres_schema.sql` (includes all 21 tables, foreign keys, unique constraints, and indexes).
2. Implement `PostgresRepository[T](BaseRepository[T])` in `src/repositories/postgres_repository.py` using `TransactionContext` for atomic multi-table operations.
3. Update `build_repository_registry()` in `src/repositories/registry.py` to support `TPTS_STORAGE_BACKEND=postgres`.
4. Migrate existing rows from a verified JSON backup or the 21 Google Sheets worksheets into PostgreSQL, preserving `criteria_versions` and `performance_reports.criteria_version_tag`.
5. Rollback strategy: keep `HC_Performance_Database` read-only during cutover so switching `TPTS_STORAGE_BACKEND` back to `google_sheets` is immediate if needed.
6. Zero changes are required in `src/application/*` or `src/pages/*`.
