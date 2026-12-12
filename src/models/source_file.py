"""Domain models for Data Exploration, File Classification, and Verification."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class FileClassification(StrEnum):
    """Supported classifications for discovered Drive source files."""

    MONTHLY_FILE = "Monthly File"
    METADATA_FILE = "Metadata File"
    OTHER_UNKNOWN = "Other / Unknown"


class VerificationStatus(StrEnum):
    """Verification lifecycle state for a discovered source file."""

    PENDING = "PENDING"
    VERIFIED = "VERIFIED"


class DiscoveredDriveFile(BaseModel):
    """Read-only metadata for a file discovered inside the source Google Drive folder."""

    file_id: str = Field(..., min_length=1)
    file_name: str = Field(..., min_length=1)
    mime_type: str = ""
    drive_url: str = ""
    folder_id: str = ""
    modified_time: datetime | None = None
    sheet_names: list[str] = Field(default_factory=list)


class ClassificationSuggestion(BaseModel):
    """System-generated classification suggestion (never auto-verified)."""

    suggested_classification: FileClassification
    suggested_month: str | None = None
    detection_reason: str = ""
    confidence: str = "LOW"

    @model_validator(mode="after")
    def _validate_month_format(self) -> ClassificationSuggestion:
        if self.suggested_month is not None and not _MONTH_PATTERN.match(self.suggested_month):
            raise ValueError("suggested_month must be in YYYY-MM format.")
        return self


class SourceFileRegistryRecord(BaseModel):
    """Persisted registry record linking a Drive file to its classification and verification."""

    file_id: str = Field(..., min_length=1)
    file_name: str = Field(..., min_length=1)
    mime_type: str = ""
    drive_url: str = ""
    folder_id: str = ""
    suggested_classification: FileClassification = FileClassification.OTHER_UNKNOWN
    suggested_month: str | None = None
    detection_reason: str = ""
    confirmed_classification: FileClassification | None = None
    confirmed_month: str | None = None
    verification_status: VerificationStatus = VerificationStatus.PENDING
    verified_by: str | None = None
    verified_at: datetime | None = None
    notes: str = ""
    discovered_at: datetime | None = None
    updated_at: datetime | None = None

    @model_validator(mode="after")
    def _validate_verified_consistency(self) -> SourceFileRegistryRecord:
        if self.confirmed_month is not None:
            cleaned = self.confirmed_month.strip()
            self.confirmed_month = cleaned or None
        if self.confirmed_month is not None and not _MONTH_PATTERN.match(self.confirmed_month):
            raise ValueError("confirmed_month must be in YYYY-MM format.")

        if self.verification_status == VerificationStatus.VERIFIED:
            if self.confirmed_classification is None:
                raise ValueError("confirmed_classification is required when status is VERIFIED.")
            if (
                self.confirmed_classification == FileClassification.MONTHLY_FILE
                and self.confirmed_month is None
            ):
                raise ValueError("confirmed_month (YYYY-MM) is required for a Monthly File.")
            if self.confirmed_classification != FileClassification.MONTHLY_FILE:
                self.confirmed_month = None
        return self


class FileConfirmationRequest(BaseModel):
    """Admin review submission for a single discovered file."""

    file_id: str = Field(..., min_length=1)
    confirmed_classification: FileClassification
    confirmed_month: str | None = None
    notes: str = ""
    confirm: bool = False
