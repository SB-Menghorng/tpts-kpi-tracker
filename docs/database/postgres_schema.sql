-- HC Team Performance Tracking System (TPTS)
-- PostgreSQL Migration Readiness Schema (Reference DDL — Not Active in Phase 3)

CREATE TABLE IF NOT EXISTS units (
    id              VARCHAR(64) PRIMARY KEY,
    code            VARCHAR(16) NOT NULL UNIQUE,
    name            VARCHAR(200) NOT NULL,
    lead_name       VARCHAR(200) NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    location        VARCHAR(150) NOT NULL DEFAULT 'Headquarters',
    status          VARCHAR(32) NOT NULL DEFAULT 'Active',
    version         INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS clubs (
    id              VARCHAR(64) PRIMARY KEY,
    code            VARCHAR(16) NOT NULL UNIQUE,
    name            VARCHAR(200) NOT NULL,
    unit_id         VARCHAR(64) NOT NULL REFERENCES units(id) ON DELETE RESTRICT,
    lead_name       VARCHAR(200) NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    focus_area      VARCHAR(200) NOT NULL DEFAULT '',
    status          VARCHAR(32) NOT NULL DEFAULT 'Active',
    version         INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_clubs_unit_id ON clubs(unit_id);

CREATE TABLE IF NOT EXISTS users (
    id              VARCHAR(64) PRIMARY KEY,
    employee_code   VARCHAR(32) NOT NULL UNIQUE,
    full_name       VARCHAR(200) NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    title           VARCHAR(200) NOT NULL,
    primary_unit_id VARCHAR(64) NOT NULL REFERENCES units(id) ON DELETE RESTRICT,
    primary_club_id VARCHAR(64) NOT NULL REFERENCES clubs(id) ON DELETE RESTRICT,
    status          VARCHAR(32) NOT NULL DEFAULT 'Active',
    joined_date     DATE NOT NULL,
    version         INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS teams (
    id              VARCHAR(64) PRIMARY KEY,
    code            VARCHAR(16) NOT NULL UNIQUE,
    name            VARCHAR(200) NOT NULL,
    club_id         VARCHAR(64) NOT NULL REFERENCES clubs(id) ON DELETE RESTRICT,
    unit_id         VARCHAR(64) NOT NULL REFERENCES units(id) ON DELETE RESTRICT,
    manager_user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    description     TEXT NOT NULL DEFAULT '',
    target_headcount INTEGER NOT NULL DEFAULT 5 CHECK (target_headcount >= 1),
    status          VARCHAR(32) NOT NULL DEFAULT 'Active',
    version         INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_teams_club_id ON teams(club_id);
CREATE INDEX IF NOT EXISTS idx_teams_unit_id ON teams(unit_id);

CREATE TABLE IF NOT EXISTS roles (
    id              VARCHAR(64) PRIMARY KEY,
    name            VARCHAR(64) NOT NULL UNIQUE,
    description     TEXT NOT NULL DEFAULT '',
    is_system       BOOLEAN NOT NULL DEFAULT TRUE,
    version         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS permissions (
    id              VARCHAR(64) PRIMARY KEY,
    code            VARCHAR(64) NOT NULL UNIQUE,
    category        VARCHAR(64) NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    version         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS role_permissions (
    id              VARCHAR(64) PRIMARY KEY,
    role_name       VARCHAR(64) NOT NULL REFERENCES roles(name) ON DELETE CASCADE,
    permission_code VARCHAR(64) NOT NULL REFERENCES permissions(code) ON DELETE CASCADE,
    version         INTEGER NOT NULL DEFAULT 1,
    UNIQUE (role_name, permission_code)
);

CREATE TABLE IF NOT EXISTS user_roles (
    id              VARCHAR(64) PRIMARY KEY,
    user_id         VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_name       VARCHAR(64) NOT NULL REFERENCES roles(name) ON DELETE RESTRICT,
    scope_type      VARCHAR(16) NOT NULL CHECK (scope_type IN ('GLOBAL', 'UNIT', 'CLUB', 'TEAM')),
    scope_id        VARCHAR(64),
    status          VARCHAR(32) NOT NULL DEFAULT 'Active',
    version         INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_user_roles_user_id ON user_roles(user_id);

CREATE TABLE IF NOT EXISTS user_teams (
    id              VARCHAR(64) PRIMARY KEY,
    user_id         VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    team_id         VARCHAR(64) NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    is_primary      BOOLEAN NOT NULL DEFAULT FALSE,
    capacity_percent INTEGER NOT NULL DEFAULT 100 CHECK (capacity_percent BETWEEN 10 AND 100),
    status          VARCHAR(32) NOT NULL DEFAULT 'Active',
    version         INTEGER NOT NULL DEFAULT 1,
    UNIQUE (user_id, team_id)
);

CREATE TABLE IF NOT EXISTS criteria_templates (
    id                      VARCHAR(64) PRIMARY KEY,
    name                    VARCHAR(200) NOT NULL,
    description             TEXT NOT NULL,
    category                VARCHAR(64) NOT NULL,
    default_scoring_method  VARCHAR(32) NOT NULL,
    default_max_score       NUMERIC(10, 2) NOT NULL CHECK (default_max_score > 0),
    default_weight_percent  NUMERIC(5, 2) NOT NULL CHECK (default_weight_percent > 0 AND default_weight_percent <= 100),
    version                 INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS team_criteria (
    id              VARCHAR(64) PRIMARY KEY,
    team_id         VARCHAR(64) NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
    name            VARCHAR(200) NOT NULL,
    description     TEXT NOT NULL,
    category        VARCHAR(64) NOT NULL,
    scoring_method  VARCHAR(32) NOT NULL,
    max_score       NUMERIC(10, 2) NOT NULL CHECK (max_score > 0),
    weight_percent  NUMERIC(5, 2) NOT NULL CHECK (weight_percent > 0 AND weight_percent <= 100),
    version         VARCHAR(32) NOT NULL,
    approval_status VARCHAR(32) NOT NULL,
    owner_note      TEXT NOT NULL DEFAULT '',
    record_version  INTEGER NOT NULL DEFAULT 1,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_team_criteria_team_id ON team_criteria(team_id);

CREATE TABLE IF NOT EXISTS criteria_versions (
    id                   VARCHAR(64) PRIMARY KEY,
    team_id              VARCHAR(64) NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
    version_tag          VARCHAR(32) NOT NULL,
    criteria_ids         JSONB NOT NULL,
    total_weight_percent NUMERIC(5, 2) NOT NULL,
    approved_by          VARCHAR(200),
    approved_at          TIMESTAMPTZ,
    is_active            BOOLEAN NOT NULL DEFAULT TRUE,
    version              INTEGER NOT NULL DEFAULT 1,
    UNIQUE (team_id, version_tag)
);

CREATE TABLE IF NOT EXISTS reporting_periods (
    id              VARCHAR(64) PRIMARY KEY,
    month           CHAR(7) NOT NULL UNIQUE,
    year            INTEGER NOT NULL,
    due_date        DATE NOT NULL,
    status          VARCHAR(32) NOT NULL,
    version         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS performance_reports (
    id                  VARCHAR(64) PRIMARY KEY,
    team_id             VARCHAR(64) NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
    month               CHAR(7) NOT NULL REFERENCES reporting_periods(month) ON DELETE RESTRICT,
    criteria_version_tag VARCHAR(64) NOT NULL,
    submitted_by        VARCHAR(200),
    submitted_at        TIMESTAMPTZ,
    status              VARCHAR(32) NOT NULL,
    overall_score       NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (overall_score BETWEEN 0 AND 100),
    is_locked           BOOLEAN NOT NULL DEFAULT FALSE,
    summary_note        TEXT NOT NULL DEFAULT '',
    version             INTEGER NOT NULL DEFAULT 1,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (team_id, month)
);

CREATE TABLE IF NOT EXISTS performance_scores (
    id                    VARCHAR(64) PRIMARY KEY,
    report_id             VARCHAR(64) NOT NULL REFERENCES performance_reports(id) ON DELETE CASCADE,
    team_id               VARCHAR(64) NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
    month                 CHAR(7) NOT NULL,
    criterion_id          VARCHAR(64) NOT NULL REFERENCES team_criteria(id) ON DELETE RESTRICT,
    criterion_name        VARCHAR(200) NOT NULL,
    criteria_version      VARCHAR(32) NOT NULL,
    weight_percent        NUMERIC(5, 2) NOT NULL,
    max_score             NUMERIC(10, 2) NOT NULL,
    achieved_score        NUMERIC(10, 2) NOT NULL,
    weighted_contribution NUMERIC(6, 2) NOT NULL,
    evidence_note         TEXT NOT NULL DEFAULT '',
    version               INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_perf_scores_report_id ON performance_scores(report_id);

CREATE TABLE IF NOT EXISTS performance_evidence (
    id              VARCHAR(64) PRIMARY KEY,
    report_id       VARCHAR(64) NOT NULL REFERENCES performance_reports(id) ON DELETE CASCADE,
    team_id         VARCHAR(64) NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
    criterion_id    VARCHAR(64) REFERENCES team_criteria(id) ON DELETE SET NULL,
    filename        VARCHAR(255) NOT NULL,
    content_type    VARCHAR(150) NOT NULL,
    size_bytes      BIGINT NOT NULL CHECK (size_bytes >= 0),
    sha256          CHAR(64) NOT NULL,
    provider        VARCHAR(32) NOT NULL,
    storage_ref     TEXT NOT NULL,
    uploaded_by     VARCHAR(200) NOT NULL,
    uploaded_at     TIMESTAMPTZ NOT NULL,
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    version         INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_perf_evidence_report_id ON performance_evidence(report_id);

CREATE TABLE IF NOT EXISTS report_reviews (
    id               VARCHAR(64) PRIMARY KEY,
    report_id        VARCHAR(64) NOT NULL REFERENCES performance_reports(id) ON DELETE CASCADE,
    reviewer_user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    reviewer_name    VARCHAR(200) NOT NULL,
    decision         VARCHAR(32) NOT NULL,
    comment          TEXT NOT NULL DEFAULT '',
    reviewed_at      TIMESTAMPTZ NOT NULL,
    version          INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS report_status_history (
    id              VARCHAR(64) PRIMARY KEY,
    report_id       VARCHAR(64) NOT NULL REFERENCES performance_reports(id) ON DELETE CASCADE,
    from_status     VARCHAR(32),
    to_status       VARCHAR(32) NOT NULL,
    changed_by      VARCHAR(200) NOT NULL,
    changed_at      TIMESTAMPTZ NOT NULL,
    note            TEXT NOT NULL DEFAULT '',
    version         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS system_configuration (
    id              VARCHAR(64) PRIMARY KEY,
    key             VARCHAR(128) NOT NULL UNIQUE,
    value           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    updated_by      VARCHAR(64) NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL,
    version         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id              VARCHAR(64) PRIMARY KEY,
    timestamp       TIMESTAMPTZ NOT NULL,
    actor_user_id   VARCHAR(64) NOT NULL,
    actor_name      VARCHAR(200) NOT NULL,
    action          VARCHAR(64) NOT NULL,
    entity_type     VARCHAR(64) NOT NULL,
    entity_id       VARCHAR(64) NOT NULL,
    scope_info      VARCHAR(128) NOT NULL DEFAULT '',
    detail          TEXT NOT NULL DEFAULT '',
    version         INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp ON audit_logs(timestamp DESC);

CREATE TABLE IF NOT EXISTS data_change_queue (
    id              VARCHAR(64) PRIMARY KEY,
    operation_id    VARCHAR(64) NOT NULL,
    entity_type     VARCHAR(64) NOT NULL,
    entity_id       VARCHAR(64) NOT NULL,
    action          VARCHAR(32) NOT NULL,
    status          VARCHAR(32) NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL,
    completed_at    TIMESTAMPTZ,
    error_message   TEXT NOT NULL DEFAULT '',
    version         INTEGER NOT NULL DEFAULT 1
);
