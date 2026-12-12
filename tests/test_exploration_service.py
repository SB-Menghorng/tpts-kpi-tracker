"""Unit and integration tests for DataExplorationService."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from src.application.exploration_service import DataExplorationService
from src.application.file_classifier import FileClassifier
from src.infrastructure.drive_client import (
    DRIVE_READONLY_SCOPE,
    GOOGLE_SHEET_MIME_TYPE,
    DriveClient,
)
from src.models.source_file import (
    DiscoveredDriveFile,
    FileClassification,
    FileConfirmationRequest,
    SourceFileRegistryRecord,
    VerificationStatus,
)
from src.repositories.source_registry_repository import InMemorySourceRegistryRepository


class FakeDriveClient:
    """In-memory stub for DriveClient."""

    def __init__(self, files: list[DiscoveredDriveFile]) -> None:
        self._files = files
        self.scanned_folders: list[str] = []

    def list_folder_files(self, folder_id: str) -> list[DiscoveredDriveFile]:
        self.scanned_folders.append(folder_id)
        return list(self._files)


class FakeSheetsClient:
    """In-memory stub for read-only sheet title inspection."""

    def __init__(self, titles_by_id: dict[str, list[str]]) -> None:
        self._titles_by_id = titles_by_id

    def get_sheet_titles(self, spreadsheet_id: str) -> list[str]:
        return self._titles_by_id.get(spreadsheet_id, [])


def test_drive_client_uses_strictly_readonly_scope() -> None:
    assert DriveClient.SCOPES == (DRIVE_READONLY_SCOPE,)


def test_scan_and_classify_never_auto_verifies_new_files() -> None:
    drive = FakeDriveClient(
        [
            DiscoveredDriveFile(
                file_id="sheet-1",
                file_name="KFP Executive KPI Dashboard 2026 November",
                mime_type=GOOGLE_SHEET_MIME_TYPE,
                drive_url="https://docs.google.com/spreadsheets/d/sheet-1/edit",
                folder_id="folder-1",
            ),
            DiscoveredDriveFile(
                file_id="sheet-2",
                file_name="Company Master",
                mime_type=GOOGLE_SHEET_MIME_TYPE,
                drive_url="https://docs.google.com/spreadsheets/d/sheet-2/edit",
                folder_id="folder-1",
            ),
        ]
    )
    sheets = FakeSheetsClient({"sheet-2": ["Setting", "user"]})
    repo = InMemorySourceRegistryRepository()
    service = DataExplorationService(
        drive_client=drive,
        registry_repository=repo,
        classifier=FileClassifier(),
        sheets_client=sheets,
    )

    records = service.scan_and_classify("folder-1")

    assert drive.scanned_folders == ["folder-1"]
    assert len(records) == 2
    assert all(r.verification_status == VerificationStatus.PENDING for r in records)
    assert records[0].suggested_classification == FileClassification.MONTHLY_FILE
    assert records[0].suggested_month == "2026-11"
    assert records[1].suggested_classification == FileClassification.METADATA_FILE


def test_scan_preserves_previously_verified_records() -> None:
    verified_at = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
    existing = SourceFileRegistryRecord(
        file_id="sheet-1",
        file_name="KFP Executive KPI Dashboard 2026 November",
        suggested_classification=FileClassification.MONTHLY_FILE,
        suggested_month="2026-11",
        confirmed_classification=FileClassification.MONTHLY_FILE,
        confirmed_month="2026-09",
        verification_status=VerificationStatus.VERIFIED,
        verified_by="admin",
        verified_at=verified_at,
        notes="Confirmed against Setting Col K",
    )
    drive = FakeDriveClient(
        [
            DiscoveredDriveFile(
                file_id="sheet-1",
                file_name="KFP Executive KPI Dashboard 2026 November",
                folder_id="folder-1",
            ),
            DiscoveredDriveFile(
                file_id="sheet-new",
                file_name="360_v2",
                folder_id="folder-1",
            ),
        ]
    )
    repo = InMemorySourceRegistryRepository([existing])
    service = DataExplorationService(
        drive_client=drive,
        registry_repository=repo,
        classifier=FileClassifier(),
    )

    records = service.scan_and_classify("folder-1")
    by_id = {r.file_id: r for r in records}

    assert by_id["sheet-1"].verification_status == VerificationStatus.VERIFIED
    assert by_id["sheet-1"].confirmed_month == "2026-09"
    assert by_id["sheet-1"].notes == "Confirmed against Setting Col K"
    assert by_id["sheet-new"].verification_status == VerificationStatus.PENDING
    assert by_id["sheet-new"].suggested_classification == FileClassification.METADATA_FILE


def test_confirm_classifications_validates_monthly_and_persists_idempotently() -> None:
    repo = InMemorySourceRegistryRepository()
    drive = FakeDriveClient(
        [
            DiscoveredDriveFile(
                file_id="f-1",
                file_name="KPI Report 2026-01",
                folder_id="folder-1",
            ),
            DiscoveredDriveFile(
                file_id="f-2",
                file_name="360_v2",
                folder_id="folder-1",
            ),
        ]
    )
    service = DataExplorationService(
        drive_client=drive,
        registry_repository=repo,
        classifier=FileClassifier(),
    )
    discovered = service.scan_and_classify("folder-1")

    # Missing month for Monthly File must fail validation
    with pytest.raises(ValueError, match="YYYY-MM"):
        service.confirm_classifications(
            discovered,
            [
                FileConfirmationRequest(
                    file_id="f-1",
                    confirmed_classification=FileClassification.MONTHLY_FILE,
                    confirmed_month=None,
                    confirm=True,
                )
            ],
        )

    # Valid confirmations persist and clear month for non-monthly files
    saved = service.confirm_classifications(
        discovered,
        [
            FileConfirmationRequest(
                file_id="f-1",
                confirmed_classification=FileClassification.MONTHLY_FILE,
                confirmed_month="2026-01",
                notes="Verified Jan 2026",
                confirm=True,
            ),
            FileConfirmationRequest(
                file_id="f-2",
                confirmed_classification=FileClassification.METADATA_FILE,
                confirmed_month="2026-01",
                confirm=True,
            ),
        ],
    )
    assert len(saved) == 2
    assert saved[0].verification_status == VerificationStatus.VERIFIED
    assert saved[0].confirmed_month == "2026-01"
    assert saved[1].confirmed_classification == FileClassification.METADATA_FILE
    assert saved[1].confirmed_month is None

    # Re-confirming f-1 updates in place without duplicating rows
    service.confirm_classifications(
        discovered,
        [
            FileConfirmationRequest(
                file_id="f-1",
                confirmed_classification=FileClassification.MONTHLY_FILE,
                confirmed_month="2026-02",
                confirm=True,
            )
        ],
    )
    persisted = {r.file_id: r for r in repo.list_all()}
    assert len(persisted) == 2
    assert persisted["f-1"].confirmed_month == "2026-02"
