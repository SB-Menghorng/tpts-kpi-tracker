"""Application service orchestrating Drive discovery, classification, and verification."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from src.application.file_classifier import FileClassifier
from src.infrastructure.drive_client import GOOGLE_SHEET_MIME_TYPE
from src.models.source_file import (
    DiscoveredDriveFile,
    FileClassification,
    FileConfirmationRequest,
    SourceFileRegistryRecord,
    VerificationStatus,
)
from src.repositories.source_registry_repository import SourceRegistryRepository


class DriveScanner(Protocol):
    """Protocol for read-only Drive folder scanning."""

    def list_folder_files(self, folder_id: str) -> list[DiscoveredDriveFile]:
        """List files in `folder_id` without modifying them."""


class SheetMetadataReader(Protocol):
    """Protocol for read-only Google Sheet worksheet title inspection."""

    def get_sheet_titles(self, spreadsheet_id: str) -> list[str]:
        """Return worksheet titles for `spreadsheet_id`."""


class DataExplorationService:
    """Coordinates read-only Drive scanning, classification, Admin confirmation, and saving."""

    def __init__(
        self,
        drive_client: DriveScanner,
        registry_repository: SourceRegistryRepository,
        classifier: FileClassifier | None = None,
        sheets_client: SheetMetadataReader | None = None,
    ) -> None:
        self._drive = drive_client
        self._repository = registry_repository
        self._classifier = classifier or FileClassifier()
        self._sheets = sheets_client

    def load_persisted_records(self) -> list[SourceFileRegistryRecord]:
        """Load already-persisted records from the target registry."""
        return self._repository.list_all()

    def get_target_worksheet_name(self) -> str | None:
        """Return the resolved target worksheet name for the registry."""
        return self._repository.get_target_worksheet_name()

    def get_target_sheet_gid(self) -> int | None:
        """Return the resolved target worksheet GID for the registry."""
        return self._repository.get_target_sheet_gid()

    def scan_and_classify(
        self,
        folder_id: str,
        now: datetime | None = None,
    ) -> list[SourceFileRegistryRecord]:
        """Scan `folder_id`, classify files, and merge with persisted registry state."""
        current_time = now or datetime.now(UTC)
        discovered_files = self._drive.list_folder_files(folder_id)
        existing_by_id = {r.file_id: r for r in self._repository.list_all()}

        merged: list[SourceFileRegistryRecord] = []
        for drive_file in discovered_files:
            if (
                self._sheets is not None
                and drive_file.mime_type == GOOGLE_SHEET_MIME_TYPE
                and not drive_file.sheet_names
            ):
                try:
                    drive_file.sheet_names = self._sheets.get_sheet_titles(drive_file.file_id)
                except Exception:
                    # Sheet tab inspection is best-effort; filename classification still proceeds.
                    drive_file.sheet_names = []

            suggestion = self._classifier.classify(drive_file)
            existing = existing_by_id.get(drive_file.file_id)

            if existing is not None:
                merged.append(
                    existing.model_copy(
                        update={
                            "file_name": drive_file.file_name,
                            "mime_type": drive_file.mime_type,
                            "drive_url": drive_file.drive_url,
                            "folder_id": drive_file.folder_id or folder_id,
                            "suggested_classification": suggestion.suggested_classification,
                            "suggested_month": suggestion.suggested_month,
                            "detection_reason": suggestion.detection_reason,
                            "updated_at": current_time,
                        }
                    )
                )
            else:
                merged.append(
                    SourceFileRegistryRecord(
                        file_id=drive_file.file_id,
                        file_name=drive_file.file_name,
                        mime_type=drive_file.mime_type,
                        drive_url=drive_file.drive_url,
                        folder_id=drive_file.folder_id or folder_id,
                        suggested_classification=suggestion.suggested_classification,
                        suggested_month=suggestion.suggested_month,
                        detection_reason=suggestion.detection_reason,
                        verification_status=VerificationStatus.PENDING,
                        discovered_at=current_time,
                        updated_at=current_time,
                    )
                )

        return merged

    def confirm_classifications(
        self,
        current_records: list[SourceFileRegistryRecord],
        confirmations: list[FileConfirmationRequest],
        actor: str = "admin",
        now: datetime | None = None,
    ) -> list[SourceFileRegistryRecord]:
        """Validate Admin confirmations and persist verified records to the registry."""
        current_time = now or datetime.now(UTC)
        records_by_id = {r.file_id: r for r in current_records}
        to_persist: list[SourceFileRegistryRecord] = []

        for req in confirmations:
            if not req.confirm:
                continue
            base = records_by_id.get(req.file_id)
            if base is None:
                raise ValueError(f"Unknown file_id in confirmation request: {req.file_id}")

            confirmed_month = (
                req.confirmed_month
                if req.confirmed_classification == FileClassification.MONTHLY_FILE
                else None
            )
            verified_record = SourceFileRegistryRecord(
                file_id=base.file_id,
                file_name=base.file_name,
                mime_type=base.mime_type,
                drive_url=base.drive_url,
                folder_id=base.folder_id,
                suggested_classification=base.suggested_classification,
                suggested_month=base.suggested_month,
                detection_reason=base.detection_reason,
                confirmed_classification=req.confirmed_classification,
                confirmed_month=confirmed_month,
                verification_status=VerificationStatus.VERIFIED,
                verified_by=actor,
                verified_at=current_time,
                notes=req.notes.strip(),
                discovered_at=base.discovered_at or current_time,
                updated_at=current_time,
            )
            to_persist.append(verified_record)

        if not to_persist:
            return []

        return self._repository.upsert_many(to_persist)
