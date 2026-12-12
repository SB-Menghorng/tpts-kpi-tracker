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
from src.repositories.source_registry_repository import (
    REGISTRY_COLUMNS,
    GoogleSheetsSourceRegistryRepository,
    InMemorySourceRegistryRepository,
    record_to_row,
)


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


def test_sheets_repository_handles_legacy_timestamp_in_classification_column() -> None:
    class _StubSheetsClient:
        def resolve_or_create_worksheet(
            self,
            spreadsheet_id: str,
            preferred_title: str,
            fallback_gid: int | None = None,
            headers: list[str] | None = None,
        ) -> tuple[str, int]:
            return "source_file_registry", 1757508215

        def read_rows(self, spreadsheet_id: str, sheet_title: str) -> list[list[str]]:
            return [
                REGISTRY_COLUMNS,
                [
                    "ORG-43DD86920A",
                    "Finished Products",
                    "Finished Product Manager",
                    "finished product manager",
                    "legacy-source-sheet-id",
                    "2026-12-09T15:57:06.051812+00:00",
                    "4",
                ],
                [
                    "drive-1",
                    "KFP Executive KPI Dashboard 2026 November",
                    "application/vnd.google-apps.spreadsheet",
                    "https://docs.google.com/spreadsheets/d/drive-1/edit",
                    "folder-1",
                    "Monthly File",
                    "2026-11",
                    "Detected reporting month 2026-11 in file name.",
                    "Monthly File",
                    "2026-11",
                    "VERIFIED",
                    "admin",
                    "2026-12-12T03:00:00+00:00",
                    "",
                    "2026-12-12T03:00:00+00:00",
                    "2026-12-12T03:00:00+00:00",
                ],
            ]

    repo = GoogleSheetsSourceRegistryRepository(
        sheets_client=_StubSheetsClient(),  # type: ignore[arg-type]
        spreadsheet_id="sheet-1",
        sheet_gid=1950947861,
    )
    drive = FakeDriveClient(
        [
            DiscoveredDriveFile(
                file_id="drive-1",
                file_name="KFP Executive KPI Dashboard 2026 November",
                folder_id="folder-1",
            )
        ]
    )
    service = DataExplorationService(
        drive_client=drive,
        registry_repository=repo,
        classifier=FileClassifier(),
    )

    records = service.scan_and_classify("folder-1")

    assert len(records) == 1
    assert records[0].file_id == "drive-1"
    assert records[0].verification_status == VerificationStatus.VERIFIED


def test_record_to_row_aligns_to_custom_header_order() -> None:
    record = SourceFileRegistryRecord(
        file_id="f-99",
        file_name="KPI Report 2026-05",
        suggested_classification=FileClassification.MONTHLY_FILE,
        suggested_month="2026-05",
    )
    custom_headers = ["file_name", "suggested_classification", "file_id"]

    row = record_to_row(record, headers=custom_headers)

    assert row == ["KPI Report 2026-05", "Monthly File", "f-99"]


def test_row_to_record_normalizes_sheets_auto_formatted_month_dates() -> None:
    from src.repositories.source_registry_repository import row_to_record

    row = [
        "file-123",
        "Executive KPI Dashboard 2026 December",
        "application/vnd.google-apps.spreadsheet",
        "https://docs.google.com/spreadsheets/d/file-123/edit",
        "folder-1",
        "Monthly File",
        "12/1/2026",
        "Detected reporting month 2026-12 in file name.",
        "Monthly File",
        "12/1/2026",
        "VERIFIED",
        "admin",
        "2026-12-12T03:46:42+00:00",
        "",
        "2026-12-12T03:46:08+00:00",
        "2026-12-12T03:46:42+00:00",
    ]
    record = row_to_record(REGISTRY_COLUMNS, row)

    assert record.suggested_month == "2026-12"
    assert record.confirmed_month == "2026-12"
    assert record.verification_status == VerificationStatus.VERIFIED


def test_normalize_service_account_info_unescapes_private_key_newlines() -> None:
    from src.infrastructure.google_credentials import _normalize_service_account_info

    raw = {
        "type": "service_account",
        "private_key": "-----BEGIN PRIVATE KEY-----\\nABC\\n-----END PRIVATE KEY-----\\n",
    }
    normalized = _normalize_service_account_info(raw)

    assert normalized["private_key"] == (
        "-----BEGIN PRIVATE KEY-----\nABC\n-----END PRIVATE KEY-----\n"
    )


def test_sheets_client_resolves_by_title_even_when_gid_is_outdated() -> None:
    from src.infrastructure.sheets_client import GoogleSheetsClient

    class _FakeExec:
        def __init__(self, payload: dict[str, object]) -> None:
            self._payload = payload

        def execute(self) -> dict[str, object]:
            return self._payload

    class _FakeSpreadsheets:
        def get(self, **kwargs: object) -> _FakeExec:
            return _FakeExec(
                {
                    "sheets": [
                        {"properties": {"sheetId": 1757508215, "title": "source_file_registry"}}
                    ]
                }
            )

    class _FakeService:
        def spreadsheets(self) -> _FakeSpreadsheets:
            return _FakeSpreadsheets()

    client = GoogleSheetsClient(_FakeService())
    title, gid = client.resolve_or_create_worksheet(
        "sheet-1",
        preferred_title="source_file_registry",
        fallback_gid=1950947861,
        headers=REGISTRY_COLUMNS,
    )

    assert title == "source_file_registry"
    assert gid == 1757508215


def test_sheets_client_creates_worksheet_with_headers_when_missing() -> None:
    from src.infrastructure.sheets_client import GoogleSheetsClient

    calls: list[tuple[str, object]] = []

    class _FakeExec:
        def __init__(self, payload: dict[str, object]) -> None:
            self._payload = payload

        def execute(self) -> dict[str, object]:
            return self._payload

    class _FakeValues:
        def update(self, **kwargs: object) -> _FakeExec:
            calls.append(("update", kwargs))
            return _FakeExec({})

    class _FakeSpreadsheets:
        def get(self, **kwargs: object) -> _FakeExec:
            return _FakeExec({"sheets": [{"properties": {"sheetId": 111, "title": "Other"}}]})

        def batchUpdate(self, **kwargs: object) -> _FakeExec:
            calls.append(("batchUpdate", kwargs))
            return _FakeExec(
                {"replies": [{"addSheet": {"properties": {"sheetId": 999}}}]}
            )

        def values(self) -> _FakeValues:
            return _FakeValues()

    class _FakeService:
        def spreadsheets(self) -> _FakeSpreadsheets:
            return _FakeSpreadsheets()

    client = GoogleSheetsClient(_FakeService())
    title, gid = client.resolve_or_create_worksheet(
        "sheet-1",
        preferred_title="source_file_registry",
        fallback_gid=1950947861,
        headers=REGISTRY_COLUMNS,
    )

    assert title == "source_file_registry"
    assert gid == 999
    assert calls[0][0] == "batchUpdate"
    assert calls[1][0] == "update"
