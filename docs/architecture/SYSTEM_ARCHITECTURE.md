# System Architecture — HC Team Performance Tracking System (TPTS)

## 1. Layered Modular Monolith

TPTS Phase 2 separates responsibilities across four strict layers:

| Layer | Package | Responsibility |
| --- | --- | --- |
| **Presentation** | `app.py`, `src/pages/*`, `src/components/*` | Streamlit UI, login/logout views, filters, charts, tables, and user feedback states. Never calls Google Sheets API directly. |
| **Application** | `src/application/*` | `AuthService`, `AuthorizationService`, `AuditService`, `PerformanceApplicationService`, and `AppContainer`. Enforces RBAC, organizational scopes, scoring, locking, and audit logging. |
| **Domain** | `src/models/*`, `src/core/exceptions.py` | Pydantic v2 entities, optimistic concurrency `version` fields, and `compute_weighted_contribution()`. |
| **Infrastructure** | `src/infrastructure/*`, `src/repositories/*`, `config/*` | `GoogleSheetsClient` (batching, exponential backoff, TTL cache), `SheetsRepository`, `InMemoryRepository`, `GoogleOIDCAuthProvider`, `DevAuthProvider`. |

---

## 2. Google Spreadsheet Data Model (`HC_Performance_Database`)

All 21 worksheets use stable string IDs (`id` column — **never** worksheet row numbers) and optimistic concurrency (`version` integer column).

### Organization
- `units` (`id`, `code`, `name`, `lead_name`, `description`, `location`, `status`, `version`, `updated_at`)
- `clubs` (`id`, `code`, `name`, `unit_id` -> `units.id`, `lead_name`, `description`, `focus_area`, `status`, `version`, `updated_at`)
- `teams` (`id`, `code`, `name`, `club_id` -> `clubs.id`, `unit_id` -> `units.id`, `manager_user_id` -> `users.id`, `description`, `target_headcount`, `status`, `version`, `updated_at`)

### Identity & Access
- `users` (`id`, `employee_code`, `full_name`, `email`, `title`, `roles`, `memberships`, `primary_unit_id`, `primary_club_id`, `status`, `joined_date`, `version`, `updated_at`)
- `roles` (`id`, `name`, `description`, `is_system`, `version`)
- `permissions` (`id`, `code`, `category`, `description`, `version`)
- `role_permissions` (`id`, `role_name`, `permission_code`, `version`)
- `user_roles` (`id`, `user_id`, `role_name`, `scope_type` [`GLOBAL|UNIT|CLUB|TEAM`], `scope_id`, `status`, `version`)
- `user_teams` (`id`, `user_id`, `team_id`, `is_primary`, `capacity_percent`, `status`, `version`)

### Criteria
- `criteria_templates` (`id`, `name`, `description`, `category`, `default_scoring_method`, `default_max_score`, `default_weight_percent`, `version`)
- `team_criteria` (`id`, `team_id`, `name`, `description`, `category`, `scoring_method`, `max_score`, `weight_percent`, `version`, `approval_status`, `owner_note`, `record_version`, `updated_at`)
- `criteria_versions` (`id`, `team_id`, `version_tag`, `criteria_ids`, `total_weight_percent`, `approved_by`, `approved_at`, `is_active`, `version`)

### Performance & Workflow
- `reporting_periods` (`id`, `month`, `year`, `due_date`, `status`, `version`)
- `performance_reports` (`id`, `team_id`, `month`, `criteria_version_tag`, `submitted_by`, `submitted_at`, `status`, `overall_score`, `is_locked`, `evidence_files`, `summary_note`, `criterion_scores`, `review_history`, `version`, `updated_at`)
- `performance_scores` (`id`, `report_id`, `team_id`, `month`, `criterion_id`, `criterion_name`, `criteria_version`, `weight_percent`, `max_score`, `achieved_score`, `weighted_contribution`, `evidence_note`, `version`)
- `performance_evidence` (`id`, `report_id`, `filename`, `storage_ref`, `uploaded_by`, `uploaded_at`, `version`)
- `report_reviews` (`id`, `report_id`, `reviewer_user_id`, `reviewer_name`, `decision`, `comment`, `reviewed_at`, `version`)
- `report_status_history` (`id`, `report_id`, `from_status`, `to_status`, `changed_by`, `changed_at`, `note`, `version`)

### System
- `system_configuration` (`id`, `key`, `value`, `description`, `updated_by`, `updated_at`, `version`)
- `audit_logs` (`id`, `timestamp`, `actor_user_id`, `actor_name`, `action`, `entity_type`, `entity_id`, `scope_info`, `detail`, `version`)
- `data_change_queue` (`id`, `operation_id`, `entity_type`, `entity_id`, `action`, `status`, `created_at`, `completed_at`, `error_message`, `version`)

---

## 3. Security & Concurrency Boundaries

- **Google Sheets Limitations:** Google Sheets does not provide ACID transactions, foreign keys, unique constraints, or row-level security.
- **Mitigations:** `SheetsRepository` enforces Pydantic validation, duplicate-ID checks, and optimistic concurrency (`expected_version`) before writes. `AuditService.run_reconciliation()` detects orphan references, duplicate emails, and unbalanced weights caused by manual spreadsheet edits.
- **Manual Edits:** Restrict spreadsheet editor access to trusted data stewards; manual edits cannot be attributed to individual app users and bypass application RBAC.
- **Secrets:** Never store plaintext passwords, OAuth tokens, or service-account keys in Google Sheets or version control.
