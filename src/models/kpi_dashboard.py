"""Domain models for Step 3: Team KPI Completion Dashboard."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from src.models.worksheet_mapping import ExtractedKPICriterion


class IssueCategory(StrEnum):
    """High-level classification separating incomplete KPI data from validation issues."""

    INCOMPLETE_DATA = "Incomplete KPI Data"
    VALIDATION_ISSUE = "Validation Issue"
    CRITERIA_CONSISTENCY = "Criteria Consistency"


class IssueType(StrEnum):
    """Specific issue types monitored on the Team KPI Completion Dashboard."""

    MISSING_TARGET_SCORE = "Missing Target Score"
    MISSING_WEIGHT = "Missing Weight"
    MISSING_ACTUAL_SCORE = "Missing Actual Score"
    INVALID_NUMERIC_VALUE = "Invalid Numeric Value"
    WEIGHT_SUM_NOT_100 = "Weight Sum != 100%"
    CRITERIA_CHANGED = "Monthly Criteria Changed"


class CriteriaChangeStatus(StrEnum):
    """Verification state for a cross-month KPI criteria change."""

    PENDING_REVIEW = "PENDING_REVIEW"
    VERIFIED_VALID = "VERIFIED_VALID"


class KPICriterionIssue(BaseModel):
    """One detected incomplete-data or validation issue for a team's KPI criterion."""

    team_name: str
    unit: str = ""
    club: str = ""
    worksheet_name: str = ""
    reporting_month: str
    year: str
    row_number: int | None = None
    criteria: str = ""
    issue_category: IssueCategory
    issue_type: IssueType
    detail: str = ""


class CriteriaChangeAlert(BaseModel):
    """Detected difference in a team's KPI criteria between consecutive months."""

    team_name: str
    unit: str = ""
    club: str = ""
    from_month: str
    to_month: str
    added_criteria: list[str] = Field(default_factory=list)
    removed_criteria: list[str] = Field(default_factory=list)
    status: CriteriaChangeStatus = CriteriaChangeStatus.PENDING_REVIEW
    verified_by: str | None = None
    verified_at: datetime | None = None
    notes: str = ""

    @property
    def change_key(self) -> tuple[str, str, str]:
        """Composite key uniquely identifying a team's cross-month criteria change."""
        return (self.team_name.strip().lower(), self.from_month, self.to_month)


class TeamMonthlyCompletion(BaseModel):
    """Completion metrics and preserved criteria for one team in one reporting month."""

    team_name: str
    unit: str = ""
    club: str = ""
    worksheet_name: str = ""
    file_id: str = ""
    file_name: str = ""
    reporting_month: str
    year: str
    total_criteria: int = 0
    setup_completed_count: int = 0
    actual_completed_count: int = 0
    setup_completion_pct: float = 0.0
    actual_completion_pct: float = 0.0
    missing_setup_criteria: list[str] = Field(default_factory=list)
    missing_actual_criteria: list[str] = Field(default_factory=list)
    criteria_rows: list[ExtractedKPICriterion] = Field(default_factory=list)
    issues: list[KPICriterionIssue] = Field(default_factory=list)


class TeamYearlyCompletion(BaseModel):
    """Aggregated yearly completion metrics for one team across its monthly snapshots."""

    team_name: str
    unit: str = ""
    club: str = ""
    year: str
    months_tracked: int = 0
    total_criteria: int = 0
    setup_completed_count: int = 0
    actual_completed_count: int = 0
    setup_completion_pct: float = 0.0
    actual_completion_pct: float = 0.0
    monthly_records: list[TeamMonthlyCompletion] = Field(default_factory=list)


class DashboardSnapshot(BaseModel):
    """Complete computed snapshot rendered by the Team KPI Completion Dashboard."""

    refreshed_at: datetime
    verified_files_count: int = 0
    confirmed_mappings_count: int = 0
    monthly_completions: list[TeamMonthlyCompletion] = Field(default_factory=list)
    yearly_completions: list[TeamYearlyCompletion] = Field(default_factory=list)
    issues: list[KPICriterionIssue] = Field(default_factory=list)
    criteria_change_alerts: list[CriteriaChangeAlert] = Field(default_factory=list)
