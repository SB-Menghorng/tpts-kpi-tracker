"""Domain models for Worksheet Mapping Confirmation and User-Guided Annotation."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class MappingVerificationStatus(StrEnum):
    """Verification lifecycle state for a worksheet organizational mapping."""

    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"


class OrgMappingEntry(BaseModel):
    """Organizational mapping entry extracted from the Setting / org mapping worksheet."""

    unit: str = Field(..., min_length=1)
    club: str = Field(..., min_length=1)
    team: str = Field(..., min_length=1)


class ColumnMapping(BaseModel):
    """1-based spreadsheet column letters for KPI criteria extraction."""

    criteria_col: str = "B"
    target_col: str = "C"
    actual_col: str = "D"
    target_score_col: str = "E"
    actual_score_col: str = "F"
    weight_col: str = "H"


class TeamRangeAnnotation(BaseModel):
    """User-annotated 1-based row references for one team and its KPI criteria range."""

    team_name_row: int = Field(..., ge=1)
    criteria_start_row: int = Field(..., ge=1)
    criteria_end_row: int = Field(..., ge=1)

    @model_validator(mode="after")
    def _validate_range(self) -> TeamRangeAnnotation:
        if self.criteria_end_row < self.criteria_start_row:
            raise ValueError("criteria_end_row must be >= criteria_start_row.")
        return self


class ExtractedKPICriterion(BaseModel):
    """One extracted KPI criterion row with 5 source fields and auto-calculated metrics."""

    team_name: str = Field(..., min_length=1)
    row_number: int = Field(..., ge=1)
    criteria: str = ""
    target: str = ""
    actual: str = ""
    target_score: str = ""
    actual_score: str = ""
    weight: str = ""
    pct_achieve: float | None = None
    total_weighted_score: float | None = None
    max_weighted_score: float | None = None


class ExtractedTeamCriteriaGroup(BaseModel):
    """All KPI criteria extracted for a single team within a worksheet."""

    team_name: str = Field(..., min_length=1)
    team_name_row: int = Field(..., ge=1)
    criteria_start_row: int = Field(..., ge=1)
    criteria_end_row: int = Field(..., ge=1)
    criteria: list[ExtractedKPICriterion] = Field(default_factory=list)


class WorksheetMappingRecord(BaseModel):
    """Persisted mapping linking one Google Sheet worksheet to Unit, Club, and Teams."""

    file_id: str = Field(..., min_length=1)
    file_name: str = Field(..., min_length=1)
    reporting_month: str | None = None
    worksheet_name: str = Field(..., min_length=1)
    worksheet_gid: int = Field(default=0, ge=0)
    worksheet_url: str = ""
    recommended_unit: str = ""
    recommended_club: str = ""
    extracted_teams: list[str] = Field(default_factory=list)
    confirmed_unit: str = ""
    confirmed_club: str = ""
    confirmed_teams: list[str] = Field(default_factory=list)
    column_mapping: ColumnMapping = Field(default_factory=ColumnMapping)
    annotations: list[TeamRangeAnnotation] = Field(default_factory=list)
    extracted_groups: list[ExtractedTeamCriteriaGroup] = Field(default_factory=list)
    verification_status: MappingVerificationStatus = MappingVerificationStatus.PENDING
    confirmed_by: str | None = None
    confirmed_at: datetime | None = None
    notes: str = ""
    updated_at: datetime | None = None

    @property
    def mapping_key(self) -> tuple[str, str]:
        """Composite key uniquely identifying a worksheet within a source file."""
        return (self.file_id, self.worksheet_name)

    @model_validator(mode="after")
    def _validate_confirmed_fields(self) -> WorksheetMappingRecord:
        self.extracted_teams = [t.strip() for t in self.extracted_teams if t and t.strip()]
        self.confirmed_teams = [t.strip() for t in self.confirmed_teams if t and t.strip()]
        self.confirmed_unit = self.confirmed_unit.strip()
        self.confirmed_club = self.confirmed_club.strip()

        if self.verification_status == MappingVerificationStatus.CONFIRMED:
            if not self.confirmed_unit:
                raise ValueError("confirmed_unit is required when confirming a worksheet mapping.")
            if not self.confirmed_club:
                raise ValueError("confirmed_club is required when confirming a worksheet mapping.")
            if not self.confirmed_teams:
                raise ValueError(
                    "At least one team is required when confirming a worksheet mapping."
                )
        return self


class WorksheetMappingConfirmationRequest(BaseModel):
    """Admin review submission for a single worksheet's organizational mapping."""

    file_id: str = Field(..., min_length=1)
    worksheet_name: str = Field(..., min_length=1)
    confirmed_unit: str = ""
    confirmed_club: str = ""
    confirmed_teams: list[str] = Field(default_factory=list)
    column_mapping: ColumnMapping | None = None
    annotations: list[TeamRangeAnnotation] | None = None
    extracted_groups: list[ExtractedTeamCriteriaGroup] | None = None
    notes: str = ""
    confirm: bool = False
